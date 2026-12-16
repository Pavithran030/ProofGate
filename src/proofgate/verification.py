"""Collect and record report-only verification evidence."""

import hashlib
import os
import tempfile
from pathlib import Path
from time import monotonic
from typing import Annotated, Literal

from pydantic import Field, ValidationError

from proofgate.classifier import Classification, classify
from proofgate.config import load_profile, parse_profile
from proofgate.git import InventoryError, open_objects
from proofgate.models import Digest, Observation, Outcome, Record, Revisions
from proofgate.policy import Decision, evaluate
from proofgate.replay import changed_lines, plan, snapshot, test_file
from proofgate.sandbox.base import RawRun
from proofgate.sandbox.qemu import QemuBackend


class Results(Record):
    adapter: Literal["pytest", "jest", "go"] = "pytest"
    tests: Annotated[tuple[Outcome, ...], Field(max_length=10000)]
    coverage: dict[str, tuple[tuple[int, ...], tuple[int, ...]]] | None = None


class Report(Record):
    adapter: Literal["pytest", "jest", "go"] = "pytest"
    schema_version: Literal[1] = 1
    tool_version: Literal["0.1.0.dev0"] = "0.1.0.dev0"
    trust_level: Literal["untrusted"] = "untrusted"
    revisions: Revisions
    config_digest: Digest
    worker_digest: Digest | None
    classification: Classification
    candidates: tuple[str, ...]
    integrity_flags: tuple[str, ...]
    required_repeats: int
    operational_error: bool
    runs: tuple[Observation, ...]
    class_aware: Decision
    strict: Decision


