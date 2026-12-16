"""Controller-owned resource profile and raw, untrusted workload output."""

from dataclasses import dataclass
from typing import Annotated, Literal, Protocol

from pydantic import Field

from proofgate.models import Record


class WorkerProfile(Record):
    kernel_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    initramfs_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    cpu: Annotated[int, Field(ge=1, le=4)] = 2
    memory_mb: Annotated[int, Field(ge=128, le=4096)] = 1024
    pids: Annotated[int, Field(ge=8, le=256)] = 128
    workspace_mb: Annotated[int, Field(ge=8, le=512)] = 128
    timeout_seconds: Annotated[int, Field(ge=1, le=600)] = 120
    output_bytes: Annotated[int, Field(ge=1024, le=4 * 1024 * 1024)] = 1048576


@dataclass(frozen=True)
class RawRun:
    state: Literal["completed", "timeout", "output_limit", "infrastructure_failure"]
    reason: str
    job_id: str
    exit_code: int | None = None
    output: bytes = b""


class SandboxBackend(Protocol):
    def execute(self, payload: bytes) -> RawRun: ...
