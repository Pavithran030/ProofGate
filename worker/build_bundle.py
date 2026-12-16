"""Assemble an offline QEMU bundle from reviewed boot artifacts."""

import argparse
import hashlib
import json
import shutil
from pathlib import Path


def entry(name: str, data: bytes, mode: int, inode: int) -> bytes:
    encoded = name.encode() + b"\0"
    fields = (inode, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(encoded), 0)
    header = b"070701" + b"".join(f"{n:08x}".encode() for n in fields) + encoded
    return header + b"\0" * (-len(header) % 4) + data + b"\0" * (-len(data) % 4)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kernel", required=True, type=Path)
    parser.add_argument("--base-initramfs", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    kernel = args.out / "kernel"
    initrd = args.out / "initramfs"
    shutil.copyfile(args.kernel, kernel)
    scripts = Path(__file__).resolve().parent
    with initrd.open("xb") as f, args.base_initramfs.open("rb") as source:
        shutil.copyfileobj(source, f)
        f.write(b"\0" * (-f.tell() % 4))
        for i, name in enumerate(
            ("proc", "sys", "dev", "work", "opt", "opt/proofgate")
        ):
            f.write(entry(name, b"", 0o40755, i + 1))
        for i, (name, script) in enumerate(
            (
                ("init", "init"),
                ("opt/proofgate/guest.py", "guest.py"),
                ("opt/proofgate/pytest_runner.py", "pytest_runner.py"),
                ("opt/proofgate/jest_runner.py", "jest_runner.py"),
                ("opt/proofgate/go_runner.py", "go_runner.py"),
                ("opt/proofgate/index_tests.go", "index_tests.go"),
                ("opt/proofgate/jest_coverage.cjs", "jest_coverage.cjs"),
            )
        ):
            f.write(
                entry(
                    name,
                    (scripts / script).read_bytes().replace(b"\r\n", b"\n"),
                    0o100755,
                    10 + i,
                )
            )
        f.write(entry("TRAILER!!!", b"", 0, 0))
    profile = {}
    for key, path in (("kernel_sha256", kernel), ("initramfs_sha256", initrd)):
        with path.open("rb") as f:
            profile[key] = hashlib.file_digest(f, "sha256").hexdigest()
    (args.out / "worker.json").write_text(
        json.dumps(profile, indent=2) + "\n", encoding="utf8"
    )


if __name__ == "__main__":
    main()
