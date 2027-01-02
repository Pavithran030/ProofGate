"""Deterministic metadata sampling and transactional local replay."""

import argparse
import csv
import hashlib
import io
import json
import random
import sqlite3
from collections import defaultdict
from datetime import date
from pathlib import Path
from typing import Annotated

from pydantic import Field, field_validator

from proofgate import annotations
from proofgate.git import InventoryError
from proofgate.metadata import collect
from proofgate.models import GitSHA, Record, checked_json
from proofgate.policy import evaluate
from proofgate.sandbox.qemu import QemuBackend
from proofgate.statistics import Pair, campaign_statistics
from proofgate.verification import Report, ReviewContext, atomic_write, verify


class Candidate(Record):
    repository: Annotated[str, Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")]
    number: Annotated[int, Field(gt=0)]
    target: GitSHA
    head: GitSHA
    title: Annotated[str, Field(max_length=1024)]
    stratum: Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]

    @field_validator("repository")
    @classmethod
    def reject_dot_segments(cls, value: str) -> str:
        if any(part in {".", ".."} for part in value.split("/")):
            raise ValueError("invalid repository")
        return value


class ManifestRow(Candidate):
    population: Annotated[int, Field(gt=0)]
    selected: Annotated[int, Field(gt=0)]
    seed: int


class SampleProfile(Record):
    seed: int = 20261215
    per_stratum: Annotated[int, Field(ge=1, le=500)]
    candidates: list[Candidate]


def _bounded(path: Path) -> bytes:
    with path.open("rb") as stream:
        raw = stream.read((16 << 20) + 1)
    if len(raw) > 16 << 20:
        raise ValueError("metadata exceeds budget")
    return raw


def sample(profile: SampleProfile) -> list[ManifestRow]:
    groups: dict[tuple[str, str], list[Candidate]] = defaultdict(list)
    seen = set()
    for row in profile.candidates:
        key = (row.repository.lower(), row.number)
        if key in seen:
            raise ValueError("duplicate PR identity")
        seen.add(key)
        groups[(row.repository, row.stratum)].append(row)
    rng = random.Random(profile.seed)
    result = []
    for _, group in sorted(groups.items()):
        n = min(len(group), profile.per_stratum)
        for row in sorted(
            rng.sample(sorted(group, key=lambda r: r.number), n), key=lambda r: r.number
        ):
            result.append(
                ManifestRow(
                    **row.model_dump(),
                    population=len(group),
                    selected=n,
                    seed=profile.seed,
                )
            )
    return result


def add_commands(parent: argparse.ArgumentParser) -> None:
    sub = parent.add_subparsers(dest="bench_command", required=True)
    c = sub.add_parser(
        "collect", help="retrieve public merged PR metadata for screening"
    )
    c.add_argument("--repository", required=True)
    c.add_argument("--start", type=date.fromisoformat, required=True)
    c.add_argument("--end", type=date.fromisoformat, required=True)
    c.add_argument("--max-pages", type=int, default=10)
    c.add_argument("--out", type=Path, required=True)
    s = sub.add_parser("sample", help="sample a trusted local metadata population")
    s.add_argument("--profile", required=True, type=Path)
    s.add_argument("--out", required=True, type=Path)
    r = sub.add_parser(
        "replay", help="replay pinned rows from operator-owned local clones"
    )
    r.add_argument("--manifest", required=True, type=Path)
    r.add_argument("--db", required=True, type=Path)
    r.add_argument("--repos", required=True, type=Path)
    r.add_argument("--worker", type=Path)
    r.add_argument("--resume", action="store_true")
    a = sub.add_parser("analyze", help="export paired policy outcomes and raw counts")
    a.add_argument("--db", required=True, type=Path)
    a.add_argument("--out", required=True, type=Path)
    template = sub.add_parser(
        "annotation-template", help="create a blinded annotation subset"
    )
    template.add_argument("--db", required=True, type=Path)
    template.add_argument("--out", required=True, type=Path)
    template.add_argument("--seed", default=20261215, type=int)
    template.add_argument("--per-repo", default=50, type=int)
    score = sub.add_parser(
        "score-annotations", help="compare independent labels and adjudicated intent"
    )
    for field in ("db", "first", "second", "adjudicated", "out"):
        score.add_argument("--" + field, required=True, type=Path)


