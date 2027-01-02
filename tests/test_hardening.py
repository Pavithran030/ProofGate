"""Regression cases for silent exemptions, lost evidence and avoidable failures."""

import json
import os
import runpy
import sqlite3
import subprocess
import sys
from datetime import date
from http.client import IncompleteRead
from pathlib import Path

import pytest
from test_classify import fixture_git

from proofgate import metadata
from proofgate.cli import main
from proofgate.config import parse_profile
from proofgate.git import InventoryError, safe_path
from proofgate.policy import evaluate
from proofgate.replay import Blob, plan, without_declarations
from proofgate.replay import test_file as is_test_file
from proofgate.verification import Report, verify

Files = dict[str, tuple[str, str]]


def commit(repo: Path, files: Files, parent: str | None = None) -> str:
    fixture_git(repo, "read-tree", "--empty")
    for path, (mode, body) in files.items():
        oid = fixture_git(repo, "hash-object", "-w", "--stdin", data=body.encode())
        fixture_git(
            repo,
            *("-c", "core.protectNTFS=false", "update-index", "--add"),
            *("--cacheinfo", mode, oid, path),
        )
    tree = fixture_git(repo, "write-tree")
    return fixture_git(
        repo, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", "fixture"
    )


def advisory(repo: Path, before: Files, after: Files) -> Report:
    fixture_git(repo, "init", "--template=")
    base = commit(repo, before)
    return verify(
        repo, base, commit(repo, after, base), "fix: issue", None, advisory=True
    )


@pytest.mark.parametrize(
    "path",
    [
        "docs/requirements-dev.txt",
        "docs/constraints.txt",
        "docs/requirements/build.txt",
        "docs/requirements.in",
        "setup.py",
    ],
)
def test_dependency_inputs_are_never_exempt(tmp_path: Path, path: str) -> None:
    report = advisory(tmp_path, {}, {path: ("100644", "somepackage\n")})
    assert report.classification.kind == "DEPENDENCY"
    assert report.classification.protected_paths == (path,)
    assert report.class_aware.verdict == "INCONCLUSIVE"


def test_ordinary_documentation_stays_exempt(tmp_path: Path) -> None:
    report = advisory(tmp_path, {}, {"docs/notes.txt": ("100644", "Plain prose.\n")})
    assert report.class_aware.verdict == "EXEMPT"


@pytest.mark.parametrize(
    ("before", "after", "status"),
    [
        ({}, {"README.md": ("120000", "other.md")}, "A"),
        ({"README.md": ("120000", "a")}, {"README.md": ("100644", "a")}, "T"),
        ({"Readme.md": ("100644", "hello")}, {"README.md": ("100644", "hello")}, "R"),
        ({}, {"{{slug}}/it's #1.py": ("100644", "x")}, "A"),
        ({}, {"aux.py": ("100644", "x")}, "A"),
    ],
)
def test_advisory_reports_changes_it_cannot_replay(
    tmp_path: Path, before: Files, after: Files, status: str
) -> None:
    report = advisory(tmp_path, before, after)
    assert [change.status for change in report.changes] == [status]
    modes = {mode for mode, _ in (*before.values(), *after.values())}
    assert report.class_aware.verdict == "INCONCLUSIVE"
    if "120000" in modes:
        assert report.classification.manual_review
        # Replay and the standalone CLI still refuse to materialize these.
        with pytest.raises(InventoryError):
            verify(
                tmp_path,
                report.revisions.target_sha,
                report.revisions.head_sha,
                "",
                None,
            )


@pytest.mark.parametrize(
    "path", [b"../x", b"a//b", b".git/config", b"a\nb", "a\u202eb".encode(), b"\xff"]
)
def test_reported_paths_remain_bounded(path: bytes) -> None:
    with pytest.raises(InventoryError):
        safe_path(path, metadata_only=True)


@pytest.mark.parametrize("glob", ["docs/", "/src/**", "./a.py", "a//b", "../x"])
def test_unmatchable_protection_is_rejected(glob: str) -> None:
    with pytest.raises(ValueError):
        parse_profile(f'schema_version: 1\nprotected_paths: ["{glob}"]'.encode())


