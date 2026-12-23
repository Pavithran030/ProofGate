import json
import os
import subprocess
from pathlib import Path

import pytest

from proofgate.cli import main
from proofgate.config import parse_profile
from proofgate.git import InventoryError, safe_path


def fixture_git(repo: Path, *args: str, data: bytes = b"") -> str:
    env = {
        key: os.environ[key]
        for key in ("PATH", "SystemRoot", "WINDIR")
        if key in os.environ
    }
    env.update(
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_CONFIG_NOSYSTEM="1",
        GIT_AUTHOR_NAME="fixture",
        GIT_COMMITTER_NAME="fixture",
        GIT_AUTHOR_EMAIL="fixture@invalid",
        GIT_COMMITTER_EMAIL="fixture@invalid",
    )
    return (
        subprocess.run(
            ["git", *args],
            cwd=repo,
            input=data,
            env=env,
            check=True,
            stdout=subprocess.PIPE,
        )
        .stdout.decode()
        .strip()
    )


def revision(
    repo: Path, files: dict[str, tuple[str, str]], parent: str | None = None
) -> str:
    entries = bytearray()
    for path, (mode, body) in sorted(files.items()):
        oid = fixture_git(repo, "hash-object", "-w", "--stdin", data=body.encode())
        entries.extend(f"{mode} blob {oid}\t{path}\n".encode())
    tree = fixture_git(repo, "mktree", data=bytes(entries))
    parents = ["-p", parent] if parent else []
    return fixture_git(repo, "commit-tree", tree, *parents, "-m", "fixture")


@pytest.mark.parametrize(
    ("before", "after", "title", "kind", "status"),
    [
        ({}, {"README.md": ("100644", "hello")}, "fix: issue", "DOCS", "A"),
        ({"README.md": ("100644", "hello")}, {}, "", "DOCS", "D"),
        (
            {"module.py": ("100644", "x=1")},
            {"renamed.py": ("100644", "x=1")},
            "refactor: rename",
            "REFACTOR",
            "R",
        ),
        ({}, {"module.py": ("100644", "x=1")}, "docs: corrected", "UNKNOWN", "A"),
        ({}, {"module.py": ("100644", "x=1")}, "fix(parser): empty", "BUGFIX", "A"),
        ({}, {"module.py": ("100644", "x=1")}, "Feat(api): add", "FEATURE", "A"),
        ({}, {"module.py": ("100644", "x=1")}, "fix!: breaking", "UNKNOWN", "A"),
        ({}, {"module.py": ("100644", "x=1")}, "fix(a:b): odd", "UNKNOWN", "A"),
        ({}, {"module.py": ("100644", "x=1")}, "fixup: squash", "UNKNOWN", "A"),
        ({}, {"README.md": ("100755", "hello")}, "docs: amended", "UNKNOWN", "A"),
        (
            {},
            {"README.md": ("100644", "~~~python\nx=1\n~~~")},
            "docs: amended",
            "UNKNOWN",
            "A",
        ),
        (
            {},
            {"module.py": ("100644", "pass"), "uv.lock": ("100644", "")},
            "feat: new",
            "MIXED",
            "A",
        ),
    ],
)
def test_classify(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    before: dict[str, tuple[str, str]],
    after: dict[str, tuple[str, str]],
    title: str,
    kind: str,
    status: str,
) -> None:
    fixture_git(tmp_path, "init", "--template=")
    base = revision(tmp_path, before)
    head = revision(tmp_path, after, base)
    assert (
        main(
            [
                "classify",
                "--repo",
                str(tmp_path),
                "--base",
                base,
                "--head",
                head,
                "--title",
                title,
            ]
        )
        == 0
    )
    output = json.loads(capsys.readouterr().out)
    assert output["classification"]["kind"] == kind
    assert output["changes"][0]["status"] == status
    assert output["revisions"]["merge_base_sha"] == base


@pytest.mark.parametrize(
    "path",
    [b"../escape", b"CON.txt", b"-option", b"a\\b", b".git/info", b"path:alt", b""],
)
def test_unsafe_path(path: bytes) -> None:
    with pytest.raises(InventoryError):
        safe_path(path)


def test_symlink_and_missing_head(tmp_path: Path) -> None:
    fixture_git(tmp_path, "init", "--template=")
    base = revision(tmp_path, {})
    head = revision(tmp_path, {"README.md": ("120000", "elsewhere")}, base)
    for unsupported in (head, "branch", "0" * 40):
        with pytest.raises(SystemExit) as err:
            main(
                [
                    "classify",
                    "--repo",
                    str(tmp_path),
                    "--base",
                    base,
                    "--head",
                    unsupported,
                ]
            )
        assert err.value.code == 3


@pytest.mark.parametrize(
    "document",
    [
        b"schema_version: 1\nschema_version: 1",
        b"schema_version: true",
        b"schema_version: 1\nmode: require",
        b"schema_version: &version 1",
        b"schema_version: 1\nextra: []",
        b"x: [[[[[]]]]]",
        b"x" * 65537,
    ],
)
def test_invalid_profile(document: bytes) -> None:
    with pytest.raises(ValueError):
        parse_profile(document)


def test_divergent_target_controls_protection(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fixture_git(tmp_path, "init", "--template=")
    ancestor = revision(tmp_path, {})
    target = revision(
        tmp_path,
        {
            ".proofgate.yml": (
                "100644",
                "schema_version: 1\nprotected_paths: [README.md]",
            )
        },
        ancestor,
    )
    head = revision(tmp_path, {"README.md": ("100644", "Plain prose")}, ancestor)
    assert (
        main(["classify", "--repo", str(tmp_path), "--base", target, "--head", head])
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert result["revisions"]["merge_base_sha"] == ancestor
    assert result["classification"]["protected_paths"] == ["README.md"]
    assert result["classification"]["kind"] == "UNKNOWN"
