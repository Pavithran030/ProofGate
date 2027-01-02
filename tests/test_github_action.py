import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from test_classify import fixture_git, revision

from proofgate import github_action
from proofgate.github_action import ActionError, fetch_comparison, review_inputs


def event_env(base: str = "a" * 40, head: str = "b" * 40) -> dict[str, str]:
    return {
        "GITHUB_EVENT_NAME": "pull_request",
        "GITHUB_SERVER_URL": "https://github.com",
        "GITHUB_REPOSITORY": "owner/non-python-project",
        "PG_EVENT_BASE": base,
        "PG_EVENT_HEAD": head,
        "PG_EVENT_NUMBER": "42",
        "PG_EVENT_TITLE": "fix: example",
    }


@pytest.mark.parametrize(
    "path,expected_verdict,code",
    [
        ("README.md", "EXEMPT", 0),
        ("module.py", "INCONCLUSIVE", 3),
        ("module[1].py", "INCONCLUSIVE", 3),
    ],
)
def test_external_pr_without_pyproject_or_worker(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    expected_verdict: str,
    code: int,
) -> None:
    repo = tmp_path / "consumer"
    repo.mkdir()
    fixture_git(repo, "init", "--template=")
    files = {"asset-link": ("120000", "assets/image")}
    base = revision(repo, files)
    head = revision(repo, {**files, path: ("100644", "hello")}, base)
    assert not (repo / "pyproject.toml").exists()
    summary, output = tmp_path / "summary.md", tmp_path / "output.txt"
    for k, v in {
        **event_env(base, head),
        "RUNNER_TEMP": str(tmp_path),
        "GITHUB_STEP_SUMMARY": str(summary),
        "GITHUB_OUTPUT": str(output),
        "PG_GITHUB_TOKEN": "dummy-controller-token",
    }.items():
        monkeypatch.setenv(k, v)
    for key in (
        "PG_REPO",
        "PG_BASE",
        "PG_HEAD",
        "PG_REPOSITORY",
        "PG_NUMBER",
        "PG_TITLE",
        "PG_WORKER",
    ):
        monkeypatch.delenv(key, raising=False)

    def fetch(
        clone: Path,
        repository: str,
        number: int,
        target: str,
        proposed: str,
        token: str,
    ) -> None:
        assert (repository, number, target, proposed) == (
            "owner/non-python-project",
            42,
            base,
            head,
        )
        assert token == "dummy-controller-token" and "PG_GITHUB_TOKEN" not in os.environ
        shutil.copytree(repo / ".git", clone / ".git")

    monkeypatch.setattr(github_action, "fetch_comparison", fetch)
    assert github_action.main() == 0
    values = dict(line.split("=", 1) for line in output.read_text().splitlines())
    assert values["verdict"] == expected_verdict and values["exit-code"] == str(code)
    report = json.loads(Path(values["report"]).read_bytes())
    assert report["review"]["repository"] == "owner/non-python-project"
    assert report["revisions"]["head_sha"] == head
    assert "https://github.com/owner/non-python-project/pull/42" in summary.read_text(
        encoding="utf-8"
    )
    assert "dummy-controller-token" not in summary.read_text(encoding="utf-8")
    assert not list(tmp_path.glob("proofgate-objects-*"))


@pytest.mark.parametrize(
    "overrides",
    [
        {"PG_EVENT_HEAD": "HEAD"},
        {"PG_EVENT_NUMBER": "1;test"},
        {"PG_BASE": "c" * 40},
        {"GITHUB_SERVER_URL": "https://example.org"},
        {"PG_WORKER": "relative"},
    ],
)
def test_invalid_event_inputs(overrides: dict[str, str]) -> None:
    with pytest.raises(ActionError) as exc:
        review_inputs({**event_env(), **overrides})
    assert exc.value.code == 2


@pytest.mark.parametrize("stale", [False, True])
def test_fork_fallback_and_exact_head_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stale: bool
) -> None:
    base, head = "a" * 40, "b" * 40
    calls: list[list[str]] = []
    monkeypatch.setattr(shutil, "which", lambda _: "git")

    def run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess[bytes]:
        calls.append(argv)
        env = kwargs["env"]
        assert isinstance(env, dict)
        assert env["GIT_ALLOW_PROTOCOL"] == "https"
        assert env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraHeader"
        assert "dummy-token" not in str(argv)
        if f"{head}:refs/proofgate/head" in argv:
            return subprocess.CompletedProcess(argv, 1, b"")
        if argv[-1] == "refs/proofgate/base^{commit}":
            return subprocess.CompletedProcess(argv, 0, base.encode())
        if argv[-1] == "refs/proofgate/head^{commit}":
            return subprocess.CompletedProcess(
                argv, 0, ("c" * 40 if stale else head).encode()
            )
        return subprocess.CompletedProcess(argv, 0, b"")

    monkeypatch.setattr(subprocess, "run", run)
    if stale:
        with pytest.raises(ActionError, match="Fetched revisions do not match"):
            fetch_comparison(tmp_path, "owner/repo", 42, base, head, "dummy-token")
    else:
        fetch_comparison(tmp_path, "owner/repo", 42, base, head, "dummy-token")
    assert any("refs/pull/42/head:refs/proofgate/head" in call for call in calls)
    assert all("checkout" not in call and "pull" not in call for call in calls)


def test_fetch_timeout_is_diagnostic(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(shutil, "which", lambda _: "git")

    def timeout(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired("git", 90)

    monkeypatch.setattr(subprocess, "run", timeout)
    with pytest.raises(ActionError, match="timed out"):
        fetch_comparison(tmp_path, "owner/repo", 42, "a" * 40, "b" * 40, "")


@pytest.mark.parametrize(
    ("failure", "expected_code", "message"),
    [
        ("none", 0, "EXEMPT"),
        ("config", 2, "trusted .proofgate.yml or worker bundle is invalid"),
        ("worker", 3, "comparison or worker bundle is unavailable"),
        ("revision", 3, "Comparison unavailable"),
    ],
)
def test_manual_clone_and_action_diagnostics(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    failure: str,
    expected_code: int,
    message: str,
) -> None:
    repo = tmp_path / "consumer"
    repo.mkdir()
    fixture_git(repo, "init", "--template=")
    files = (
        {".proofgate.yml": ("100644", "schema_version: invalid\n")}
        if failure == "config"
        else {}
    )
    base = revision(repo, files)
    path = "module.py" if failure == "worker" else "README.md"
    head = revision(repo, {**files, path: ("100644", "hello")}, base)
    summary, output = tmp_path / "summary.md", tmp_path / "output.txt"
    for key, value in {
        "PG_REPO": str(repo),
        "PG_BASE": base,
        "PG_HEAD": "a" * 40 if failure == "revision" else head,
        "PG_REPOSITORY": "owner/repo",
        "PG_NUMBER": "1",
        "PG_TITLE": "fix: change",
        "PG_WORKER": str(tmp_path / "missing") if failure == "worker" else "",
        "RUNNER_TEMP": str(tmp_path),
        "GITHUB_STEP_SUMMARY": str(summary),
        "GITHUB_OUTPUT": str(output),
    }.items():
        monkeypatch.setenv(key, value)
    assert github_action.main() == expected_code
    assert message in summary.read_text(encoding="utf-8")
    assert f"exit-code={expected_code}" in output.read_text()
    assert (repo / ".git").is_dir()


def test_action_reports_missing_runner_environment(monkeypatch):
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    assert github_action.main() == 2


def test_title_falls_back_to_event_for_whitespace():
    assert review_inputs({**event_env(), "PG_TITLE": "   "})[3] == "fix: example"
