"""Run a trusted emulator with bounded output and a wall deadline."""

import os
import subprocess
from pathlib import Path
from threading import Lock, Thread


class OutputLimit(Exception):
    """The aggregate output budget was exhausted."""


def run_emulator(
    args: list[str], cwd: Path, timeout: int, limit: int
) -> tuple[int, bytes]:
    with subprocess.Popen(
        args,
        cwd=cwd,
        env={"HOME": str(cwd), "LC_ALL": "C", "PATH": "/usr/bin:/bin"},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    ) as proc:
        assert proc.stdout is not None and proc.stderr is not None
        data = bytearray()
        errors: list[OSError] = []
        total = 0
        lock = Lock()

        def read_output(fd: int, keep: bool) -> None:
            nonlocal total
            try:
                while chunk := os.read(fd, min(65536, limit + 1)):
                    with lock:
                        total += len(chunk)
                        if total > limit:
                            proc.kill()
                            return
                        if keep:
                            data.extend(chunk)
            except OSError as exc:
                errors.append(exc)

        readers = [
            Thread(target=read_output, args=(proc.stdout.fileno(), True)),
            Thread(target=read_output, args=(proc.stderr.fileno(), False)),
        ]
        for reader in readers:
            reader.start()
        try:
            code = proc.wait(timeout=timeout)
        finally:
            if proc.poll() is None:
                proc.kill()
            for reader in readers:
                reader.join()
        if errors:
            raise OSError("output pipe failure")
        if total > limit:
            raise OutputLimit
        return code, bytes(data)
