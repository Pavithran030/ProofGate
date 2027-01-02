"""Inspect the versioned run contract without executing a repository."""

import argparse
import io
import json
import sqlite3
import sys
from collections.abc import Sequence
from pathlib import Path

from proofgate import bench
from proofgate.classifier import classify
from proofgate.config import load_profile
from proofgate.git import InventoryError, open_objects
from proofgate.models import Observation, unique_fields
from proofgate.sandbox.qemu import local_prerequisites
from proofgate.verification import (
    Report,
    ReviewContext,
    atomic_write,
    markdown,
    prepare,
    verify,
)

MAX_BYTES = 1_048_576


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="proofgate", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    bench.add_commands(
        commands.add_parser(
            "bench", help="sample, replay and analyze historical changes"
        )
    )
    commands.add_parser("schema", help="print the observation JSON Schema")
    commands.add_parser(
        "doctor", help="check local disposable QEMU worker prerequisites"
    )
    validate = commands.add_parser("validate", help="check one observation JSON file")
    validate.add_argument("file", type=Path)
    classify_cmd = commands.add_parser(
        "classify", help="classify a local immutable Git comparison"
    )
    classify_cmd.add_argument("--repo", required=True, type=Path)
    classify_cmd.add_argument(
        "--base", required=True, help="target commit at event time"
    )
    classify_cmd.add_argument("--head", required=True)
    classify_cmd.add_argument("--title", default="", help="optional PR title hint")
    verify_cmd = commands.add_parser(
        "verify", help="write a report-only evidence assessment"
    )
    verify_cmd.add_argument("--repo", required=True, type=Path)
    verify_cmd.add_argument("--base", required=True)
    verify_cmd.add_argument("--head", required=True)
    verify_cmd.add_argument("--title", default="")
    verify_cmd.add_argument(
        "--repository", help="GitHub repository identity OWNER/REPO"
    )
    verify_cmd.add_argument("--pr-number", type=int, help="GitHub pull request number")
    verify_cmd.add_argument(
        "--worker", type=Path, help="operator-owned QEMU bundle directory"
    )
    verify_cmd.add_argument("--output", type=Path)
    verify_cmd.add_argument(
        "--dry-run",
        action="store_true",
        help="print the replay plan without starting a worker",
    )
    verify_cmd.add_argument(
        "--config", type=Path, help="explicitly trusted external profile"
    )
    report_cmd = commands.add_parser(
        "report", help="render a versioned JSON verification report"
    )
    report_cmd.add_argument("file", type=Path)
    report_cmd.add_argument(
        "--format", choices=["markdown", "json"], default="markdown"
    )
    args = parser.parse_args(argv)
    # Redirected Windows output otherwise uses a legacy code page and fails on
    # Unicode titles and paths.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    if args.command in {"report", "validate"} and not args.file.is_file():
        print("Expected a regular input file.")
        return 2
    if args.command == "bench":
        try:
            return bench.command(args)
        except (ValueError, OSError, sqlite3.Error):
            parser.exit(3, "benchmark input, campaign or output unavailable\n")
    if args.command == "verify":
        if args.pr_number is not None and args.repository is None:
            parser.error("--pr-number requires --repository")
        try:
            review = (
                ReviewContext(
                    repository=args.repository, number=args.pr_number, title=args.title
                )
                if args.repository is not None
                else None
            )
        except ValueError:
            parser.error("invalid review identity")
        # Check before a replay that can take many minutes.
        if args.output is not None and not args.output.parent.is_dir():
            parser.error("output directory does not exist")
        try:
            if args.dry_run:
                replay, _ = prepare(
                    args.repo,
                    args.base,
                    args.head,
                    args.title,
                    config=args.config,
                    review=review,
                )
                payload = replay.model_dump_json(indent=2)
                if args.output is None:
                    print(payload)
                else:
                    atomic_write(args.output, (payload + "\n").encode())
                return 3 if "SNAPSHOT_UNAVAILABLE" in replay.integrity_flags else 0
            if args.output is None:
                parser.error("verify requires --output unless --dry-run is used")
            report = verify(
                args.repo,
                args.base,
                args.head,
                args.title,
                args.worker,
                config=args.config,
                review=review,
            )
            atomic_write(
                args.output, (report.model_dump_json(indent=2) + "\n").encode()
            )
        except (InventoryError, OSError):
            parser.exit(3, "verification input or output unavailable\n")
        except ValueError:
            parser.exit(2, "invalid trusted profile or worker bundle\n")
        print(report.class_aware.verdict)
        return 3 if report.operational_error else 0
    if args.command == "report":
        try:
            with args.file.open("rb") as stream:
                raw = stream.read(32 * MAX_BYTES + 1)
            if len(raw) > 32 * MAX_BYTES:
                parser.error("report exceeds size limit")
            json.loads(raw, object_pairs_hook=unique_fields)
            report = Report.model_validate_json(raw)
        except (OSError, ValueError, RecursionError):
            parser.exit(2, "invalid report\n")
        print(
            markdown(report)
            if args.format == "markdown"
            else report.model_dump_json(indent=2)
        )
        return 0
    if args.command == "doctor":
        checks = local_prerequisites()
        print(
            json.dumps(
                {"local_prerequisites": checks, "daemon_probed": False}, indent=2
            )
        )
        return 0 if all(checks.values()) else 3
    if args.command == "classify":
        try:
            with open_objects(args.repo, args.base) as reader:
                revisions, changes = reader.inventory(args.base, args.head)
                try:
                    profile, config_digest = load_profile(reader, revisions.target_sha)
                except ValueError:
                    parser.exit(
                        2, "trusted target configuration is invalid or unavailable\n"
                    )
                classification = classify(reader, changes, args.title, profile)
        except (InventoryError, OSError):
            parser.exit(3, "comparison unavailable or outside supported Git limits\n")
        print(
            json.dumps(
                {
                    "schema_version": 1,
                    "revisions": revisions.model_dump(),
                    "config_digest": config_digest,
                    "changes": [change.model_dump() for change in changes],
                    "classification": classification.model_dump(),
                },
                indent=2,
            )
        )
        return 0
    if args.command == "schema":
        print(json.dumps(Observation.model_json_schema(), indent=2))
        return 0
    try:
        with args.file.open("rb") as stream:
            data = stream.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            parser.error("observation exceeds one MiB")
        # Validate names at every depth before applying Pydantic's JSON-mode types.
        json.loads(data.decode("utf-8"), object_pairs_hook=unique_fields)
        observation = Observation.model_validate_json(data)
    except (OSError, ValueError, RecursionError):
        parser.error("unreadable file or invalid observation")
    print(f"Valid observation ({observation.state}, {len(observation.tests)} tests)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
