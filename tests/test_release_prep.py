import hashlib
import json
import os
import re
import runpy
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import pytest
import yaml  # type: ignore[import-untyped]
from pydantic import ValidationError
from test_verification import runs

from proofgate.bench import Candidate, ManifestRow
from proofgate.config import Profile
from proofgate.models import Observation
from proofgate.policy import evaluate
from proofgate.verification import Report

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(os.name != "posix", reason="POSIX guest file metadata")
def test_guest_reads_only_single_link_runner_owned_results(tmp_path: Path) -> None:
    reader = runpy.run_path(str(ROOT / "worker" / "guest.py"))["read_outcomes"]
    reader.__globals__.update(WORK=tmp_path, RUNNER_UID=os.getuid())
    result = tmp_path / "outcomes.json"
    result.write_bytes(b"test record")
    assert reader() == b"test record"
    os.link(result, tmp_path / "second")
    with pytest.raises(ValueError, match="invalid result"):
        reader()
    (tmp_path / "second").unlink()
    reader.__globals__["RUNNER_UID"] = os.getuid() + 1
    with pytest.raises(ValueError, match="invalid result"):
        reader()


def test_action_passes_untrusted_inputs_only_through_environment() -> None:
    action = yaml.safe_load((ROOT / "action.yml").read_text(encoding="utf-8"))
    assert action["inputs"]["worker"]["default"] == ""
    setup, step = action["runs"]["steps"]
    assert all("${{" not in item["run"] for item in (setup, step))
    assert 'sync --project "$GITHUB_ACTION_PATH" --locked --no-dev' in setup["run"]
    assert 'UV_PROJECT_ENVIRONMENT="$bootstrap/controller"' in setup["run"]
    assert "PG_GITHUB_TOKEN" not in setup.get("env", {})
    assert step["env"]["PG_WORKER"] == "${{ inputs.worker }}"
    assert step["env"]["PG_REPOSITORY"] == "${{ inputs.repository }}"
    assert step["env"]["PG_NUMBER"] == "${{ inputs.pr-number }}"
    assert '"$PG_PYTHON" -I -m proofgate.github_action' in step["run"]
    assert action["outputs"]["review"]["value"] == "${{ steps.verify.outputs.review }}"

    consumer = yaml.safe_load(
        (ROOT / "examples/github-workflow.yml").read_text(encoding="utf-8")
    )
    assert consumer["permissions"] == {"contents": "read"}
    assert consumer == yaml.safe_load(
        (ROOT / ".github/workflows/proofgate-report.yml").read_bytes()
    )


def test_workflow_resolves_upstream_main_and_runs_that_controller() -> None:
    path = ROOT / ".github/workflows/proofgate-report.yml"
    workflow = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert workflow["permissions"] == {"contents": "read"}
    resolve, checkout, review = workflow["jobs"]["report"]["steps"]
    assert resolve["id"] == "controller"
    assert (
        "https://github.com/Pavithran030/ProofGate.git refs/heads/main"
        in resolve["run"]
    )
    assert "github.event" not in resolve["run"]
    assert re.fullmatch(r"actions/checkout@[0-9a-f]{40}", checkout["uses"])
    assert checkout["with"] == {
        "repository": "Pavithran030/ProofGate",
        "ref": "${{ steps.controller.outputs.sha }}",
        "path": "proofgate-controller",
        "persist-credentials": False,
    }
    assert review["uses"] == "./proofgate-controller"


def test_all_published_schemas_match_models() -> None:
    pairs = [
        ("schemas/observation-v1.json", Observation),
        ("schemas/config-v1.json", Profile),
        ("schemas/result-v1.json", Report),
        ("schemas/benchmark-v1.json", ManifestRow),
    ]
    for relative, model in pairs:
        actual = json.loads((ROOT / relative).read_bytes())
        assert actual == model.model_json_schema(), relative


