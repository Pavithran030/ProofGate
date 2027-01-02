import json
from pathlib import Path
from typing import Literal

import pytest
from test_classify import fixture_git, revision

from proofgate.cli import main
from proofgate.models import Observation, Outcome, Revisions
from proofgate.policy import evaluate
from proofgate.replay import Blob, plan
from proofgate.sandbox.qemu import _result
from proofgate.verification import Report, ReviewContext, markdown

CELLS: tuple[Literal["BB", "HH", "HB", "BH"], ...] = ("BB", "HH", "HB", "BH")


def runs(mode: str) -> tuple[Observation, ...]:
    result = []
    for i in range(3):
        for cell in CELLS:
            tests = []
            if cell != "BH":
                tests.append(
                    Outcome(
                        test_id="tests/test_old.py::test_original",
                        status="ASSERTION_FAIL"
                        if cell == "HB" and mode == "regression"
                        else "PASS",
                    )
                )
            if cell in {"HH", "BH"}:
                tests.append(
                    Outcome(
                        test_id="tests/test_new.py::test_change",
                        status="ASSERTION_FAIL"
                        if cell == "BH"
                        and mode != "noop"
                        and (mode != "flake" or i == 1)
                        else "PASS",
                    )
                )
            result.append(
                Observation(
                    schema_version="1",
                    revisions=Revisions(
                        target_sha="a" * 40, merge_base_sha="a" * 40, head_sha="b" * 40
                    ),
                    cell=cell,
                    repeat_index=i,
                    image_digest="sha256:" + "1" * 64,
                    config_digest="sha256:" + "2" * 64,
                    adapter_version="test",
                    trust_level="untrusted",
                    state="completed",
                    tests=tuple(tests),
                    coverage={"code.py": ((1, 2, 3), (1, 2))} if cell == "HH" else None,
                )
            )
    return tuple(result)


@pytest.mark.parametrize(
    ("kind", "mode", "verdict"),
    [
        ("BUGFIX", "fixed", "VERIFIED"),
        ("BUGFIX", "noop", "CONTRADICTED"),
        ("FEATURE", "fixed", "VERIFIED"),
        ("BUGFIX", "flake", "INCONCLUSIVE"),
        ("REFACTOR", "regression", "CONTRADICTED"),
        ("DOCS", "none", "EXEMPT"),
        ("MIXED", "fixed", "INCONCLUSIVE"),
    ],
)
def test_matrix(kind: str, mode: str, verdict: str) -> None:
    assert evaluate(kind, ("tests/test_new.py",), (), runs(mode), 3).verdict == verdict


def test_missing() -> None:
    assert evaluate("BUGFIX", (), (), runs("fixed"), 3).verdict == "NO_EVIDENCE"
    assert evaluate("BUGFIX", (), (), (), 3).verdict == "INCONCLUSIVE"


def test_feature_threshold_sensitivity_reuses_evidence() -> None:
    data = runs("fixed")
    args = ("FEATURE", ("tests/test_new.py",), (), data, 3)
    assert evaluate(*args, min_diff_coverage=0.6).verdict == "VERIFIED"
    assert evaluate(*args, min_diff_coverage=0.8).verdict == "NO_EVIDENCE"
    with pytest.raises(ValueError):
        evaluate(*args, min_diff_coverage=float("nan"))


def test_inherited_assertion_is_not_a_new_regression() -> None:
    observations = []
    for run in runs("fixed"):
        tests = tuple(
            t.model_copy(update={"status": "ASSERTION_FAIL"})
            if t.test_id.startswith("tests/test_old")
            else t
            for t in run.tests
        )
        observations.append(run.model_copy(update={"tests": tests}))
    decision = evaluate("BUGFIX", ("tests/test_new.py",), (), tuple(observations), 3)
    assert decision.verdict == "INCONCLUSIVE"


def test_dependency_inherited_failure_is_not_a_contradiction() -> None:
    def fail_old(observations: tuple[Observation, ...]) -> tuple[Observation, ...]:
        return tuple(
            run.model_copy(
                update={
                    "tests": tuple(
                        t.model_copy(update={"status": "ASSERTION_FAIL"})
                        for t in run.tests
                        if t.test_id.startswith("tests/test_old")
                    )
                }
            )
            for run in observations
            if run.cell != "BH"
        )

    inherited = fail_old(runs("fixed"))
    decision = evaluate("DEPENDENCY", (), (), inherited, 3)
    assert decision.verdict == "INCONCLUSIVE"
    # A head failure absent from the baseline remains a contradiction.
    introduced = tuple(
        run.model_copy(update={"tests": run.tests[:0]}) if run.cell == "BB" else run
        for run in inherited
    )
    assert evaluate("DEPENDENCY", (), (), introduced, 3).reason == (
        "HEAD_ASSERTION_FAILED"
    )


