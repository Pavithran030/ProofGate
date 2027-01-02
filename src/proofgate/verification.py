"""Collect and record report-only verification evidence."""

import hashlib
import os
import tempfile
from collections import Counter
from importlib.metadata import version
from pathlib import Path
from time import monotonic
from typing import Annotated, Literal

from pydantic import Field, field_validator

from proofgate.classifier import Classification, classify
from proofgate.config import load_profile, parse_profile
from proofgate.git import FileChange, InventoryError, open_objects
from proofgate.models import (
    COLLECTION_FAILURES,
    Digest,
    Observation,
    Outcome,
    Record,
    Revisions,
    checked_json,
)
from proofgate.policy import Decision, evaluate
from proofgate.replay import (
    SOURCE_SUFFIXES,
    changed_lines,
    in_test_directory,
    plan,
    snapshot,
    test_file,
    without_declarations,
)
from proofgate.sandbox.base import RawRun
from proofgate.sandbox.qemu import QemuBackend


class Results(Record):
    adapter: Literal["pytest", "jest", "go", "jest-ts"] = "pytest"
    tests: Annotated[tuple[Outcome, ...], Field(max_length=10000)]
    coverage: dict[str, tuple[tuple[int, ...], tuple[int, ...]]] | None = None


class ReviewContext(Record):
    repository: Annotated[
        str, Field(max_length=200, pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
    ]
    number: Annotated[int, Field(gt=0)] | None = None
    title: Annotated[str, Field(max_length=1024)] = ""

    @field_validator("repository")
    @classmethod
    def reject_dot_segments(cls, value: str) -> str:
        if any(part in {".", ".."} for part in value.split("/")):
            raise ValueError("invalid repository")
        return value


class Report(Record):
    review: ReviewContext | None = None
    planned_cells: tuple[Literal["BB", "HH", "HB", "BH"], ...] | None = None
    changes: tuple[FileChange, ...] = ()
    adapter: Literal["pytest", "jest", "go", "jest-ts"] = "pytest"
    schema_version: Literal[1] = 1
    tool_version: Annotated[
        str, Field(min_length=1, max_length=128, pattern=r"^[0-9][0-9a-z.+!-]*$")
    ] = Field(default_factory=lambda: version("proofgate"))
    trust_level: Literal["untrusted"] = "untrusted"
    revisions: Revisions
    config_digest: Digest
    worker_digest: Digest | None
    classification: Classification
    candidates: tuple[str, ...]
    integrity_flags: tuple[str, ...]
    required_repeats: int
    operational_error: bool
    runs: tuple[Observation, ...]
    class_aware: Decision
    strict: Decision


def atomic_write(path: Path, data: bytes, *, replace: bool = True) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(data)
        if replace:
            os.replace(tmp, path)
        else:
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def observe(
    raw: RawRun,
    cell: Literal["BB", "HH", "HB", "BH"],
    index: int,
    revisions: Revisions,
    profile: str,
    worker: str,
    wall_ms: int | None = None,
    adapter: str = "pytest",
) -> Observation:
    params = Observation(
        schema_version="1",
        revisions=revisions,
        cell=cell,
        repeat_index=index,
        image_digest=worker,
        config_digest=profile,
        adapter_version=f"{adapter}-v1",
        trust_level="untrusted",
        state="timeout" if raw.state == "timeout" else "infrastructure_failure",
        tests=(),
        wall_ms=wall_ms,
        exit_code=raw.exit_code,
        output_digest="sha256:" + hashlib.sha256(raw.output).hexdigest()
        if raw.state == "completed"
        else None,
    )
    if raw.state != "completed" or raw.exit_code not in (0, 1, 2, 5):
        return params
    try:
        parsed = Results.model_validate_json(checked_json(raw.output))
        if parsed.adapter != adapter:
            return params
        tests = parsed.tests
        if raw.exit_code == 2:
            if (
                adapter != "pytest"
                or not tests
                or parsed.coverage is not None
                or any(t.status not in COLLECTION_FAILURES for t in tests)
            ):
                return params
        elif adapter == "pytest" and any(
            t.status in COLLECTION_FAILURES for t in tests
        ):
            return params
        failure = any(
            t.status
            in {
                "ASSERTION_FAIL",
                "RUNTIME_ERROR",
                "IMPORT_ERROR",
                "COLLECTION_ERROR",
                "BUILD_ERROR",
            }
            for t in tests
        )
        if raw.exit_code != 2 and (
            (raw.exit_code == 5) != (not tests)
            or (
                (raw.exit_code == 1) != failure
                and not (
                    raw.exit_code == 1
                    and adapter == "pytest"
                    and any(t.status == "XPASS" for t in tests)
                )
            )
        ):
            return params
        return Observation.model_validate(
            {
                **params.model_dump(),
                "state": "completed",
                "tests": tests,
                "coverage": parsed.coverage,
            }
        )
    except (ValueError, RecursionError):
        return params


class ReplayPlan(Record):
    review: ReviewContext | None = None
    changes: tuple[FileChange, ...] = ()
    schema_version: Literal[1] = 1
    revisions: Revisions
    config_digest: Digest
    adapter: Literal["pytest", "jest", "go", "jest-ts"]
    classification: Classification
    candidates: tuple[str, ...]
    integrity_flags: tuple[str, ...]
    cells: tuple[Literal["BB", "HH", "HB", "BH"], ...]
    required_repeats: Literal[3] = 3


def prepare(
    repo: Path,
    target: str,
    head: str,
    title: str,
    *,
    config: Path | None = None,
    review: ReviewContext | None = None,
    build_requests: bool = True,
) -> tuple[ReplayPlan, dict[str, bytes]]:
    with open_objects(repo, target) as reader:
        revisions, changes = reader.inventory(target, head, check_tree=build_requests)
        if config is None:
            profile, digest = load_profile(reader, target)
        else:
            if not config.is_file():
                raise ValueError("configuration must be a regular file")
            with config.open("rb") as stream:
                trusted = stream.read(65537)
            profile = parse_profile(trusted)
            digest = "sha256:" + hashlib.sha256(trusted).hexdigest()
        classification = classify(reader, changes, title, profile)
        requests: dict[str, bytes] = {}
        candidates: tuple[str, ...] = ()
        flags: tuple[str, ...] = (
            ("PROTECTED_PATH",) if classification.protected_paths else ()
        )
        if reader.ambiguous_base:
            flags += ("AMBIGUOUS_MERGE_BASE",)
        replayable = classification.kind not in {"DOCS", "UNKNOWN", "MIXED"} or (
            "source" in classification.reasons and "tests" in classification.reasons
        )
        if replayable and not build_requests:
            flags += ("WORKER_UNAVAILABLE",)
        if replayable and build_requests:
            try:
                cache: dict[str, bytes] = {}
                base = snapshot(reader, revisions.merge_base_sha, cache)
                proposed = snapshot(reader, head, cache)
                paths = [
                    p
                    for p in proposed
                    if p.endswith(SOURCE_SUFFIXES[profile.adapter])
                    and not test_file(p, profile.adapter)
                    and not p.startswith("tests/")
                    and not (profile.adapter == "pytest" and in_test_directory(p))
                    and proposed[p] != base.get(p)
                ]
                lines = (
                    changed_lines(reader, revisions.merge_base_sha, head, paths)
                    if classification.kind == "FEATURE"
                    else None
                )
                if lines is not None and profile.adapter == "pytest":
                    lines = {
                        p: without_declarations(proposed[p].data, changed)
                        for p, changed in lines.items()
                    }
                requests, candidates, integrity = plan(
                    base, proposed, lines, profile.adapter
                )
                flags += integrity
            except InventoryError:
                flags += ("SNAPSHOT_UNAVAILABLE",)
    cells: tuple[Literal["BB", "HH", "HB", "BH"], ...] = ("BB", "HH", "HB", "BH")
    return ReplayPlan(
        review=review,
        changes=tuple(changes),
        revisions=revisions,
        config_digest=digest,
        adapter=profile.adapter,
        classification=classification,
        candidates=candidates,
        integrity_flags=flags,
        cells=tuple(
            cell for cell in cells if cell in requests and (cell != "BH" or candidates)
        ),
    ), requests


def verify(
    repo: Path,
    target: str,
    head: str,
    title: str,
    bundle: Path | None,
    *,
    config: Path | None = None,
    review: ReviewContext | None = None,
    advisory: bool = False,
) -> Report:
    replay, requests = prepare(
        repo,
        target,
        head,
        title,
        config=config,
        review=review,
        build_requests=bundle is not None or not advisory,
    )
    revisions, digest = replay.revisions, replay.config_digest
    classification, candidates = replay.classification, replay.candidates
    flags = replay.integrity_flags
    operational = bool(
        {"SNAPSHOT_UNAVAILABLE", "WORKER_UNAVAILABLE"}.intersection(flags)
    )
    backend: QemuBackend | None = None
    worker = None
    if requests and bundle:
        backend = QemuBackend.load(bundle)
        worker = (
            "sha256:"
            + hashlib.sha256(backend.profile.model_dump_json().encode()).hexdigest()
        )
    observations = []
    cells = replay.cells
    deadline = monotonic() + 1800
    if requests and backend is None:
        operational = True
        flags += ("WORKER_UNAVAILABLE",)
    if backend is not None and worker is not None:
        for repeat in range(replay.required_repeats):
            for cell in cells if repeat % 2 == 0 else cells[::-1]:
                if monotonic() + backend.profile.timeout_seconds > deadline:
                    flags += ("BUDGET_EXHAUSTED",)
                    operational = True
                    break
                started = monotonic()
                attempt = backend.execute(requests[cell])
                obs = observe(
                    attempt,
                    cell,
                    repeat,
                    revisions,
                    digest,
                    worker,
                    round((monotonic() - started) * 1000),
                    replay.adapter,
                )
                observations.append(obs)
                if obs.state != "completed":
                    flags += (
                        attempt.reason
                        if attempt.state != "completed"
                        else "INVALID_TEST_RESULTS",
                    )
                    operational = True
                    break
            if operational:
                break
    runs = tuple(observations)
    args = (classification.kind, candidates, flags, runs, replay.required_repeats)
    return Report(
        review=replay.review,
        planned_cells=replay.cells,
        changes=replay.changes,
        adapter=replay.adapter,
        revisions=revisions,
        config_digest=digest,
        worker_digest=worker,
        classification=classification,
        candidates=candidates,
        integrity_flags=flags,
        required_repeats=replay.required_repeats,
        operational_error=operational,
        runs=runs,
        class_aware=evaluate(*args),
        strict=evaluate(*args, strict=True),
    )


def markdown(report: Report) -> str:
    def escape(value: str) -> str:
        # Only emit literal ASCII prose characters in untrusted table cells.
        clipped = value[:200]
        return "".join(
            ch if ch.isascii() and (ch.isalnum() or ch in " .,") else f"&#{ord(ch)};"
            for ch in clipped
        ) + ("..." if len(value) > len(clipped) else "")

    rows = [
        "# ProofGate pull request review",
        "",
        "Report-only assessment using untrusted execution evidence.",
        "",
    ]
    if report.review is not None:
        review = report.review
        url = f"https://github.com/{review.repository}"
        rows.append(f"**Repository:** [{escape(review.repository)}]({url})  ")
        if review.number is not None:
            rows.append(
                f"**Pull request:** [#{review.number}]({url}/pull/{review.number})  "
            )
        if review.title:
            rows.append(f"**Title:** {escape(review.title)}")
        rows.extend(["", "Repository and PR identity are supplied metadata.", ""])
    rows.extend(
        [
            "## Review summary",
            "",
            f"**Class-aware verdict:** {report.class_aware.verdict}  ",
            f"**Execution:** {'Operational issue recorded' if report.operational_error else 'Reporting completed'}",
            "",
            "| Policy | Verdict | Reason | Reviewer action |",
            "| --- | --- | --- | --- |",
        ]
    )
    for policy, decision in (
        ("Class-aware", report.class_aware),
        ("Strict", report.strict),
    ):
        rows.append(
            f"| {policy} | {decision.verdict} | {escape(decision.reason)} "
            f"| {escape(decision.remediation)} |"
        )
    rows.extend(
        [
            "",
            "## 1. Revision and configuration review",
            "",
            f"Target commit `{report.revisions.target_sha}`  ",
            f"Merge base `{report.revisions.merge_base_sha}`  ",
            f"Head commit `{report.revisions.head_sha}`",
            "",
            f"Configuration digest `{report.config_digest}`  ",
            f"Worker digest `{report.worker_digest}`"
            if report.worker_digest
            else "Worker digest unavailable.",
            "",
            "**Review comment:** Confirm that these revisions and the trusted configuration match the intended PR comparison.",
            "",
            "## 2. Change classification and test selection",
            "",
            f"Change class {escape(report.classification.kind)} ({report.adapter} adapter).",
            "",
            "**Review comment:** "
            + (
                "Manual classification review is required. Check protected paths, conflicting intent and unsupported changes."
                if report.classification.manual_review or report.classification.conflict
                else "Confirm the inferred change class and selected tests match the PR's intended behavior."
            ),
        ]
    )
    languages = [
        reason.removeprefix("language:")
        for reason in report.classification.reasons
        if reason.startswith("language:")
    ]
    if languages:
        rows.extend(
            ["", "Changed languages: " + ", ".join(map(escape, languages[:20]))]
        )
    reasons = [
        reason
        for reason in report.classification.reasons
        if not reason.startswith("language:")
    ]
    if reasons:
        rows.extend(
            ["", "Classification evidence: " + ", ".join(map(escape, reasons[:20]))]
        )
    if report.changes:
        rows.extend(["", f"**Changed files ({len(report.changes)})**", ""])
        for change in report.changes[:20]:
            paths = dict.fromkeys(p for p in (change.old_path, change.new_path) if p)
            rows.append(f"- {escape(change.status)} " + " → ".join(map(escape, paths)))
        if len(report.changes) > 20:
            rows.append("See the JSON report for the complete file inventory.")
    for label, values in (
        ("Protected paths", report.classification.protected_paths),
        ("Integrity flags", report.integrity_flags),
        ("Candidate test paths", report.candidates),
    ):
        if values:
            rows.extend(["", f"**{label} ({len(values)})**", ""])
            rows.extend(f"- {escape(value)}" for value in values[:20])
            if len(values) > 20:
                rows.append(f"- {len(values) - 20} more in the JSON report.")
    if not report.candidates:
        rows.extend(["", "No candidate test paths were recorded."])
    if "SNAPSHOT_UNAVAILABLE" in report.integrity_flags:
        rows.extend(
            [
                "",
                "**Review comment:** Snapshot preparation failed. Review the Git inventory and supported snapshot boundaries before retrying.",
            ]
        )
    if "WORKER_UNAVAILABLE" in report.integrity_flags:
        rows.extend(
            [
                "",
                "**Review comment:** Arrange an approved disposable Linux/KVM worker to collect the planned test evidence.",
            ]
        )
    rows.extend(
        [
            "",
            "## 3. Replay execution review",
            "",
            f"Recorded {len(report.runs)} run observations; {report.required_repeats} repeats per planned cell.",
            "",
            "| Cell | Completed / planned repeats | Recorded outcomes | Review comment |",
            "| --- | --- | --- | --- |",
        ]
    )
    for cell, comment in (
        ("BB", "Establish the baseline. Investigate any pre-existing failures."),
        ("HH", "Review the proposed suite, including new tests and head failures."),
        (
            "BH",
            "Compare candidate outcomes against the head. Base assertion failures can support a behavioral change.",
        ),
        ("HB", "Compare original tests against BB to identify possible regressions."),
    ):
        items = [run for run in report.runs if run.cell == cell]
        completed = [run for run in items if run.state == "completed"]
        counts = Counter(test.status for run in completed for test in run.tests)
        outcomes = (
            ", ".join(f"{status}: {count}" for status, count in sorted(counts.items()))
            or "None recorded"
        )
        if (
            report.planned_cells is not None
            and cell not in report.planned_cells
            and not items
        ):
            if "SNAPSHOT_UNAVAILABLE" in report.integrity_flags:
                progress = "Plan unavailable"
                comment = "Snapshot preparation prevented planning this comparison."
            else:
                progress = "Not planned"
                comment = "This comparison was outside the recorded replay plan."
        elif report.planned_cells is None and not items:
            progress = "Unknown"
            comment = "The earlier report has no recorded replay plan or observations for this cell."
        else:
            progress = f"{len(completed)} / {report.required_repeats}"
            if not items:
                comment = "No execution observed. " + comment
            elif len(completed) < report.required_repeats:
                comment = "Incomplete execution. " + comment
        rows.append(f"| {cell} | {progress} | {outcomes} | {comment} |")
    if report.runs:
        rows.extend(
            [
                "",
                "### Individual run observations",
                "",
                "| Cell | Repeat | State | Tests | Passed | Other outcomes | Duration |",
                "| --- | --- | --- | --- | --- | --- | --- |",
            ]
        )
        for run in report.runs[:12]:
            passed = sum(test.status == "PASS" for test in run.tests)
            duration = f"{run.wall_ms} ms" if run.wall_ms is not None else "Unknown"
            rows.append(
                f"| {run.cell} | {run.repeat_index + 1} | {run.state} | {len(run.tests)} | {passed} | {len(run.tests) - passed} | {duration} |"
            )
        if len(report.runs) > 12:
            rows.append("See the JSON report for the remaining observations.")
    rows.extend(["", "## 4. Evidence findings", ""])
    findings = Counter(
        (run.cell, test.test_id, test.status)
        for run in report.runs
        if run.state == "completed"
        for test in run.tests
        if test.status != "PASS"
    )
    if findings:
        rows.extend(
            [
                "The following recorded non-pass outcomes require interpretation in their comparison context.",
                "",
                "| Cell | Test identity | Outcome | Occurrences |",
                "| --- | --- | --- | --- |",
            ]
        )
        for (cell, test_id, status), count in sorted(findings.items())[:20]:
            rows.append(f"| {cell} | {escape(test_id)} | {status} | {count} |")
        if len(findings) > 20:
            rows.append("See the JSON report for additional test outcomes.")
    else:
        rows.append(
            "No non-pass test outcomes were recorded. Check replay completeness before drawing conclusions."
        )
    hh = [run for run in report.runs if run.cell == "HH"]
    coverage = hh[0].coverage if hh else None
    if (
        coverage is not None
        and len(hh) == report.required_repeats
        and {run.repeat_index for run in hh} == set(range(report.required_repeats))
        and all(run.state == "completed" and run.coverage == coverage for run in hh)
    ):
        total = sum(len(lines) for lines, _ in coverage.values())
        hit = sum(len(lines) for _, lines in coverage.values())
        rows.extend(
            [
                "",
                f"**Candidate coverage:** {hit}/{total} changed executable lines"
                + (f" ({hit / total:.1%})." if total else " (no measurable lines)."),
            ]
        )
    else:
        rows.extend(
            [
                "",
                "**Candidate coverage:** No complete, consistent head coverage record available.",
            ]
        )
    rows.extend(
        [
            "",
            "## 5. Maintainer follow-up",
            "",
            f"- Class-aware policy: {escape(report.class_aware.remediation)}",
            f"- Strict policy: {escape(report.strict.remediation)}",
            "- Review the full JSON evidence and the proposed code before deciding whether to merge.",
        ]
    )
    return "\n".join([*rows, ""])