def test_report_tool_version_backwards_compatibility() -> None:
    sample = runs("fixed")
    base = {
        "revisions": sample[0].revisions.model_dump(),
        "config_digest": sample[0].config_digest,
        "worker_digest": None,
        "classification": {
            "kind": "DOCS",
            "reasons": ["docs"],
            "protected_paths": [],
            "manual_review": False,
            "conflict": False,
        },
        "candidates": [],
        "integrity_flags": [],
        "required_repeats": 3,
        "operational_error": False,
        "runs": [],
        "class_aware": evaluate("DOCS", (), (), (), 3).model_dump(),
        "strict": evaluate("DOCS", (), (), (), 3, strict=True).model_dump(),
    }
    assert Report.model_validate_json(json.dumps(base)).tool_version == version(
        "proofgate"
    )
    for prior in ("0.1.0.dev0", "0.1.0a1", "0.1.0", "0.2.1b1", "1.0.1"):
        assert (
            Report.model_validate_json(
                json.dumps({**base, "tool_version": prior})
            ).tool_version
            == prior
        )
    with pytest.raises(ValidationError):
        Report.model_validate_json(
            json.dumps({**base, "tool_version": "not a version"})
        )


@pytest.mark.parametrize(
    ("repo", "valid"),
    [
        ("org/repo", True),
        ("org/my.pkg", True),
        ("my.org/repo-1_2", True),
        ("org/..", False),
        ("org/.", False),
        ("./repo", False),
        ("../repo", False),
        ("org/sub/repo", False),
    ],
)
def test_candidate_repository_validation(repo: str, valid: bool) -> None:
    payload = {
        "repository": repo,
        "number": 1,
        "target": "a" * 40,
        "head": "b" * 40,
        "title": "docs: check",
        "stratum": "docs",
    }
    if valid:
        assert Candidate.model_validate(payload).repository == repo
    else:
        with pytest.raises(ValidationError):
            Candidate.model_validate(payload)


@pytest.mark.parametrize("adapter", ["pytest", "jest", "go"])
def test_guest_empty_candidate_only_includes_adapter(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    adapter: str,
) -> None:
    import base64

    work = tmp_path / "work"
    work.mkdir()
    req = tmp_path / "request.json"
    req.write_text(
        json.dumps(
            {
                "version": 1,
                "adapter": adapter,
                "files": [],
                "selected": [],
                "candidate_only": True,
                "coverage": None,
                "candidates": [],
            }
        )
    )
    ns = runpy.run_path(str(ROOT / "worker" / "guest.py"))
    main_fn = ns["main"]
    main_fn.__globals__["WORK"] = work
    main_fn.__globals__["REQUEST"] = req
    monkeypatch.setattr("os.chown", lambda *args: None, raising=False)
    if adapter == "go":
        real_read_text = Path.read_text

        def fake_read_text(self: Path, *args: object, **kwargs: object) -> str:
            if self == Path("/proc/cmdline"):
                return "proofgate.workspace_mb=128\n"
            return real_read_text(self, *args, **kwargs)  # type: ignore[arg-type]

        monkeypatch.setattr(Path, "read_text", fake_read_text)
        monkeypatch.setattr("subprocess.run", lambda *args, **kwargs: None)
    main_fn()
    line = capsys.readouterr().out.strip()
    assert line.startswith("PROOFGATE/1 5 ")
    decoded = json.loads(base64.b64decode(line.split(" ", 2)[2]))
    assert decoded == {"adapter": adapter, "tests": []}


def test_build_bundle_hashes_and_overlay(tmp_path: Path) -> None:
    kernel = tmp_path / "bzImage"
    base = tmp_path / "base.cpio"
    out = tmp_path / "bundle"
    kernel.write_bytes(b"DUMMY-KERNEL")
    base.write_bytes(b"DUMMY-INITRD")
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "worker" / "build_bundle.py"),
            "--kernel",
            str(kernel),
            "--base-initramfs",
            str(base),
            "--out",
            str(out),
        ],
        check=True,
    )
    meta = json.loads((out / "worker.json").read_text())
    assert (
        meta["kernel_sha256"]
        == hashlib.sha256((out / "kernel").read_bytes()).hexdigest()
    )
    assert (
        meta["initramfs_sha256"]
        == hashlib.sha256((out / "initramfs").read_bytes()).hexdigest()
    )
    overlay = (out / "initramfs").read_bytes()
    for name in (
        b"init",
        b"opt/proofgate/guest.py",
        b"opt/proofgate/pytest_runner.py",
        b"opt/proofgate/jest_runner.py",
        b"opt/proofgate/go_runner.py",
        b"opt/proofgate/index_tests.go",
        b"opt/proofgate/jest_coverage.cjs",
        b"TRAILER!!!",
    ):
        assert name in overlay