@pytest.mark.parametrize(
    ("method", "flagged"),
    [
        ("    def test_new(self):\n        assert 2\n", False),
        ("    def test_new(self, x=side_effect()):\n        assert 2\n", True),
        ("    def setup_method(self):\n        patch()\n", True),
    ],
)
def test_method_added_to_existing_test_class(method: str, flagged: bool) -> None:
    path = "tests/test_a.py"
    old = b"class TestA:\n    def test_old(self):\n        assert 1\n"
    _, candidates, flags = plan(
        {path: Blob("a" * 40, "100644", old)},
        {path: Blob("b" * 40, "100644", old + method.encode())},
    )
    assert ("EXISTING_TEST_EDITED" in flags) == flagged
    assert candidates == ((f"{path}::TestA::test_new",) if "test_new" in method else ())


@pytest.mark.parametrize(
    "source",
    ["test.failing('a', f)", "xtest('a', f)", "test.concurrent.only('a', f)"],
)
def test_jest_selection_variants(source: str) -> None:
    blob = Blob("a" * 40, "100644", source.encode())
    assert (
        "JEST_TEST_SELECTION_CHANGED" in plan({}, {"a.test.js": blob}, None, "jest")[2]
    )


@pytest.mark.parametrize(
    ("adapter", "path"), [("go", "pkg/testdata/a.go"), ("jest", "src/__mocks__/a.js")]
)
def test_adapter_fixture_changes_need_review(adapter: str, path: str) -> None:
    blob = Blob("a" * 40, "100644", b"fixture")
    assert "TEST_DEPENDENCY_CHANGED" in plan({}, {path: blob}, None, adapter)[2]


def test_operational_reason_is_not_masked() -> None:
    flags = ("PROTECTED_PATH", "execution_deadline")
    assert evaluate("BUGFIX", ("t",), flags, (), 3).reason == "execution_deadline"


pytest_plugins = ("pytester",)


def test_unmet_expectations_are_assertion_failures(pytester: pytest.Pytester) -> None:
    worker = Path(__file__).resolve().parents[1] / "worker" / "pytest_runner.py"
    recorder = runpy.run_path(str(worker))["Recorder"](None)
    pytester.makepyfile(
        test_case="""
        import pytest

        @pytest.fixture
        def broken():
            pytest.fail("setup")

        def test_raises():
            with pytest.raises(ValueError):
                pass

        def test_fail():
            pytest.fail("unmet")

        def test_error():
            {}["x"]

        def test_setup(broken):
            pass

        def test_usage():
            pytest.fail("usage", pytrace=False)
        """
    )
    pytester.inline_run("-q", "--confcutdir=.", plugins=[recorder])
    assert {t.split("::")[1]: s for t, s in recorder.outcomes.items()} == {
        "test_raises": "ASSERTION_FAIL",
        "test_fail": "ASSERTION_FAIL",
        "test_error": "RUNTIME_ERROR",
        "test_setup": "RUNTIME_ERROR",
        "test_usage": "RUNTIME_ERROR",
    }


def test_redirected_output_supports_unicode(tmp_path: Path) -> None:
    fixture_git(tmp_path, "init", "--template=")
    base = commit(tmp_path, {})
    result = subprocess.run(
        [
            *(sys.executable, "-m", "proofgate.cli", "verify", "--dry-run"),
            *("--repo", str(tmp_path), "--base", base, "--head", base),
            *("--repository", "org/repo", "--title", "fix: a \u2192 b"),
        ],
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        stdout=subprocess.PIPE,
        check=True,
    )
    assert json.loads(result.stdout.decode())["review"]["title"] == "fix: a \u2192 b"


def test_missing_output_directory_fails_before_replay(tmp_path: Path) -> None:
    args = ["--repo", ".", "--base", "a" * 40, "--head", "b" * 40]
    with pytest.raises(SystemExit) as exc:
        main(["verify", *args, "--output", str(tmp_path / "absent" / "r.json")])
    assert exc.value.code == 2


def _campaign(tmp_path: Path, profile: str) -> list[str]:
    repo = tmp_path / "org" / "repo"
    repo.mkdir(parents=True)
    fixture_git(repo, "init", "--template=")
    files = {".proofgate.yml": ("100644", profile)}
    base = commit(repo, files)
    head = commit(repo, {**files, "README.md": ("100644", "Hello")}, base)
    row = {
        "repository": "org/repo",
        "number": 1,
        "target": base,
        "head": head,
        "title": "",
        "stratum": "docs",
        "population": 1,
        "selected": 1,
        "seed": 1,
    }
    (tmp_path / "rows.jsonl").write_text(json.dumps(row))
    return [
        *("bench", "replay", "--repos", str(tmp_path)),
        *("--manifest", str(tmp_path / "rows.jsonl")),
        *("--db", str(tmp_path / "state.sqlite")),
    ]


