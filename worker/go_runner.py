"""Offline, single-module Go test execution inside the guest."""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

GO = "/usr/local/go/bin/go"


def normalize(events, index, module, code):
    outcomes = {}
    failed_packages = set()
    failures = set()
    completed_packages = set()
    started = set()
    for line in events:
        event = json.loads(line)
        action = event["Action"]
        if action == "build-fail":
            raise ValueError("package build failed")
        package = event.get("Package")
        if not package:
            continue
        if not (package == module or package.startswith(module + "/")):
            raise ValueError("unexpected module")
        test = event.get("Test")
        if not test:
            if action == "start":
                started.add(package)
            elif action in {"pass", "fail", "skip"}:
                completed_packages.add(package)
                if action == "fail":
                    failed_packages.add(package)
            continue
        if action not in {"pass", "fail", "skip"}:
            continue
        directory = package[len(module) :].lstrip("/") or "."
        file = index[directory][test.partition("/")[0]]
        identity = file + "::" + test
        if identity in outcomes:
            raise ValueError("duplicate test identity")
        outcomes[identity] = {"pass": "PASS", "fail": "RUNTIME_ERROR", "skip": "SKIP"}[
            action
        ]
        if action == "fail":
            failures.add(package)
    if (
        not completed_packages
        or started - completed_packages
        or failures != failed_packages
        or code != int(bool(failures))
    ):
        raise ValueError("incomplete Go results")
    return outcomes


def main():
    os.environ.update(
        GOPROXY="off",
        GOSUMDB="off",
        GOTOOLCHAIN="local",
        CGO_ENABLED="0",
        GOENV="off",
        GOWORK="off",
        GOCACHE="/work/go-tmp/cache",
        GOTMPDIR="/work/go-tmp",
        GOFLAGS="-mod=readonly",
        GOPATH="/work/go-path",
        GOMODCACHE="/opt/proofgate/go-mod",
    )
    module = subprocess.check_output([GO, "list", "-m"]).decode().strip()
    index = json.loads(
        subprocess.check_output([GO, "run", "/opt/proofgate/index_tests.go"])
    )
    selected = set(sys.argv[1:])
    commands = []
    if selected:
        for directory, tests in sorted(index.items()):
            names = [name for name, file in tests.items() if file in selected]
            if names:
                commands.append(
                    [
                        "-run",
                        "^(" + "|".join(map(re.escape, names)) + ")$",
                        "./" + directory,
                    ]
                )
    else:
        commands.append(["./..."])
    outcomes = {}
    for args in commands:
        with Path("/work/go-events.jsonl").open("w+b") as stream:
            proc = subprocess.run(
                [GO, "test", "-json", "-count=1", "-p=1", *args],
                stdout=stream,
                check=False,
            )
            if stream.tell() > 8 << 20:
                raise ValueError("oversized event stream")
            stream.seek(0)
            outcomes.update(normalize(stream, index, module, proc.returncode))
    Path("/work/outcomes.json").write_text(
        json.dumps(
            {
                "adapter": "go",
                "tests": [
                    {"test_id": t, "status": s} for t, s in sorted(outcomes.items())
                ],
            }
        )
    )
    return 5 if not outcomes else int("RUNTIME_ERROR" in outcomes.values())


if __name__ == "__main__":
    raise SystemExit(main())