def test_independent_flake_does_not_hide_a_stable_regression() -> None:
    observations = []
    for run in runs("regression"):
        extra = Outcome(
            test_id="tests/test_old.py::test_other",
            status="SKIP" if run.repeat_index == 1 else "PASS",
        )
        observations.append(run.model_copy(update={"tests": (*run.tests, extra)}))
    assert (
        evaluate("REFACTOR", (), (), tuple(observations), 3).reason
        == "ORIGINAL_TEST_REGRESSION"
    )


def test_overlay_and_guest_frame() -> None:
    blob = Blob("a" * 40, "100644", b"source")
    requests, selected, flags = plan(
        {"code.py": blob}, {"code.py": blob, "tests/test_a.py": blob}
    )
    assert selected == ("tests/test_a.py",) and not flags
    assert [p for p, *_ in json.loads(requests["HB"])["files"]] == ["code.py"]
    assert json.loads(requests["BH"])["selected"] == list(selected)
    assert _result("abc", b"boot\nPROOFGATE/1 1 dGVzdA==\r\n").output == b"test"
    with pytest.raises(ValueError):
        _result("abc", b"boot completed")


def test_changed_file_selects_only_the_added_test_identity() -> None:
    path = "tests/test_math.py"
    old = b"def test_original():\n    assert True\n"
    base = {path: Blob("a" * 40, "100644", old)}
    head = {
        path: Blob("b" * 40, "100644", old + b"\ndef test_zero():\n    assert 0 == 0\n")
    }
    requests, candidates, flags = plan(base, head)
    assert candidates == (path + "::test_zero",)
    assert not flags
    assert json.loads(requests["BH"])["selected"] == list(candidates)


