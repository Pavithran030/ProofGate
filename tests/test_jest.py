import json
from pathlib import Path
from runpy import run_path

import pytest
from test_classify import fixture_git, revision

from proofgate.config import Profile, parse_profile
from proofgate.replay import Blob, plan
from proofgate.sandbox.base import RawRun
from proofgate.sandbox.qemu import QemuBackend
from proofgate.verification import verify


@pytest.mark.parametrize(
    ("adapter", "suite"), [("jest", "calc.test.js"), ("jest-ts", "calc.test.tsx")]
)
def test_guest_normalization(tmp_path: Path, adapter: str, suite: str) -> None:
    normalize = run_path(
        str(Path(__file__).resolve().parents[1] / "worker" / "jest_runner.py")
    )["normalize"]
    case = {
        "fullName": "math handles zero",
        "status": "failed",
        "failureDetails": [{"matcherResult": {"pass": False}}],
    }
    report = {
        "success": False,
        "numRuntimeErrorTestSuites": 0,
        "numTotalTests": 1,
        "numFailedTests": 1,
        "testResults": [{"name": str(tmp_path / suite), "assertionResults": [case]}],
    }
    assert normalize(report, tmp_path, 1, adapter) == (
        1,
        [{"test_id": f"{suite}::math handles zero", "status": "ASSERTION_FAIL"}],
    )
    case["failureDetails"] = []
    assert normalize(report, tmp_path, 1, adapter)[1][0]["status"] == "RUNTIME_ERROR"
    report["numRuntimeErrorTestSuites"] = 1
    with pytest.raises(ValueError):
        normalize(report, tmp_path, 1, adapter)


def test_typescript_plan_and_mixed_language_review(tmp_path: Path) -> None:
    fixture_git(tmp_path, "init", "--template=")
    files = {".proofgate.yml": ("100644", "schema_version: 1\nadapter: jest-ts")}
    base = revision(tmp_path, files)
    files.update(
        {
            "a.ts": ("100644", "export const a = 1"),
            "a.test.tsx": ("100644", "test()"),
        }
    )
    head = revision(tmp_path, files, base)
    report = verify(tmp_path, base, head, "fix: issue", None)
    assert report.adapter == "jest-ts" and report.candidates == ("a.test.tsx",)
    assert "WORKER_UNAVAILABLE" in report.integrity_flags
    for path in ("lib.py", "lib.rs", "Lib.java"):
        files[path] = ("100644", "fixture")
    mixed = revision(tmp_path, files, base)
    report = verify(tmp_path, base, mixed, "fix: issue", None)
    assert report.classification.kind == "MIXED" and not report.runs
    assert {c.new_path for c in report.changes} == {
        "lib.py",
        "lib.rs",
        "Lib.java",
        "a.ts",
        "a.test.tsx",
    }
    assert report.class_aware.verdict == "INCONCLUSIVE"
    assert {
        "language:Python",
        "language:TypeScript",
        "language:Rust",
        "language:Java",
    } <= set(report.classification.reasons)


def test_js_overlay_limits() -> None:
    _, _, focused = plan(
        {},
        {"added.test.js": Blob("c" * 40, "100644", b"test.only('one', callback)")},
        adapter="jest",
    )
    assert "JEST_TEST_SELECTION_CHANGED" in focused
    blob = Blob("a" * 40, "100644", b"fixture")
    _, _, flags = plan(
        {"a.test.js": blob},
        {"a.test.js": Blob("b" * 40, "100644", b"new"), "__tests__/other.js": blob},
        adapter="jest",
    )
    assert set(flags) == {
        "EXISTING_TEST_EDITED",
        "TEST_DEPENDENCY_CHANGED",
        "UNSUPPORTED_JEST_TEST_LAYOUT",
    }
    assert Profile(schema_version=1).adapter == "pytest"
    assert parse_profile(b"schema_version: 1\nadapter: jest").adapter == "jest"


def test_candidate_only_diff_coverage(tmp_path: Path) -> None:
    coverage = run_path(
        str(Path(__file__).resolve().parents[1] / "worker" / "jest_runner.py")
    )["diff_coverage"]
    changed = {"code.js": [2, 3, 4]}
    totals = {
        str(tmp_path / "code.js"): {
            "statementMap": {str(n): {"start": {"line": n}} for n in (1, 2, 3)}
        }
    }
    focused = {"seen": ["candidate.test.js"], "hits": {"code.js": [2]}}
    assert coverage(tmp_path, changed, focused["seen"], totals, focused) == {
        "code.js": [[2, 3], [2]]
    }
    assert coverage(tmp_path, changed, ["missing.test.js"], totals, focused) is None


def test_trusted_jest_profile_reaches_both_policies(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fixture_git(tmp_path, "init", "--template=")
    original = {
        ".proofgate.yml": ("100644", "schema_version: 1\nadapter: jest"),
        "calc.js": ("100644", "old"),
        "orig.test.js": ("100644", "original"),
    }
    base = revision(tmp_path, original)
    head = revision(
        tmp_path,
        {
            **original,
            "calc.js": ("100644", "new"),
            "zero.test.js": ("100644", "candidate"),
        },
        base,
    )
    (tmp_path / "worker.json").write_text(
        json.dumps({"kernel_sha256": "a" * 64, "initramfs_sha256": "b" * 64})
    )

    def fixture_run(self: QemuBackend, payload: bytes) -> RawRun:
        request = json.loads(payload)
        assert request["adapter"] == "jest"
        paths = {p for p, _, _ in request["files"]}
        failure = request["candidate_only"]
        tests = (
            [] if failure else [{"test_id": "orig.test.js::positive", "status": "PASS"}]
        )
        if "zero.test.js" in paths:
            tests.append(
                {
                    "test_id": "zero.test.js::zero",
                    "status": "ASSERTION_FAIL" if failure else "PASS",
                }
            )
        return RawRun(
            "completed",
            "fixture",
            "fixture",
            int(failure),
            json.dumps({"adapter": "jest", "tests": tests}).encode(),
        )

    monkeypatch.setattr(QemuBackend, "execute", fixture_run)
    report = verify(tmp_path, base, head, "fix: preserve zero", tmp_path)
    assert report.class_aware.verdict == report.strict.verdict == "VERIFIED"
    assert len(report.runs) == 12
    assert {r.adapter_version for r in report.runs} == {"jest-v1"}