def replay(args: argparse.Namespace) -> None:
    raw = _bounded(args.manifest)
    rows = [
        ManifestRow.model_validate_json(checked_json(line))
        for line in raw.splitlines()
        if line
    ]
    if len({(r.repository.lower(), r.number) for r in rows}) != len(rows):
        raise ValueError("duplicate manifest entry")
    strata: dict[tuple[str, str], list[ManifestRow]] = defaultdict(list)
    for row in rows:
        strata[row.repository, row.stratum].append(row)
    for members in strata.values():
        if any(
            r.selected != len(members)
            or r.population != members[0].population
            or r.selected > r.population
            for r in members
        ):
            raise ValueError("manifest sampling counts are inconsistent")
    if args.worker:
        # Otherwise a bad bundle would permanently exclude every row it touches.
        QemuBackend.load(args.worker)
    # A campaign binds input and worker profile to the implementation that produced it.
    identity = hashlib.sha256(raw)
    identity.update(
        _bounded(args.worker / "worker.json") if args.worker else b"no-worker"
    )
    for path in sorted(Path(__file__).parent.rglob("*.py")):
        identity.update(path.read_bytes())
    db = sqlite3.connect(args.db)
    try:
        db.execute(
            "CREATE TABLE IF NOT EXISTS campaign (id INTEGER PRIMARY KEY CHECK(id=1), digest TEXT NOT NULL)"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS attempts (repository TEXT, number INTEGER, stratum TEXT NOT NULL, report TEXT, exclusion TEXT, PRIMARY KEY(repository,number))"
        )
        db.execute(
            "CREATE TABLE IF NOT EXISTS manifest (repository TEXT, number INTEGER, row_json TEXT NOT NULL, PRIMARY KEY(repository,number))"
        )
        with db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute("SELECT digest FROM campaign WHERE id=1").fetchone()
            if existing and (not args.resume or existing[0] != identity.hexdigest()):
                raise ValueError("campaign already exists or profile changed")
            db.execute(
                "INSERT OR IGNORE INTO campaign VALUES(1,?)", (identity.hexdigest(),)
            )
            db.executemany(
                "INSERT OR IGNORE INTO manifest VALUES(?,?,?)",
                ((r.repository, r.number, r.model_dump_json()) for r in rows),
            )
        root = args.repos.resolve(strict=True)
        for row in rows:
            key = (row.repository, row.number)
            if db.execute(
                "SELECT 1 FROM attempts WHERE repository=? AND number=?", key
            ).fetchone():
                continue
            clone = (root / row.repository).resolve()
            if not clone.is_relative_to(root):
                raise ValueError("invalid clone location")
            try:
                report = verify(
                    clone,
                    row.target,
                    row.head,
                    row.title,
                    args.worker,
                    review=ReviewContext(
                        repository=row.repository, number=row.number, title=row.title
                    ),
                ).model_dump_json()
                error = None
            except (InventoryError, OSError):
                report = None
                error = "INPUT_OR_REVISION_UNAVAILABLE"
            except ValueError:
                report = None
                error = "CONFIGURATION_INVALID"
            with db:
                db.execute(
                    "INSERT OR IGNORE INTO attempts VALUES(?,?,?,?,?)",
                    (*key, row.stratum, report, error),
                )
    finally:
        db.close()


