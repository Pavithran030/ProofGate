"""Disposable diskless guests on a trusted, unprivileged Linux/KVM worker."""

import base64
import hashlib
import os
import stat
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from proofgate.models import checked_json
from proofgate.sandbox.base import RawRun, WorkerProfile
from proofgate.sandbox.process import OutputLimit, run_emulator

EMULATOR = Path("/usr/bin/qemu-system-x86_64")
MAX_INPUT = 32 * 1024 * 1024


def local_prerequisites() -> dict[str, bool]:
    return {
        "linux": sys.platform == "linux",
        "unprivileged_user": hasattr(os, "geteuid") and os.geteuid() != 0,
        "qemu_x86_64": EMULATOR.is_file() and os.access(EMULATOR, os.X_OK),
        "kvm": Path("/dev/kvm").is_char_device()
        and os.access("/dev/kvm", os.R_OK | os.W_OK),
    }


def _stage(source: Path, dest: Path, expected: str, limit: int) -> None:
    digest = hashlib.sha256()
    size = 0
    with source.open("rb") as stream, dest.open("xb") as output:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("invalid worker artifact")
        while chunk := stream.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                raise ValueError("oversized worker artifact")
            digest.update(chunk)
            output.write(chunk)
    if digest.hexdigest() != expected:
        raise ValueError("worker artifact digest mismatch")


def _result(job: str, output: bytes) -> RawRun:
    # Firmware/boot chatter is allowed; exactly one framed guest result is required.
    frames = [line for line in output.splitlines() if line.startswith(b"PROOFGATE/1 ")]
    if len(frames) != 1:
        raise ValueError("missing or ambiguous guest result")
    _, code, data = frames[0].split(b" ", 2)
    if not code.isdigit() or len(code) > 3 or int(code) > 255:
        raise ValueError("invalid guest exit code")
    return RawRun(
        "completed",
        "guest_result",
        job,
        int(code),
        base64.b64decode(data, validate=True),
    )


class QemuBackend:
    def __init__(self, bundle: Path, profile: WorkerProfile) -> None:
        self.bundle = bundle
        self.profile = profile

    @classmethod
    def load(cls, bundle: Path) -> "QemuBackend":
        with (bundle / "worker.json").open("rb") as stream:
            raw = stream.read(4097)
        if len(raw) > 4096:
            raise ValueError("worker profile exceeds limit")
        return cls(bundle, WorkerProfile.model_validate_json(checked_json(raw)))

    def _args(self) -> list[str]:
        p = self.profile
        return [
            str(EMULATOR),
            "-no-user-config",
            "-nodefaults",
            "-machine",
            "q35,accel=kvm",
            "-cpu",
            "host",
            "-smp",
            str(p.cpu),
            "-m",
            str(p.memory_mb),
            "-nic",
            "none",
            "-display",
            "none",
            "-monitor",
            "none",
            "-serial",
            "stdio",
            "-no-reboot",
            "-run-with",
            "exit-with-parent=on",
            "-sandbox",
            "on,obsolete=deny,elevateprivileges=deny,spawn=deny,resourcecontrol=deny",
            "-kernel",
            "kernel",
            "-initrd",
            "initramfs",
            "-append",
            f"console=ttyS0 quiet loglevel=0 panic=-1 rdinit=/init proofgate.pids={p.pids} proofgate.workspace_mb={p.workspace_mb}",
            "-fw_cfg",
            "name=opt/proofgate/request,file=request",
        ]

    def execute(self, payload: bytes) -> RawRun:
        job = uuid4().hex
        if len(payload) > MAX_INPUT:
            return RawRun("infrastructure_failure", "input_limit", job)
        if not all(local_prerequisites().values()):
            return RawRun("infrastructure_failure", "worker_unavailable", job)
        try:
            with TemporaryDirectory() as tmp:
                cwd = Path(tmp)
                _stage(
                    self.bundle / "kernel",
                    cwd / "kernel",
                    self.profile.kernel_sha256,
                    64 << 20,
                )
                _stage(
                    self.bundle / "initramfs",
                    cwd / "initramfs",
                    self.profile.initramfs_sha256,
                    512 << 20,
                )
                (cwd / "request").write_bytes(payload)
                code, output = run_emulator(
                    self._args(),
                    cwd,
                    self.profile.timeout_seconds,
                    self.profile.output_bytes,
                )
                if code:
                    return RawRun("infrastructure_failure", "emulator_failed", job)
                return _result(job, output)
        except subprocess.TimeoutExpired:
            return RawRun("timeout", "execution_deadline", job)
        except OutputLimit:
            return RawRun("output_limit", "output_budget", job)
        except (ValueError, OSError):
            return RawRun("infrastructure_failure", "invalid_artifact_or_result", job)
