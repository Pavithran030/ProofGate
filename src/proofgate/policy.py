"""Pure report-only policy evaluation over comparable repeated observations."""

from typing import Literal

from proofgate.models import COLLECTION_FAILURES, Observation, Record


class Decision(Record):
    verdict: Literal[
        "VERIFIED", "EXEMPT", "NO_EVIDENCE", "INCONCLUSIVE", "CONTRADICTED"
    ]
    reason: str
    remediation: str


def evaluate(
    kind: str,
    candidates: tuple[str, ...],
    flags: tuple[str, ...],
    runs: tuple[Observation, ...],
    repeats: int,
    strict: bool = False,
    *,
    min_diff_coverage: float = 0.6,
) -> Decision:
    if not 0 <= min_diff_coverage <= 1:
        raise ValueError("coverage threshold must be between zero and one")

    def decide(
        verdict: Literal[
            "VERIFIED", "EXEMPT", "NO_EVIDENCE", "INCONCLUSIVE", "CONTRADICTED"
        ],
        reason: str,
        action: str,
    ) -> Decision:
        return Decision(verdict=verdict, reason=reason, remediation=action)

    if kind == "DOCS" and not flags:
        return decide("EXEMPT", "DOCS_ONLY", "Review the documentation change.")
    if kind not in {"BUGFIX", "FEATURE", "REFACTOR", "DEPENDENCY", "TEST_ONLY", "DOCS"}:
        return decide(
            "INCONCLUSIVE", "MANUAL_CLASSIFICATION", "Review the change class."
        )
    provenance = {
        (r.revisions, r.config_digest, r.image_digest, r.adapter_version) for r in runs
    }
    if repeats < 1 or len(provenance) > 1:
        return decide(
            "INCONCLUSIVE",
            "INCOMPARABLE_OBSERVATIONS",
            "Check the revisions, repeat profile and environment.",
        )
    tables: dict[str, dict[str, str]] = {}
    uncertain = False
    flaky = False
    failed_collection_cells: list[str] = []
    selectors = set(candidates)
    needs_candidate = strict or kind in {"BUGFIX", "FEATURE", "TEST_ONLY"}
    for cell in ("BB", "HH", "HB", "BH"):
        if cell == "BH" and (not candidates or not needs_candidate):
            continue
        items = [r for r in runs if r.cell == cell]
        if any(
            t.status in COLLECTION_FAILURES
            for r in items
            if r.state == "completed"
            for t in r.tests
        ):
            failed_collection_cells.append(cell)
            continue
        if (
            len(items) != repeats
            or {r.repeat_index for r in items} != set(range(repeats))
            or any(r.state != "completed" for r in items)
        ):
            uncertain = True
            continue
        snapshots = [{t.test_id: t.status for t in r.tests} for r in items]
        stable = {
            t: s
            for t, s in snapshots[0].items()
            if all(other.get(t) == s for other in snapshots[1:])
        }
        if any(len(other) != len(stable) for other in snapshots):
            uncertain = True
            flaky = True
        tables[cell] = dict(stable)
    bb, hh, hb, bh = (tables.get(c, {}) for c in ("BB", "HH", "HB", "BH"))
    if any(s == "PASS" and hb.get(t) == "ASSERTION_FAIL" for t, s in bb.items()):
        return decide(
            "CONTRADICTED",
            "ORIGINAL_TEST_REGRESSION",
            "Restore the behavior covered by the original test.",
        )
    selected = {
        t: s
        for t, s in hh.items()
        if t.partition("::")[0] in selectors or t.partition("[")[0] in selectors
    }
    # A failure already stable on the baseline is inherited, not new evidence.
    if any(
        s == "ASSERTION_FAIL"
        and (
            t in selected
            or bb.get(t) == "PASS"
            or (kind == "DEPENDENCY" and bb.get(t) != "ASSERTION_FAIL")
        )
        for t, s in hh.items()
    ):
        return decide(
            "CONTRADICTED",
            "HEAD_ASSERTION_FAILED",
            "Investigate the failing head test.",
        )
    if failed_collection_cells:
        if failed_collection_cells == ["BH"]:
            return decide(
                "INCONCLUSIVE",
                "CANDIDATE_COLLECTION_FAILED_ON_BASE",
                "Check whether the candidate tests can be collected with the base code and fixtures.",
            )
        return decide(
            "INCONCLUSIVE",
            "TEST_COLLECTION_FAILED",
            "Review import and collection failures in the recorded observations.",
        )
    if uncertain or flags:
        return decide(
            "INCONCLUSIVE",
            flags[0]
            if flags
            else ("FLAKY_OUTCOME" if flaky else "INCOMPLETE_EXECUTION"),
            "Review missing, unstable or protected evidence.",
        )
    if not bb or not hh or not hb:
        return decide(
            "NO_EVIDENCE", "EMPTY_SUITE", "Supply a collected baseline and head suite."
        )
    if (
        bb != hb
        or any(s != "PASS" for table in (bb, hb, hh) for s in table.values())
        or not bb.keys() <= hh.keys()
    ):
        return decide(
            "INCONCLUSIVE",
            "BASELINE_OR_HEAD_INCOMPLETE",
            "Review baseline failures and missing test identities.",
        )
    if needs_candidate:
        if not selected:
            return decide(
                "NO_EVIDENCE",
                "NO_CANDIDATE_TEST",
                "Add a test that exercises the change.",
            )
        if selected.keys() != bh.keys():
            return decide(
                "INCONCLUSIVE",
                "CANDIDATE_IDENTITY_MISMATCH",
                "Check both candidate collections.",
            )
        if strict or kind == "BUGFIX":
            if all(s == "PASS" for s in bh.values()):
                return decide(
                    "CONTRADICTED",
                    "NO_DISTINGUISHING_TEST",
                    "Demonstrate the behavior change on the base revision.",
                )
            if "ASSERTION_FAIL" not in bh.values() or any(
                s not in {"PASS", "ASSERTION_FAIL"} for s in bh.values()
            ):
                return decide(
                    "INCONCLUSIVE",
                    "WEAK_BASE_OUTCOME",
                    "Review candidate failure types.",
                )
    if kind == "FEATURE" and not strict:
        coverage = [r.coverage for r in runs if r.cell == "HH"]
        first = coverage[0] if coverage else None
        if first is None or any(c != first for c in coverage):
            return decide(
                "INCONCLUSIVE",
                "COVERAGE_UNAVAILABLE",
                "Collect stable changed executable-line coverage.",
            )
        total = sum(len(lines) for lines, _ in first.values())
        hit = sum(len(lines) for _, lines in first.values())
        if total == 0:
            return decide(
                "INCONCLUSIVE",
                "COVERAGE_NOT_APPLICABLE",
                "Review the change with no measurable executable lines.",
            )
        if hit / total < min_diff_coverage:
            return decide(
                "NO_EVIDENCE",
                "INSUFFICIENT_DIFF_COVERAGE",
                "Exercise more changed executable lines with candidate tests.",
            )
    if kind == "DEPENDENCY":
        return decide(
            "INCONCLUSIVE",
            "DEPENDENCY_PROVENANCE",
            "Review the dependency environment.",
        )
    return decide(
        "VERIFIED",
        "POLICY_SATISFIED",
        "Review the recorded evidence with the proposed change.",
    )