def atomic_write(path: Path, data: bytes, *, replace: bool = True) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_bytes(data)
        if replace:
            os.replace(tmp, path)
        else:
            os.link(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def observe(
    raw: RawRun,
    cell: Literal["BB", "HH", "HB", "BH"],
    index: int,
    revisions: Revisions,
    profile: str,
    worker: str,
    wall_ms: int | None = None,
    adapter: str = "pytest",
) -> Observation:
    params = Observation(
        schema_version="1",
        revisions=revisions,
        cell=cell,
        repeat_index=index,
        image_digest=worker,
        config_digest=profile,
        adapter_version=f"{adapter}-v1",
        trust_level="untrusted",
        state="timeout" if raw.state == "timeout" else "infrastructure_failure",
        tests=(),
        wall_ms=wall_ms,
        exit_code=raw.exit_code,
        output_digest="sha256:" + hashlib.sha256(raw.output).hexdigest()
        if raw.state == "completed"
        else None,
    )
    if raw.state != "completed" or raw.exit_code not in (0, 1, 5):
        return params
    try:
        parsed = Results.model_validate_json(raw.output)
        if parsed.adapter != adapter:
            return params
        tests = parsed.tests
        failure = any(
            t.status
            in {
                "ASSERTION_FAIL",
                "RUNTIME_ERROR",
                "IMPORT_ERROR",
                "COLLECTION_ERROR",
                "BUILD_ERROR",
            }
            for t in tests
        )
        if (raw.exit_code == 5) != (not tests) or (raw.exit_code == 1) != failure:
            return params
        return Observation.model_validate(
            {
                **params.model_dump(),
                "state": "completed",
                "tests": tests,
                "coverage": parsed.coverage,
            }
        )
    except ValidationError:
        return params


def verify(
    repo: Path,
    target: str,
    head: str,
    title: str,
    bundle: Path | None,
    *,
    config: Path | None = None,
) -> Report:
    with open_objects(repo, target) as reader:
        revisions, changes = reader.inventory(target, head)
        if config is None:
            profile, digest = load_profile(reader, target)
        else:
            with config.open("rb") as stream:
                trusted = stream.read(65537)
            profile = parse_profile(trusted)
            digest = "sha256:" + hashlib.sha256(trusted).hexdigest()
        classification = classify(reader, changes, title, profile)
        requests: dict[str, bytes] = {}
        candidates: tuple[str, ...] = ()
        flags: tuple[str, ...] = (
            ("PROTECTED_PATH",) if classification.protected_paths else ()
        )
        operational = False
        if classification.kind not in {"DOCS", "UNKNOWN", "MIXED"}:
            try:
                cache: dict[str, bytes] = {}
                base = snapshot(reader, revisions.merge_base_sha, cache)
                proposed = snapshot(reader, head, cache)
                paths = [
                    p
                    for p in proposed
                    if p.endswith(
                        {"pytest": ".py", "jest": ".js", "go": ".go"}[profile.adapter]
                    )
                    and not test_file(p, profile.adapter)
                    and not p.startswith("tests/")
                    and proposed[p] != base.get(p)
                ]
                lines = (
                    changed_lines(reader, revisions.merge_base_sha, head, paths)
                    if classification.kind == "FEATURE"
                    else None
                )
                requests, candidates, integrity = plan(
                    base, proposed, lines, profile.adapter
                )
                flags += integrity
            except InventoryError:
                flags += ("SNAPSHOT_UNAVAILABLE",)
                operational = True
    backend: QemuBackend | None = None
    worker = None
    if requests and bundle:
        backend = QemuBackend.load(bundle)
        worker = (
            "sha256:"
            + hashlib.sha256(backend.profile.model_dump_json().encode()).hexdigest()
        )
    observations = []
    cells: tuple[Literal["BB", "HH", "HB", "BH"], ...] = ("BB", "HH", "HB", "BH")
    deadline = monotonic() + 1800
    if requests and backend is None:
        operational = True
        flags += ("WORKER_UNAVAILABLE",)
    if backend is not None and worker is not None:
        for repeat in range(3):
            for cell in cells if repeat % 2 == 0 else cells[::-1]:
                if cell == "BH" and not candidates:
                    continue
                if monotonic() + backend.profile.timeout_seconds > deadline:
                    flags += ("BUDGET_EXHAUSTED",)
                    operational = True
                    break
                started = monotonic()
                attempt = backend.execute(requests[cell])
                obs = observe(
                    attempt,
                    cell,
                    repeat,
                    revisions,
                    digest,
                    worker,
                    round((monotonic() - started) * 1000),
                    profile.adapter,
                )
                observations.append(obs)
                if obs.state != "completed":
                    flags += (
                        attempt.reason
                        if attempt.state != "completed"
                        else "INVALID_TEST_RESULTS",
                    )
                    operational = True
                    break
            if operational:
                break
    runs = tuple(observations)
    args = (classification.kind, candidates, flags, runs, 3)
    return Report(
        adapter=profile.adapter,
        revisions=revisions,
        config_digest=digest,
        worker_digest=worker,
        classification=classification,
        candidates=candidates,
        integrity_flags=flags,
        required_repeats=3,
        operational_error=operational,
        runs=runs,
        class_aware=evaluate(*args),
        strict=evaluate(*args, strict=True),
    )


def markdown(report: Report) -> str:
    import html
    import re

    def escape(text: str) -> str:
        return re.sub(
            r"([^a-zA-Z0-9 .,])", lambda m: f"&#{ord(m[1])};", html.escape(text)
        )

    rows = [
        "# ProofGate verification",
        "",
        "Report-only Â· untrusted execution evidence",
        "",
        f"Head commit \u0060{report.revisions.head_sha}\u0060",
        "",
        "| Policy | Verdict | Reason |",
        "| --- | --- | --- |",
    ]
    for policy, decision in (
        ("Class-aware", report.class_aware),
        ("Strict", report.strict),
    ):
        rows.append(f"| {policy} | {decision.verdict} | {escape(decision.reason)} |")
    rows += [
        "",
        escape(report.class_aware.remediation),
        "",
        f"Recorded {len(report.runs)} run observations.",
        "",
    ]
    return "\n".join(rows)
