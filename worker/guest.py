"""Trusted initramfs supervisor. Runs only inside the disposable guest."""

import base64
import ctypes
import json
import os
import stat
import subprocess
from pathlib import Path

WORK = Path("/work")
REQUEST = Path("/sys/firmware/qemu_fw_cfg/by_name/opt/proofgate/request/raw")
RUNNER_UID = 65532
MAX_RESULT_BYTES = 512 * 1024


def read_outcomes() -> bytes:
    fd = os.open(WORK / "outcomes.json", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        meta = os.fstat(fd)
        if (
            not stat.S_ISREG(meta.st_mode)
            or meta.st_nlink != 1
            or meta.st_uid != RUNNER_UID
            or meta.st_size > MAX_RESULT_BYTES
        ):
            raise ValueError("invalid result")
        result = stream.read(MAX_RESULT_BYTES + 1)
    if len(result) > MAX_RESULT_BYTES:
        raise ValueError("oversized result")
    return result


def drop_privileges() -> None:
    import resource

    max_processes = next(
        int(x.split("=")[1])
        for x in Path("/proc/cmdline").read_text().split()
        if x.startswith("proofgate.pids=")
    )
    os.setgroups([])
    os.setgid(65532)
    os.setuid(RUNNER_UID)
    resource.setrlimit(resource.RLIMIT_NPROC, (max_processes, max_processes))
    resource.setrlimit(resource.RLIMIT_NOFILE, (256, 256))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    if ctypes.CDLL(None).prctl(38, 1, 0, 0, 0) != 0:
        raise RuntimeError("unable to restrict child privileges")


def main() -> None:
    request = json.loads(REQUEST.read_bytes())
    if request["version"] != 1:
        raise ValueError("unknown request")
    if request.get("adapter") == "go":
        budget = next(
            int(x.split("=")[1])
            for x in Path("/proc/cmdline").read_text().split()
            if x.startswith("proofgate.workspace_mb=")
        )
        scratch = budget // 2
        subprocess.run(
            [
                "/bin/busybox",
                "mount",
                "-o",
                f"remount,size={budget - scratch}m,nosuid,nodev,noexec",
                "tmpfs",
                "/work",
            ],
            check=True,
        )
        (WORK / "go-tmp").mkdir()
        subprocess.run(
            [
                "/bin/busybox",
                "mount",
                "-t",
                "tmpfs",
                "-o",
                f"size={scratch}m,nosuid,nodev,mode=1777",
                "tmpfs",
                "/work/go-tmp",
            ],
            check=True,
        )
    root = WORK / "repo"
    root.mkdir()
    for name, mode, encoded in request["files"]:
        if any(part in {"", ".", "..", ".git"} for part in name.split("/")):
            raise ValueError("invalid path")
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as obj:
            obj.write(base64.b64decode(encoded, validate=True))
        path.chmod(0o755 if mode == "100755" else 0o644)
    # Test-owned files stay in the guest, under the bounded workspace.
    for path in [root, *root.rglob("*")]:
        os.chown(path, 65532, 65532)
    selected = request["selected"]
    (WORK / "coverage-plan.json").write_text(
        json.dumps([request["coverage"], request["candidates"]])
    )
    adapter = request.get("adapter", "pytest")
    if request["candidate_only"] and not selected:
        result = json.dumps({"adapter": adapter, "tests": []}).encode()
        code = 5
    else:
        runner = {
            "go": "go_runner.py",
            "pytest": "pytest_runner.py",
            "jest": "jest_runner.py",
            "jest-ts": "jest_runner.py",
        }[adapter]
        args = ["/usr/bin/python3", "-I", "/opt/proofgate/" + runner, *selected]
        code = subprocess.run(
            args,
            check=False,
            cwd=root,
            env={
                "PATH": "/bin:/usr/bin",
                "HOME": "/work",
                "TMPDIR": "/work",
                "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
                "PROOFGATE_ADAPTER": adapter,
                "PYTHONDONTWRITEBYTECODE": "1",
            },
            preexec_fn=drop_privileges,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        ).returncode
        result = read_outcomes()
    print("PROOFGATE/1", code, base64.b64encode(result).decode("ascii"), flush=True)


if __name__ == "__main__":
    main()
