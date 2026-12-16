import json
from pathlib import Path
from runpy import run_path

import pytest
from test_classify import fixture_git
from test_live_replay import make_revision

from proofgate.verification import verify


def test_go_event_identity_and_package_failure(tmp_path: Path) -> None:
    normalize = run_path(
        str(Path(__file__).resolve().parents[1] / "worker" / "go_runner.py")
    )["normalize"]
    pkg = "example.org/m/nested"
    events = [
        json.dumps({"Package": pkg, "Action": action, **detail})
        for action, detail in [
            ("start", {}),
            ("fail", {"Test": "TestZero/empty"}),
            ("fail", {"Test": "TestZero"}),
            ("fail", {}),
        ]
    ]
    index = {"nested": {"TestZero": "nested/zero_test.go"}}
    assert normalize(events, index, "example.org/m", 1) == {
        "nested/zero_test.go::TestZero/empty": "RUNTIME_ERROR",
        "nested/zero_test.go::TestZero": "RUNTIME_ERROR",
    }
    with pytest.raises(ValueError):
        normalize(events[:1] + events[-1:], index, "example.org/m", 1)


def test_go_controller_without_worker(tmp_path: Path) -> None:
    fixture_git(tmp_path, "init", "--template=")
    base = make_revision(tmp_path, False, adapter="go")
    head = make_revision(tmp_path, True, base, adapter="go")
    report = verify(tmp_path, base, head, "fix: zero", None)
    assert report.adapter == "go"
    assert report.candidates == ("zero_test.go",)
    assert report.class_aware.reason == "WORKER_UNAVAILABLE"