@pytest.mark.parametrize(
    ("path", "code", "verdict"),
    [("README.md", 0, "EXEMPT"), ("module.py", 3, "INCONCLUSIVE")],
)
def test_verify_and_report(
    tmp_path: Path,
    path: str,
    code: int,
    verdict: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    fixture_git(tmp_path, "init", "--template=")
    base = revision(tmp_path, {})
    head = revision(tmp_path, {path: ("100644", "Hello")}, base)
    assert (
        main(
            [
                "verify",
                "--dry-run",
                "--repo",
                str(tmp_path),
                "--base",
                base,
                "--head",
                head,
                "--title",
                "fix: issue",
                "--repository",
                "org/repo",
                "--pr-number",
                "21",
                "--worker",
                str(tmp_path / "missing"),
            ]
        )
        == 0
    )
    preview = json.loads(capsys.readouterr().out)
    assert preview["cells"] == ([] if path == "README.md" else ["BB", "HH", "HB"])
    assert preview["revisions"]["head_sha"] == head
    assert preview["review"]["number"] == 21
    assert "class_aware" not in preview
    output = tmp_path / "result.json"
    assert (
        main(
            [
                "verify",
                "--repo",
                str(tmp_path),
                "--base",
                base,
                "--head",
                head,
                "--title",
                "fix: issue",
                "--repository",
                "org/repo",
                "--pr-number",
                "21",
                "--output",
                str(output),
            ]
        )
        == code
    )
    assert json.loads(output.read_bytes())["class_aware"]["verdict"] == verdict
    assert main(["report", str(output)]) == 0
    rendered = capsys.readouterr().out
    assert verdict in rendered
    assert "https://github.com/org/repo/pull/21" in rendered
    assert "## 3. Replay execution review" in rendered
    assert (
        "Not planned" if path == "README.md" else "No execution observed"
    ) in rendered


@pytest.mark.parametrize("mode", ["fixed", "regression", "flake"])
def test_structured_review_comments(mode: str) -> None:
    observations = runs(mode)
    candidates = ("tests/test_new.py",)
    args = ("BUGFIX", candidates, (), observations, 3)
    report = Report(
        review=ReviewContext(
            repository="org/repo", number=7, title="fix: <script>@user |\n## injected"
        ),
        planned_cells=CELLS,
        revisions=observations[0].revisions,
        config_digest=observations[0].config_digest,
        worker_digest=observations[0].image_digest,
        classification={
            "kind": "BUGFIX",
            "reasons": ("language:Python",),
            "protected_paths": (),
            "manual_review": False,
            "conflict": False,
        },
        candidates=candidates,
        integrity_flags=(),
        required_repeats=3,
        operational_error=False,
        runs=observations,
        class_aware=evaluate(*args),
        strict=evaluate(*args, strict=True),
    )
    rendered = markdown(report)
    assert "https://github.com/org/repo/pull/7" in rendered
    assert (
        "<script>" not in rendered
        and "@user" not in rendered
        and "\n## injected" not in rendered
    )
    assert "| BB | 3 / 3 | PASS: 3 |" in rendered
    assert "## 4. Evidence findings" in rendered
    assert "ASSERTION_FAIL" in rendered
    assert "2/3 changed executable lines (66.7%)" in rendered
    assert report.class_aware.reason.replace("_", "&#95;") in rendered
    assert "## 5. Maintainer follow-up" in rendered


@pytest.mark.parametrize(
    "repo,number",
    [("../repo", 1), ("owner/repo", 0), ("https://github.com/owner/repo", 1)],
)
def test_invalid_review_identity(repo: str, number: int) -> None:
    with pytest.raises(SystemExit) as exc:
        main(
            [
                "verify",
                "--dry-run",
                "--repo",
                ".",
                "--base",
                "a" * 40,
                "--head",
                "b" * 40,
                "--repository",
                repo,
                "--pr-number",
                str(number),
            ]
        )
    assert exc.value.code == 2


def test_bench_resume(tmp_path: Path) -> None:
    repo = tmp_path / "org" / "repo"
    repo.mkdir(parents=True)
    fixture_git(repo, "init", "--template=")
    base = revision(repo, {})
    head = revision(repo, {"README.md": ("100644", "Hello")}, base)
    profile, manifest, db, out = (
        tmp_path / p for p in ("profile.json", "rows.jsonl", "state.sqlite", "export")
    )
    profile.write_text(
        json.dumps(
            {
                "per_stratum": 1,
                "candidates": [
                    {
                        "repository": "org/repo",
                        "number": 1,
                        "target": base,
                        "head": head,
                        "title": "docs",
                        "stratum": "docs",
                    }
                ],
            }
        )
    )
    assert (
        main(["bench", "sample", "--profile", str(profile), "--out", str(manifest)])
        == 0
    )
    args = [
        "bench",
        "replay",
        "--repos",
        str(tmp_path),
        "--manifest",
        str(manifest),
        "--db",
        str(db),
    ]
    assert main(args) == 0 and main([*args, "--resume"]) == 0
    assert main(["bench", "analyze", "--db", str(db), "--out", str(out)]) == 0
    summary = json.loads((out / "summary.json").read_bytes())
    assert summary["attempted"] == 1 and summary["counts"]["strict"] == {"EXEMPT": 1}
    sheet = tmp_path / "blind.csv"
    scores = tmp_path / "scores.json"
    assert (
        main(["bench", "annotation-template", "--db", str(db), "--out", str(sheet)])
        == 0
    )
    assert "EXEMPT" not in sheet.read_text()
    sheet.write_text(
        sheet.read_text().replace("org/repo,1,,", "org/repo,1,DOCS,PLAUSIBLE")
    )
    assert (
        main(
            [
                "bench",
                "score-annotations",
                "--db",
                str(db),
                "--first",
                str(sheet),
                "--second",
                str(sheet),
                "--adjudicated",
                str(sheet),
                "--out",
                str(scores),
            ]
        )
        == 0
    )
    assert json.loads(scores.read_bytes())["macro_f1_observed_classes"] == 1
    assert (
        summary["statistics"]["by_class"]["DOCS"]["aware"]["weighted_acceptance_proxy"]
        == 1
    )


@pytest.mark.parametrize("status", ["SKIP", "XFAIL"])
def test_inherited_optional_test_preserves_bugfix_evidence(status):
    inherited = Outcome(test_id="platform_specific", status=status)
    observed = tuple(
        r.model_copy(update={"tests": (*r.tests, inherited)}) if r.cell != "BH" else r
        for r in runs("fixed")
    )
    assert (
        evaluate("BUGFIX", ("tests/test_new.py",), (), observed, 3).verdict
        == "VERIFIED"
    )


def test_changed_test_module_helper_needs_review():
    path = "tests/test_old.py"
    base = Blob("a" * 40, "100644", b"def test_old(): assert True\n")
    head = Blob(
        "b" * 40, "100644", base.data + b"factor = 2\ndef test_new(): assert factor\n"
    )
    assert "EXISTING_TEST_EDITED" in plan({path: base}, {path: head})[2]
