"""Blinded class annotation and independent agreement analysis."""

import csv
import io
import json
import random
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path

from proofgate.models import checked_json
from proofgate.verification import Report, atomic_write

CLASSES = (
    "BUGFIX",
    "FEATURE",
    "REFACTOR",
    "DOCS",
    "TEST_ONLY",
    "DEPENDENCY",
    "MIXED",
    "UNKNOWN",
)
FIELDS = ("repository", "number", "intent", "evidence")


def template(db: sqlite3.Connection, out: Path, seed: int, per_repo: int) -> None:
    if not 1 <= per_repo <= 1000:
        raise ValueError("invalid annotation sample size")
    groups: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for repo, num, raw in db.execute(
        "SELECT repository,number,row_json FROM manifest ORDER BY repository,number"
    ):
        groups[repo][json.loads(raw)["stratum"]].append(num)
    rng = random.Random(seed)
    text = io.StringIO()
    writer = csv.writer(text)
    writer.writerow(FIELDS)
    for repo, strata in sorted(groups.items()):
        buckets = list(strata.values())
        rng.shuffle(buckets)
        for bucket in buckets:
            rng.shuffle(bucket)
        selected: list[int] = []
        while buckets and len(selected) < per_repo:
            for bucket in buckets[: per_repo - len(selected)]:
                selected.append(bucket.pop())
            buckets = [bucket for bucket in buckets if bucket]
        for number in sorted(selected):
            writer.writerow([repo, number, "", ""])
    atomic_write(out, text.getvalue().encode(), replace=False)


def _labels(path: Path) -> dict[tuple[str, int], tuple[str, str]]:
    with path.open("rb") as stream:
        raw = stream.read((8 << 20) + 1)
    if len(raw) > 8 << 20:
        raise ValueError("annotation file too large")
    rows = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
    if tuple(rows.fieldnames or ()) != FIELDS:
        raise ValueError("annotation header mismatch")
    result = {}
    for row in rows:
        if None in row or any(not row[field] for field in FIELDS):
            raise ValueError("incomplete annotation")
        key = row["repository"].lower(), int(row["number"])
        labels = row["intent"], row["evidence"]
        if (
            key[1] <= 0
            or key in result
            or labels[0] not in CLASSES
            or labels[1] not in {"PLAUSIBLE", "INSUFFICIENT", "UNCERTAIN"}
        ):
            raise ValueError("invalid annotation")
        result[key] = labels
    return result


def kappa(pairs: list[tuple[str, str]]) -> float | None:
    if not pairs:
        return None
    n = len(pairs)
    left = Counter(a for a, _ in pairs)
    right = Counter(b for _, b in pairs)
    expected = sum(v * right[k] for k, v in left.items())
    denominator = n * n - expected
    observed = sum(a == b for a, b in pairs) * n
    return (observed - expected) / denominator if denominator else None


def score(
    db: sqlite3.Connection, first: Path, second: Path, adjudicated: Path, out: Path
) -> None:
    a, b, truth = map(_labels, (first, second, adjudicated))
    if not a or a.keys() != b.keys() or a.keys() != truth.keys():
        raise ValueError("annotation sheets must cover the same nonempty subset")
    confusion = {k: Counter[str]() for k in CLASSES}
    missing = 0
    for repo, num in sorted(a):
        row = db.execute(
            "SELECT attempts.report FROM manifest LEFT JOIN attempts USING(repository,number) WHERE repository=? COLLATE NOCASE AND number=?",
            (repo, num),
        ).fetchone()
        if row is None:
            raise ValueError("annotation outside campaign")
        if row[0] is None:
            missing += 1
        else:
            kind = Report.model_validate_json(checked_json(row[0])).classification.kind
            if kind not in CLASSES:
                raise ValueError("unrecognized classification")
            confusion[truth[repo, num][0]][kind] += 1
    f1 = {}
    for kind in CLASSES:
        total = sum(confusion[kind].values()) + sum(
            row[kind] for row in confusion.values()
        )
        if total:
            f1[kind] = 2 * confusion[kind][kind] / total
    pairs = [(a[k], b[k]) for k in sorted(a)]
    metrics = {
        "annotated": len(a),
        "missing_predictions": missing,
        "intent_kappa": kappa([(x[0], y[0]) for x, y in pairs]),
        "evidence_kappa": kappa([(x[1], y[1]) for x, y in pairs]),
        "confusion_actual_by_predicted": confusion,
        "per_class_f1": f1,
        "macro_f1_observed_classes": sum(f1.values()) / len(f1) if f1 else None,
    }
    atomic_write(out, json.dumps(metrics, indent=2).encode())
