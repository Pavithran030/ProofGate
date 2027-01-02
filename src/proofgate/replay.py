"""Construct bounded source/test combinations from immutable Git blobs."""

import ast
import base64
import io
import json
import re
import tempfile
from dataclasses import dataclass

from proofgate.git import InventoryError, ObjectReader, safe_path


@dataclass(frozen=True)
class Blob:
    oid: str
    mode: str
    data: bytes


def snapshot(
    reader: ObjectReader, revision: str, cache: dict[str, bytes]
) -> dict[str, Blob]:
    files: dict[str, Blob] = {}
    entries: dict[str, tuple[str, str, int]] = {}
    missing: dict[str, int] = {}
    total = 0
    for row in reader.git("ls-tree", "-rz", "-l", revision).split(b"\0")[:-1]:
        header, raw_path = row.split(b"\t", 1)
        mode, kind, oid, size = header.decode("ascii").split()
        path = safe_path(raw_path)
        if kind != "blob" or mode not in {"100644", "100755"}:
            raise InventoryError("unsupported snapshot entry")
        total += int(size)
        if len(entries) >= 4096 or total > 16 << 20 or int(size) > 2 << 20:
            raise InventoryError("snapshot exceeds replay budget")
        entries[path] = (oid, mode, int(size))
        if oid not in cache:
            missing[oid] = int(size)
    if missing:
        with tempfile.TemporaryFile() as queries:
            for oid in missing:
                queries.write(oid.encode() + b"\n")
            queries.seek(0)
            batch = io.BytesIO(
                reader.git(
                    "cat-file",
                    "--batch",
                    stdin=queries.fileno(),
                    limit=total + len(missing) * 100,
                )
            )
        for oid, size_bytes in missing.items():
            if batch.readline() != f"{oid} blob {size_bytes}\n".encode():
                raise InventoryError("unexpected blob header")
            data = batch.read(size_bytes)
            if len(data) != size_bytes or batch.read(1) != b"\n":
                raise InventoryError("incomplete blob")
            cache[oid] = data
        if batch.read(1):
            raise InventoryError("unexpected blob data")
    for path, (oid, mode, _) in entries.items():
        data = cache[oid]
        if data.startswith(b"version https://git-lfs.github.com/spec/"):
            raise InventoryError("LFS object unavailable")
        files[path] = Blob(oid, mode, data)
    return files


SOURCE_SUFFIXES = {
    "pytest": (".py",),
    "go": (".go",),
    "jest": (".js",),
    "jest-ts": (".js", ".ts", ".tsx"),
}


def test_file(path: str, adapter: str = "pytest") -> bool:
    if adapter == "go":
        return path.endswith("_test.go")
    if adapter == "jest-ts":
        return path.endswith(
            (".test.ts", ".spec.ts", ".test.tsx", ".spec.tsx", ".test.js", ".spec.js")
        )
    if adapter == "jest":
        return path.endswith((".test.js", ".spec.js"))
    *parents, name = path.split("/")
    if not name.endswith(".py"):
        return False
    # Elsewhere, names such as src/ab_test.py are often production modules.
    if not parents:
        return name.startswith("test_")
    return in_test_directory(path) and (
        name.startswith("test_") or name.endswith("_test.py")
    )


def in_test_directory(path: str) -> bool:
    return not {"tests", "test"}.isdisjoint(path.split("/")[:-1])


def without_declarations(data: bytes, lines: list[int]) -> list[int]:
    """Drop import-time declaration lines, which no individual test can execute."""
    declared: set[int] = set()

    def visit(body: list[ast.stmt]) -> None:
        for node in body:
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                declared.update(range(node.lineno, (node.end_lineno or 0) + 1))
            elif isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                first = min([node.lineno, *(d.lineno for d in node.decorator_list)])
                declared.update(range(first, node.body[0].lineno))
                if isinstance(node, ast.ClassDef):
                    visit(node.body)

    try:
        visit(ast.parse(data).body)
    except (ValueError, SyntaxError, RecursionError):
        return lines
    return [line for line in lines if line not in declared]


def changed_lines(
    reader: ObjectReader, base: str, head: str, paths: list[str]
) -> dict[str, list[int]]:
    result = {}
    for path in paths:
        diff = reader.git(
            "diff",
            "--no-ext-diff",
            "--no-textconv",
            "--no-renames",
            "--no-color",
            "--unified=0",
            base,
            head,
            "--",
            path,
        )
        lines: list[int] = []
        for start, count in re.findall(
            rb"^@@ -[0-9]+(?:,[0-9]+)? \+([0-9]+)(?:,([0-9]+))? @@", diff, re.MULTILINE
        ):
            n = int(count or b"1")
            if n + len(lines) > 65536:
                raise InventoryError("diff exceeds coverage budget")
            lines.extend(range(int(start), int(start) + n))
        result[path] = lines
    return result