def analyze(database: Path, out: Path) -> None:
    if not database.is_file():
        raise ValueError("campaign unavailable")
    db = sqlite3.connect(database.resolve().as_uri() + "?mode=ro", uri=True)
    details = io.StringIO()
    writer = csv.writer(details)
    writer.writerow(
        ["repository", "number", "stratum", "class_aware", "strict", "exclusion"]
    )
    counts: dict[str, dict[str, int]] = {"class_aware": {}, "strict": {}}
    exclusions = attempts = 0
    pairs = []
    coverage_sensitivity: dict[str, dict[str, int]] = {}
    repeat_sensitivity: dict[str, dict[str, int]] = {}
    try:
        db.execute("BEGIN")
        planned = db.execute("SELECT COUNT(*) FROM manifest").fetchone()[0]
        for repo, num, stratum, raw, reason, row_json in db.execute(
            "SELECT repository,number,stratum,report,exclusion,row_json FROM attempts JOIN manifest USING(repository,number) ORDER BY repository,number"
        ):
            attempts += 1
            if raw is None:
                exclusions += 1
                writer.writerow([repo, num, stratum, "", "", reason])
            else:
                r = Report.model_validate_json(checked_json(raw))
                inputs = (
                    r.classification.kind,
                    r.candidates,
                    r.integrity_flags,
                    r.runs,
                    r.required_repeats,
                )
                aware = evaluate(*inputs)
                strict = evaluate(*inputs, strict=True)
                if r.classification.kind == "FEATURE":
                    for threshold in (0.0, 0.4, 0.6, 0.8, 1.0):
                        decision = evaluate(*inputs, min_diff_coverage=threshold)
                        table = coverage_sensitivity.setdefault(str(threshold), {})
                        table[decision.verdict] = table.get(decision.verdict, 0) + 1
                for count in (1, 3, 5):
                    if count > r.required_repeats:
                        continue
                    prefix = tuple(run for run in r.runs if run.repeat_index < count)
                    # Later infrastructure flags are campaign-level, so failed attempts cannot
                    # support a clean retrospective prefix comparison.
                    if r.operational_error:
                        continue
                    decision = evaluate(
                        r.classification.kind,
                        r.candidates,
                        r.integrity_flags,
                        prefix,
                        count,
                    )
                    table = repeat_sensitivity.setdefault(str(count), {})
                    table[decision.verdict] = table.get(decision.verdict, 0) + 1
                row = ManifestRow.model_validate_json(checked_json(row_json))
                if not 0 < row.selected <= row.population or (row.target, row.head) != (
                    r.revisions.target_sha,
                    r.revisions.head_sha,
                ):
                    raise ValueError("campaign report does not match manifest")
                measured = [run.wall_ms for run in r.runs if run.wall_ms is not None]
                duration = (
                    sum(measured) if measured and len(measured) == len(r.runs) else None
                )
                pairs.append(
                    Pair(
                        repo,
                        r.classification.kind,
                        row.population / row.selected,
                        aware.verdict,
                        strict.verdict,
                        duration,
                    )
                )
                for label, decision in (
                    ("class_aware", aware),
                    ("strict", strict),
                ):
                    counts[label][decision.verdict] = (
                        counts[label].get(decision.verdict, 0) + 1
                    )
                writer.writerow([repo, num, stratum, aware.verdict, strict.verdict, ""])
    finally:
        db.close()
    out.mkdir(parents=True, exist_ok=True)
    atomic_write(out / "outcomes.csv", details.getvalue().encode())
    sensitivity = {}
    for name, table in counts.items():
        n = sum(table.values())
        adverse = table.get("NO_EVIDENCE", 0) + table.get("CONTRADICTED", 0)
        sensitivity[name] = (
            [adverse / n, (adverse + table.get("INCONCLUSIVE", 0)) / n] if n else None
        )
    atomic_write(
        out / "summary.json",
        json.dumps(
            {
                "planned": planned,
                "attempted": attempts,
                "pending": planned - attempts,
                "excluded": exclusions,
                "counts": counts,
                "unweighted_adverse_fraction_bounds": sensitivity,
                "statistics": campaign_statistics(pairs),
                "feature_threshold_sensitivity": coverage_sensitivity,
                "repeat_sensitivity_operationally_complete": repeat_sensitivity,
            },
            indent=2,
        ).encode(),
    )


def command(args: argparse.Namespace) -> int:
    if args.bench_command == "collect":
        atomic_write(
            args.out, collect(args.repository, args.start, args.end, args.max_pages)
        )
    elif args.bench_command == "sample":
        profile = SampleProfile.model_validate_json(
            checked_json(_bounded(args.profile))
        )
        atomic_write(
            args.out,
            "".join(r.model_dump_json() + "\n" for r in sample(profile)).encode(),
        )
    elif args.bench_command == "replay":
        replay(args)
    elif args.bench_command in {"annotation-template", "score-annotations"}:
        db = sqlite3.connect(args.db.resolve().as_uri() + "?mode=ro", uri=True)
        try:
            if args.bench_command == "annotation-template":
                annotations.template(db, args.out, args.seed, args.per_repo)
            else:
                annotations.score(
                    db, args.first, args.second, args.adjudicated, args.out
                )
        finally:
            db.close()
    else:
        analyze(args.db, args.out)
    return 0
