"""Read immutable objects from an operator-owned local Git clone."""

import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from threading import Thread
from time import monotonic

from proofgate.models import Record, Revisions

OID = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
MAX_OUTPUT = 4 * 1024 * 1024
REGULAR_MODES = frozenset({"100644", "100755"})
SPECIAL_MODES = frozenset({"120000", "160000"})


class InventoryError(ValueError):
    """The requested comparison could not be established safely."""


class FileChange(Record):
    status: str
    old_path: str | None
    new_path: str | None
    old_mode: str
    new_mode: str
    old_oid: str
    new_oid: str


def safe_path(raw: bytes, *, metadata_only: bool = False) -> str:
    try:
        path = raw.decode("utf-8" if metadata_only else "ascii")
    except UnicodeDecodeError:
        raise InventoryError("unsupported path encoding requires review") from None
    if len(path) > 1024:
        raise InventoryError("path exceeds limit")
    if metadata_only:
        # These names are only reported, never opened or passed to Git.
        if not path.isprintable() or any(
            part.lower() in {"", ".", "..", ".git"} for part in path.split("/")
        ):
            raise InventoryError("unsupported or unsafe repository path")
        return path
    for part in path.split("/"):
        if (
            not re.fullmatch(r"[a-zA-Z0-9_.][a-zA-Z0-9_. -]{0,254}", part)
            or part.endswith((" ", "."))
            or part.lower() == ".git"
            or re.fullmatch(
                r"(?i:con|aux|nul|prn|com[0-9]|lpt[0-9])", part.split(".")[0]
            )
        ):
            raise InventoryError("unsupported or unsafe repository path")
    return path


class ObjectReader:
    def __init__(self, cwd: Path, env: dict[str, str], executable: str) -> None:
        self.cwd = cwd
        self.env = env
        self.executable = executable
        self.deadline = monotonic() + 45
        self.ambiguous_base = False

    def git(
        self, *args: str, limit: int = MAX_OUTPUT, stdin: int | None = None
    ) -> bytes:
        remaining = self.deadline - monotonic()
        if remaining <= 0:
            raise InventoryError("Git comparison timed out")
        with subprocess.Popen(
            [self.executable, "--no-replace-objects", *args],
            cwd=self.cwd,
            env=self.env,
            stdin=stdin if stdin is not None else subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as process:
            assert process.stdout is not None
            stream = process.stdout
            data = bytearray()

            def drain() -> None:
                data.extend(stream.read(limit + 1))
                if len(data) > limit:
                    process.kill()

            reader = Thread(target=drain)
            reader.start()
            try:
                rc = process.wait(timeout=min(remaining, 15))
            except subprocess.TimeoutExpired:
                process.kill()
                raise InventoryError("Git read timed out") from None
            finally:
                reader.join()
            if rc or len(data) > limit:
                raise InventoryError("Git object unavailable or read limit exceeded")
            return bytes(data)

    def inventory(
        self, target: str, head: str, *, check_tree: bool = True
    ) -> tuple[Revisions, list[FileChange]]:
        for sha in (target, head):
            if not OID.fullmatch(sha) or self.git("cat-file", "-t", sha) != b"commit\n":
                raise InventoryError("expected a full commit object ID")
        base = self.git("merge-base", "--all", target, head).decode("ascii").strip()
        if not check_tree and "\n" in base:
            # Criss-cross history: report against Git's first choice, never replay it.
            self.ambiguous_base = True
            base = base.splitlines()[0]
        if not OID.fullmatch(base):
            raise InventoryError("comparison needs a unique merge base")
        for revision in (base, head) if check_tree else ():
            paths = self.git("ls-tree", "-r", "-t", "--name-only", "-z", revision)
            seen: set[str] = set()
            for raw_path in paths.split(b"\0")[:-1]:
                portable = safe_path(raw_path).lower()
                if portable in seen:
                    raise InventoryError("case collision in revision tree")
                seen.add(portable)
        raw = self.git(
            "diff-tree",
            "--no-commit-id",
            "--raw",
            "--no-abbrev",
            "-r",
            "-z",
            "--no-ext-diff",
            "--no-textconv",
            "-M",
            "-l256",
            base,
            head,
        )
        fields = iter(raw.split(b"\0")[:-1])
        changes = []
        names: dict[str, str] = {}
        for header in fields:
            old_mode, new_mode, old_oid, new_oid, status = (
                header[1:].decode("ascii").split()
            )
            # Symlinks, submodules and type changes can be reported but not replayed.
            if status[0] not in ("ADMR" if check_tree else "ADMRT") or {
                old_mode,
                new_mode,
            } - (REGULAR_MODES | {"000000"} | (set() if check_tree else SPECIAL_MODES)):
                raise InventoryError("unsupported change or file mode")
            first = safe_path(next(fields, b""), metadata_only=not check_tree)
            second = (
                safe_path(next(fields, b""), metadata_only=not check_tree)
                if status.startswith("R")
                else first
            )
            for path in (first, second) if check_tree else ():
                if names.setdefault(path.lower(), path) != path:
                    raise InventoryError("case collision in changed paths")
            changes.append(
                FileChange(
                    status=status[0],
                    old_path=None if status == "A" else first,
                    new_path=None if status == "D" else second,
                    old_oid=old_oid,
                    new_oid=new_oid,
                    old_mode=old_mode,
                    new_mode=new_mode,
                )
            )
        return Revisions(target_sha=target, merge_base_sha=base, head_sha=head), changes


@contextmanager
def open_objects(repo: Path, sha: str) -> Iterator[ObjectReader]:
    if not OID.fullmatch(sha):
        raise InventoryError("expected a full commit object ID")
    objects = (repo / ".git" / "objects").resolve(strict=True)
    if not objects.is_dir() or (objects / "info" / "alternates").exists():
        raise InventoryError("expected a standalone local clone")
    executable = shutil.which("git")
    if executable is None:
        raise InventoryError("Git executable unavailable")
    env = {
        key: os.environ[key] for key in ("SystemRoot", "WINDIR") if key in os.environ
    }
    env.update(
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_ALLOW_PROTOCOL="",
        GIT_TERMINAL_PROMPT="0",
        LC_ALL="C",
    )
    with tempfile.TemporaryDirectory() as tmp:
        reader = ObjectReader(Path(tmp), env, executable)
        fmt = "sha256" if len(sha) == 64 else "sha1"
        reader.git("init", "--bare", "--template=", f"--object-format={fmt}", ".")
        env["GIT_OBJECT_DIRECTORY"] = str(objects)
        yield reader