def _test_definitions(blob: Blob, path: str) -> dict[str, str]:
    if len(blob.data) > 65536:
        raise ValueError("test module exceeds analysis budget")
    tree = ast.parse(blob.data)
    definitions = {}
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            members = node.body
            prefix = f"{path}::{node.name}"
        else:
            members = [node]
            prefix = path
        for member in members:
            if isinstance(
                member, (ast.FunctionDef, ast.AsyncFunctionDef)
            ) and member.name.startswith("test"):
                definitions[f"{prefix}::{member.name}"] = ast.dump(
                    member, include_attributes=False
                )
    return definitions


def _plain_function(node: ast.stmt) -> bool:
    """Whether defining this function runs no contributor expression at import."""
    return (
        isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and not node.decorator_list
        and not node.args.defaults
        and not any(node.args.kw_defaults)
        and node.returns is None
        and all(
            arg.annotation is None
            for arg in ast.walk(node.args)
            if isinstance(arg, ast.arg)
        )
        and not getattr(node, "type_params", ())
    )


def _without_added_tests(tree: ast.Module, path: str, added: set[str]) -> ast.Module:
    def keep(body: list[ast.stmt], prefix: str) -> list[ast.stmt]:
        return [
            node
            for node in body
            if not (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and f"{prefix}::{node.name}" in added
                and _plain_function(node)
            )
        ]

    tree.body = keep(tree.body, path)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            node.body = keep(node.body, f"{path}::{node.name}")
    return tree


def plan(
    base: dict[str, Blob],
    head: dict[str, Blob],
    lines: dict[str, list[int]] | None = None,
    adapter: str = "pytest",
) -> tuple[dict[str, bytes], tuple[str, ...], tuple[str, ...]]:
    changed = {p for p in base.keys() | head.keys() if base.get(p) != head.get(p)}
    selectors = []
    flags = set()
    if adapter in {"jest", "jest-ts"} and any(
        not test_file(p, adapter)
        and ("__tests__" in p.split("/") or ".test." in p or ".spec." in p)
        for p in base.keys() | head.keys()
    ):
        flags.add("UNSUPPORTED_JEST_TEST_LAYOUT")
    if adapter == "go" and any(
        p.endswith("/go.mod") or p == "go.work" for p in base.keys() | head.keys()
    ):
        flags.add("UNSUPPORTED_GO_WORKSPACE")
    for path in changed:
        if path in head and test_file(path, adapter):
            if adapter in {"jest", "jest-ts"} and re.search(
                rb"\b(?:fit|fdescribe|xit|xtest|xdescribe)\s*[.(]"
                rb"|\b(?:it|test|describe)\s*\.\s*(?:concurrent\s*\.\s*)?(?:only|skip|todo|failing)\b",
                head[path].data,
            ):
                flags.add("JEST_TEST_SELECTION_CHANGED")
            if path not in base:
                selectors.append(path)
            elif adapter in {"jest", "jest-ts", "go"}:
                selectors.append(path)
                flags.add("EXISTING_TEST_EDITED")
            else:
                try:
                    before = _test_definitions(base[path], path)
                    after = _test_definitions(head[path], path)
                    # Remove only newly added plain test functions before comparing
                    # module structure. All other import-time changes need review.
                    original = ast.parse(base[path].data)
                    updated = _without_added_tests(
                        ast.parse(head[path].data), path, after.keys() - before.keys()
                    )
                    if ast.dump(original) != ast.dump(updated):
                        flags.add("EXISTING_TEST_EDITED")
                    selectors.extend(
                        t
                        for t, definition in after.items()
                        if before.get(t) != definition
                    )
                except (ValueError, SyntaxError, RecursionError):
                    flags.add("TEST_IDENTITY_UNRESOLVED")
        support = {"go": "testdata", "jest": "__mocks__", "jest-ts": "__mocks__"}
        if (
            (
                path.startswith(("tests/", "__tests__/"))
                or (adapter == "pytest" and in_test_directory(path))
            )
            and not test_file(path, adapter)
            or path.endswith("conftest.py")
            or support.get(adapter) in path.split("/")
        ):
            flags.add("TEST_DEPENDENCY_CHANGED")
        if test_file(path, adapter) and path in base:
            if path not in head:
                flags.add("TEST_FILE_REMOVED")
            else:
                # Replacing an existing assertion/helper needs review; additions are supported.
                remaining = iter(head[path].data.splitlines())
                if not all(old in remaining for old in base[path].data.splitlines()):
                    flags.add("EXISTING_TEST_EDITED")
    candidates = tuple(sorted(selectors))
    requests = {}
    for cell, src, tests in (
        ("BB", base, base),
        ("HH", head, head),
        ("BH", base, head),
        ("HB", head, base),
    ):
        files = {p: v for p, v in src.items() if not test_file(p, adapter)}
        files.update({p: v for p, v in tests.items() if test_file(p, adapter)})
        selected = list(candidates) if cell == "BH" else []
        requests[cell] = json.dumps(
            {
                "version": 1,
                "adapter": adapter,
                "files": [
                    [p, v.mode, base64.b64encode(v.data).decode("ascii")]
                    for p, v in sorted(files.items())
                ],
                "selected": selected,
                "candidate_only": cell == "BH",
                "coverage": lines if cell == "HH" and candidates else None,
                "candidates": candidates,
            },
            separators=(",", ":"),
        ).encode()
    return requests, candidates, tuple(sorted(flags))
