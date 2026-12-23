import json
import runpy
from pathlib import Path

import pytest
from test_verification import runs

from proofgate.policy import evaluate
from proofgate.sandbox.base import RawRun
from proofgate.verification import observe

pytest_plugins = ("pytester",)


def test_absent_supported_suite_is_empty_only_for_full_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    worker = Path(__file__).resolve().parents[1] / "worker" / "pytest_runner.py"
    adapter = runpy.run_path(str(worker))
    monkeypatch.chdir(tmp_path)
    recorder = adapter["Recorder"](None)
    assert adapter["run_pytest"](recorder, []) == pytest.ExitCode.NO_TESTS_COLLECTED
    assert not recorder.outcomes
    monkeypatch.setattr(
        pytest, "main", lambda args, plugins: pytest.ExitCode.USAGE_ERROR
    )
    assert (
        adapter["run_pytest"](recorder, ["missing.py"]) == pytest.ExitCode.USAGE_ERROR
    )


@pytest.mark.parametrize(
    ("source", "status"),
    [
        ("raise ImportError('missing base API')", "IMPORT_ERROR"),
        ("def test_invalid(:", "COLLECTION_ERROR"),
    ],
)
def test_guest_recorder_classifies_collection_failure(
    pytester: pytest.Pytester, source: str, status: str
) -> None:
    # Only test-owned synthetic modules are collected on the controller.
    worker = Path(__file__).resolve().parents[1] / "worker" / "pytest_runner.py"
    recorder = runpy.run_path(str(worker))["Recorder"](None)
    pytester.makepyfile(test_candidate=source)
    result = pytester.inline_run(
        "-q", "--confcutdir=.", "test_candidate.py", plugins=[recorder]
    )
    assert result.ret == pytest.ExitCode.INTERRUPTED
    assert recorder.outcomes == {"test_candidate.py": status}


@pytest.mark.parametrize("kind", ["BUGFIX", "FEATURE"])
@pytest.mark.parametrize("status", ["IMPORT_ERROR", "COLLECTION_ERROR"])
def test_collection_record_is_inconclusive(kind: str, status: str) -> None:
    original = runs("fixed")
    recorded = []
    for run in original:
        if run.cell == "BH":
            payload = json.dumps(
                {"tests": [{"test_id": "tests/test_new.py", "status": status}]}
            ).encode()
            run = observe(
                RawRun("completed", "", "fixture", 2, payload),
                run.cell,
                run.repeat_index,
                run.revisions,
                run.config_digest,
                run.image_digest,
            )
            assert run.state == "completed"
            assert run.tests[0].status == status
        else:
            run = run.model_copy(update={"adapter_version": "pytest-v1"})
        recorded.append(run)
    for strict in (False, True):
        decision = evaluate(
            kind, ("tests/test_new.py",), (), tuple(recorded), 3, strict=strict
        )
        assert decision.verdict == "INCONCLUSIVE"
        assert decision.reason == "CANDIDATE_COLLECTION_FAILED_ON_BASE"


@pytest.mark.parametrize(
    ("code", "payload"),
    [
        (2, b'{"tests":[]}'),
        (2, b'{"tests":[{"test_id":"test.py::test_x","status":"ASSERTION_FAIL"}]}'),
        (0, b'{"tests":[{"test_id":"test.py","status":"IMPORT_ERROR"}]}'),
        (
            2,
            b'{"adapter":"go","tests":[{"test_id":"test.py","status":"IMPORT_ERROR"}]}',
        ),
    ],
)
def test_inconsistent_collection_results_fail_closed(code: int, payload: bytes) -> None:
    sample = runs("fixed")[0]
    run = observe(
        RawRun("completed", "", "fixture", code, payload),
        sample.cell,
        sample.repeat_index,
        sample.revisions,
        sample.config_digest,
        sample.image_digest,
    )
    assert run.state == "infrastructure_failure"
    assert not run.tests
