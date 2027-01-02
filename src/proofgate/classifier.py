"""Conservative classification of an immutable diff inventory."""

import re
from fnmatch import fnmatchcase
from pathlib import PurePosixPath

from proofgate.config import Profile
from proofgate.git import REGULAR_MODES, FileChange, InventoryError, ObjectReader
from proofgate.models import Record
from proofgate.replay import SOURCE_SUFFIXES, test_file

LANGUAGES = {
    suffix: language
    for language, suffixes in {
        "Python": (".py", ".pyi"),
        "TypeScript": (".ts", ".tsx", ".mts", ".cts"),
        "JavaScript": (".js", ".jsx", ".cjs", ".mjs"),
        "Go": (".go",),
        "Java": (".java",),
        "Kotlin": (".kt", ".kts"),
        "C": (".c",),
        "C/C++": (".h",),
        "C++": (".cpp", ".cc", ".cxx", ".hpp"),
        "C#": (".cs",),
        "Rust": (".rs",),
        "Swift": (".swift",),
        "Ruby": (".rb",),
        "PHP": (".php",),
        "Dart": (".dart",),
        "Scala": (".scala",),
        "Shell": (".sh", ".bash"),
        "SQL": (".sql",),
    }.items()
    for suffix in suffixes
}

# Includes variants such as requirements-dev.txt, which pip reads like the original.
DEPENDENCY_FILE = re.compile(
    r"pyproject\.toml|setup\.(?:py|cfg)|(?:uv|poetry)\.lock|Pipfile(?:\.lock)?"
    r"|(?:.*[-_.])?(?:requirements|constraints)(?:[-_.].*)?\.(?:txt|in)",
    re.IGNORECASE,
)


def dependency_file(path: PurePosixPath) -> bool:
    return bool(DEPENDENCY_FILE.fullmatch(path.name)) or (
        path.parent.name.lower() in {"requirements", "constraints"}
        and path.suffix.lower() in {".txt", ".in"}
    )


class Classification(Record):
    kind: str
    reasons: tuple[str, ...]
    protected_paths: tuple[str, ...]
    manual_review: bool
    conflict: bool


def protected_match(path: str, pattern: str) -> bool:
    parts = path.split("/")
    positions = {0}
    for segment in pattern.split("/"):
        if not positions:
            return False
        if segment == "**":
            positions = set(range(min(positions), len(parts) + 1))
        else:
            positions = {
                i + 1
                for i in positions
                if i < len(parts) and fnmatchcase(parts[i], segment)
            }
    return len(parts) in positions


def classify(
    reader: ObjectReader, changes: list[FileChange], title: str, profile: Profile
) -> Classification:
    groups: set[str] = set()
    protected: set[str] = set()
    languages: set[str] = set()
    for change in changes:
        for path, mode, oid in (
            (change.old_path, change.old_mode, change.old_oid),
            (change.new_path, change.new_mode, change.new_oid),
        ):
            if path is None:
                continue
            name = PurePosixPath(path).name
            language = LANGUAGES.get(PurePosixPath(name).suffix.lower())
            if language:
                languages.add(language)
            if (
                name in {"conftest.py", ".proofgate.yml"}
                or dependency_file(PurePosixPath(path))
                or path.startswith(".github/")
                or any(protected_match(path, glob) for glob in profile.protected_paths)
            ):
                protected.add(path)
            if mode not in REGULAR_MODES:
                groups.add("unknown")
                continue
            if profile.adapter in {"jest", "jest-ts"} and (
                name.startswith(("jest.config.", "tsconfig."))
                or name
                in {"package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml"}
            ):
                protected.add(path)
            if profile.adapter == "go" and name in {
                "go.mod",
                "go.sum",
                "go.work",
                "go.work.sum",
            }:
                protected.add(path)
                groups.add("dependency")
                continue
            if dependency_file(PurePosixPath(path)) or (
                profile.adapter in {"jest", "jest-ts"}
                and name
                in {"package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml"}
            ):
                groups.add("dependency")
            elif (
                mode == "100644"
                and (
                    path.startswith("docs/")
                    or path
                    in {"README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md"}
                )
                and path.endswith((".md", ".txt"))
            ):
                try:
                    body = reader.git("cat-file", "blob", oid, limit=65536).decode(
                        "utf-8"
                    )
                except (InventoryError, UnicodeDecodeError):
                    groups.add("unknown")
                    continue
                # Limit automatic exemptions to simple prose without directive, markup or code syntax.
                plain = all(
                    re.fullmatch(r"[\w #.,?'!:|*/()\[\]\x60-]*", line)
                    and "\x60\x60\x60" not in line
                    and not line.lstrip().startswith(("..", "::", "---", "![", "#!"))
                    and not line.startswith("    ")
                    for line in body.replace("\r\n", "\n").split("\n")
                )
                groups.add("docs" if plain else "unknown")
            elif test_file(path, profile.adapter):
                groups.add("tests")
            elif (
                path.endswith(SOURCE_SUFFIXES[profile.adapter])
                and path not in protected
            ):
                groups.add("source")
            else:
                groups.add("unknown")
    kind = "UNKNOWN"
    if groups == {"dependency"}:
        kind = "DEPENDENCY"
    elif groups == {"docs"} and not protected:
        kind = "DOCS"
    elif groups == {"tests"} and not protected:
        kind = "TEST_ONLY"
    elif "source" in groups and groups <= {"source", "tests", "docs"} and not protected:
        # Conventional type with an optional scope; breaking-change "!" stays manual.
        prefix = re.match(
            r"(?i)(feat|fix|refactor)(?:\([A-Za-z0-9_./-]{1,64}\))?:", title
        )
        if prefix:
            kind = {"feat": "FEATURE", "fix": "BUGFIX", "refactor": "REFACTOR"}[
                prefix.group(1).lower()
            ]
    elif len(groups) > 1:
        kind = "MIXED"
    reasons = tuple(sorted(groups)) or ("empty_diff",)
    reasons += tuple(f"language:{language}" for language in sorted(languages))
    if kind in {"BUGFIX", "FEATURE", "REFACTOR"}:
        reasons += ("conventional_title_prefix",)
    return Classification(
        kind=kind,
        reasons=reasons,
        protected_paths=tuple(sorted(protected)),
        manual_review=kind in {"UNKNOWN", "MIXED"} or bool(protected),
        conflict=kind == "MIXED",
    )