def test_campaign_separates_configuration_failures(tmp_path: Path) -> None:
    assert main(_campaign(tmp_path, "schema_version: 9")) == 0
    db = sqlite3.connect(tmp_path / "state.sqlite")
    try:
        rows = db.execute("SELECT exclusion FROM attempts").fetchall()
    finally:
        db.close()
    assert rows == [("CONFIGURATION_INVALID",)]


def test_bad_worker_bundle_does_not_consume_a_campaign(tmp_path: Path) -> None:
    args = _campaign(tmp_path, "schema_version: 1")
    (tmp_path / "worker.json").write_text("{}")
    with pytest.raises(SystemExit) as exc:
        main([*args, "--worker", str(tmp_path)])
    assert exc.value.code == 3
    assert not (tmp_path / "state.sqlite").exists()


@pytest.mark.parametrize("truncated", [False, True])
def test_metadata_paging(monkeypatch: pytest.MonkeyPatch, truncated: bool) -> None:
    def pull(number: int) -> dict[str, object]:
        stamp = "2026-01-02T00:00:00Z"
        return {
            "number": number,
            "title": "t",
            "merged_at": stamp,
            "updated_at": stamp,
            "base": {"sha": "a" * 40},
            "head": {"sha": "b" * 40},
        }

    # The last item of page one shifts onto page two between requests.
    pages = [[pull(n) for n in range(1, 101)], [pull(100), pull(101)]]

    class Connection:
        status = 200

        def __init__(self, *args: object, **kwargs: object) -> None: ...
        def request(self, *args: object, **kwargs: object) -> None: ...
        def close(self) -> None: ...
        def getresponse(self) -> "Connection":
            return self

        def read(self, limit: int) -> bytes:
            if truncated:
                raise IncompleteRead(b"")
            return json.dumps(pages.pop(0)).encode()

    monkeypatch.setattr(metadata, "HTTPSConnection", Connection)
    window = (date(2026, 1, 1), date(2026, 1, 3))
    if truncated:
        with pytest.raises(OSError):
            metadata.collect("org/repo", *window, 5)
    else:
        result = json.loads(metadata.collect("org/repo", *window, 5))
        assert [row["number"] for row in result["rows"]] == list(range(1, 102))


def test_declarations_do_not_count_against_candidate_coverage() -> None:
    source = b"""import os
LIMIT = 3
@wrap
def f(
    a,
    b,
):
    import json
    return a
class C:
    x = 1
    def m(self):
        return 2
def g(): return 3
"""
    # Constants, bodies and one-line functions still need candidate execution.
    assert without_declarations(source, list(range(1, 15))) == [2, 8, 9, 11, 13, 14]
    assert without_declarations(b"def broken(", [1]) == [1]


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("tests/test_a.py", True),
        ("test/a_test.py", True),
        ("src/pkg/tests/unit/test_a.py", True),
        ("test_root.py", True),
        ("src/ab_test.py", False),
        ("src/test_client.py", False),
        ("tests/helper.py", False),
    ],
)
def test_planner_and_runner_agree_on_python_tests(
    tmp_path: Path, path: str, expected: bool
) -> None:
    worker = Path(__file__).resolve().parents[1] / "worker" / "pytest_runner.py"
    target = tmp_path / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("")
    roots = runpy.run_path(str(worker))["full_suite"](tmp_path)
    assert is_test_file(path) is expected
    if expected:
        assert len(roots) == 1 and (path == roots[0] or path.startswith(roots[0] + "/"))
    elif path.startswith("src/"):
        assert roots == []


def test_criss_cross_history_is_reported_without_exemption(tmp_path: Path) -> None:
    fixture_git(tmp_path, "init", "--template=")
    root = commit(tmp_path, {})
    left = commit(tmp_path, {"a.md": ("100644", "a")}, root)
    right = commit(tmp_path, {"b.md": ("100644", "b")}, root)
    tree = commit(tmp_path, {"README.md": ("100644", "x")}) + "^{tree}"
    merges = [
        fixture_git(tmp_path, "commit-tree", tree, "-p", a, "-p", b, "-m", m)
        for a, b, m in ((left, right, "one"), (right, left, "two"))
    ]
    report = verify(tmp_path, merges[0], merges[1], "", None, advisory=True)
    assert "AMBIGUOUS_MERGE_BASE" in report.integrity_flags
    assert report.class_aware.verdict == "INCONCLUSIVE"
    assert not report.operational_error
    with pytest.raises(InventoryError):
        verify(tmp_path, merges[0], merges[1], "", None)
