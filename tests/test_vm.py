import hashlib
import subprocess
import sys
from pathlib import Path

import pytest

from proofgate.sandbox import qemu
from proofgate.sandbox.base import WorkerProfile
from proofgate.sandbox.process import OutputLimit, run_emulator


@pytest.mark.parametrize(
    "mode", ["success", "timeout", "oversize", "bad_digest", "bad_frame", "missing"]
)
def test_vm_controller(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    for name in ("kernel", "initramfs"):
        (tmp_path / name).write_bytes(name.encode())
    profile = WorkerProfile(
        kernel_sha256=hashlib.sha256(b"kernel").hexdigest(),
        initramfs_sha256=hashlib.sha256(b"initramfs").hexdigest(),
    )
    if mode == "bad_digest":
        (tmp_path / "kernel").write_bytes(b"altered")
    monkeypatch.setattr(qemu, "local_prerequisites", lambda: {"vm": mode != "missing"})
    called = []

    def fake(args: list[str], cwd: Path, timeout: int, limit: int) -> tuple[int, bytes]:
        called.append(cwd)
        assert (cwd / "request").read_bytes() == b"fixture"
        assert args[args.index("-nic") + 1] == "none" and "-drive" not in args
        if mode == "oversize":
            raise OutputLimit
        if mode == "timeout":
            raise subprocess.TimeoutExpired("emulator", timeout)
        return 0, b"boot only" if mode == "bad_frame" else b"PROOFGATE/1 0 b2s=\r\n"

    monkeypatch.setattr(qemu, "run_emulator", fake)
    result = qemu.QemuBackend(tmp_path, profile).execute(b"fixture")
    assert result.state == {
        "success": "completed",
        "timeout": "timeout",
        "oversize": "output_limit",
    }.get(mode, "infrastructure_failure")
    assert bool(called) == (mode not in {"missing", "bad_digest"})
    assert all(not p.exists() for p in called)


def test_output_budget(tmp_path: Path) -> None:
    args = [
        sys.executable,
        "-I",
        "-c",
        "import os; os.write(1,b'a'*512);os.write(2,b'b'*512)",
    ]
    assert run_emulator(args, tmp_path, 10, 1024) == (0, b"a" * 512)
    with pytest.raises(OutputLimit):
        run_emulator(args, tmp_path, 10, 1023)
