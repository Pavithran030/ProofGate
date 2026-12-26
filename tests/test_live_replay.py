"""Opt-in acceptance test on a provisioned disposable Linux worker."""

import os
from pathlib import Path

import pytest
from test_classify import fixture_git

from proofgate.verification import verify


def make_revision(
    repo: Path, head: bool, parent: str | None = None, adapter: str = "pytest"
) -> str:
    files = {
        "tests/test_original.py": "from calc import f\ndef test_positive(): assert f(2)==2\n",
        "calc.py": "def f(n): return n\n" if head else "def f(n): return n or 1\n",
    }
    if head:
        files["tests/test_empty.py"] = (
            "from calc import f\ndef test_zero(): assert f(0)==0\n"
        )
    if adapter == "jest":
        files = {
            ".proofgate.yml": "schema_version: 1\nadapter: jest\n",
            "calc.js": "module.exports = n => n;\n"
            if head
            else "module.exports = n => n || 1;\n",
            "calc.test.js": "const f = require('./calc');test('positive',()=>expect(f(2)).toBe(2));\n",
        }
        if head:
            files["zero.test.js"] = (
                "const f = require('./calc');test('zero',()=>expect(f(0)).toBe(0));\n"
            )
    if adapter == "jest-ts":
        files = {
            ".proofgate.yml": "schema_version: 1\nadapter: jest-ts\n",
            "calc.ts": "export function f(n: number): number { return "
            + ("n" if head else "n || 1")
            + "; }\n",
            "orig.test.ts": "import {f} from './calc'; test('positive', () => expect(f(2)).toBe(2));",
        }
        if head:
            files["zero.test.tsx"] = (
                "import {f} from './calc'; test('zero', () => expect(f(0)).toBe(0));"
            )
    if adapter == "go":
        files = {
            ".proofgate.yml": "schema_version: 1\nadapter: go\n",
            "go.mod": "module example.org/calc\n\ngo 1.22\n",
            "calc.go": "package calc\nfunc F(n int) int { return n }\n"
            if head
            else "package calc\nfunc F(n int) int { if n==0 {return 1}; return n }\n",
            "calc_test.go": 'package calc\nimport "testing"\nfunc TestPositive(t *testing.T){ if F(2)!=2 {t.Fatal("positive")} }\n',
        }
        if head:
            files["zero_test.go"] = (
                'package calc\nimport "testing"\nfunc TestZero(t *testing.T){if F(0)!=0 {t.Fatal("zero")} }\n'
            )
    for name, content in files.items():
        oid = fixture_git(repo, "hash-object", "-w", "--stdin", data=content.encode())
        fixture_git(repo, "update-index", "--add", "--cacheinfo", "100644", oid, name)
    tree = fixture_git(repo, "write-tree")
    return fixture_git(
        repo, "commit-tree", tree, *(["-p", parent] if parent else []), "-m", "fixture"
    )


@pytest.mark.parametrize(
    ("adapter", "env"),
    [
        ("pytest", "PROOFGATE_TEST_VM_BUNDLE"),
        ("jest", "PROOFGATE_TEST_JEST_VM_BUNDLE"),
        ("jest-ts", "PROOFGATE_TEST_TYPESCRIPT_VM_BUNDLE"),
        ("go", "PROOFGATE_TEST_GO_VM_BUNDLE"),
    ],
)
def test_live_assertion_transition(tmp_path: Path, adapter: str, env: str) -> None:
    if not os.environ.get(env):
        pytest.skip("requires approved disposable KVM worker with the selected adapter")
    fixture_git(tmp_path, "init", "--template=")
    base = make_revision(tmp_path, False, adapter=adapter)
    head = make_revision(tmp_path, True, base, adapter=adapter)
    report = verify(
        tmp_path,
        base,
        head,
        "fix: preserve zero",
        Path(os.environ[env]),
    )
    assert not report.operational_error
    assert (
        report.class_aware.verdict
        == report.strict.verdict
        == ("INCONCLUSIVE" if adapter == "go" else "VERIFIED")
    )
    assert len(report.runs) == 12
    assert all(
        any(
            t.status == ("RUNTIME_ERROR" if adapter == "go" else "ASSERTION_FAIL")
            for t in r.tests
        )
        for r in report.runs
        if r.cell == "BH"
    )
