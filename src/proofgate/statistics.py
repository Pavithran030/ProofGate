"""Campaign statistics with one paired observation per pull request."""

import math
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from statistics import NormalDist, median

ACCEPTED = {"VERIFIED", "EXEMPT"}
ADVERSE = {"CONTRADICTED", "NO_EVIDENCE"}


@dataclass(frozen=True)
class Pair:
    repo: str
    kind: str
    weight: float
    aware: str
    strict: str
    wall_ms: int | None


def wilson(success: int, total: int) -> list[float] | None:
    if total == 0:
        return None
    z = NormalDist().inv_cdf(0.975)
    p = success / total
    denom = 1 + z * z / total
    middle = (p + z * z / (2 * total)) / denom
    radius = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return [max(0.0, middle - radius), min(1.0, middle + radius)]


def exact_mcnemar(b: int, c: int) -> float:
    """Two-sided binomial tail conditional on the discordant count."""
    n = b + c
    k = min(b, c)
    if k * 2 >= n - 1:
        return 1.0
    term = math.exp(
        math.lgamma(n + 1)
        - math.lgamma(k + 1)
        - math.lgamma(n - k + 1)
        - n * math.log(2)
    )
    tail = term
    while k and term > tail * 1e-16:
        term *= k / (n - k + 1)
        tail += term
        k -= 1
    return min(1.0, 2 * tail)


def summarize(pairs: list[Pair]) -> dict[str, object]:
    metrics: dict[str, object] = {}
    total = len(pairs)
    weight = sum(p.weight for p in pairs)
    for name in ("aware", "strict"):
        verdicts = [(p.aware if name == "aware" else p.strict, p.weight) for p in pairs]
        counts = Counter(v for v, _ in verdicts)
        accepted = sum(counts[v] for v in ACCEPTED)
        adverse = sum(counts[v] for v in ADVERSE)
        determinate_nonexempt = adverse + counts["VERIFIED"]
        metrics[name] = {
            "counts": dict(counts),
            "acceptance_proxy": accepted / total if total else None,
            "unweighted_wilson_95": wilson(accepted, total),
            "weighted_acceptance_proxy": sum(w for v, w in verdicts if v in ACCEPTED)
            / weight
            if weight
            else None,
            "conditional_adverse_fraction": adverse / determinate_nonexempt
            if determinate_nonexempt
            else None,
        }
    eligible = [p for p in pairs if "INCONCLUSIVE" not in (p.aware, p.strict)]
    b = sum(p.aware in ACCEPTED and p.strict in ADVERSE for p in eligible)
    c = sum(p.strict in ACCEPTED and p.aware in ADVERSE for p in eligible)
    times = sorted(p.wall_ms for p in pairs if p.wall_ms is not None)
    metrics["paired"] = {
        "aligned_determinate": len(eligible),
        "aware_only_accepted": b,
        "strict_only_accepted": c,
        "exact_mcnemar_p": exact_mcnemar(b, c) if eligible else None,
    }
    metrics["observed_replay_time_ms"] = {
        "measured_prs": len(times),
        "median": median(times) if times else None,
        "p95_nearest_rank": times[math.ceil(len(times) * 0.95) - 1] if times else None,
    }
    return metrics


def campaign_statistics(pairs: list[Pair]) -> dict[str, object]:
    repos: dict[str, list[Pair]] = defaultdict(list)
    classes: dict[str, list[Pair]] = defaultdict(list)
    for row in pairs:
        repos[row.repo].append(row)
        classes[row.kind].append(row)
    # Sample whole repositories; the same draws apply to both policies.
    clusters = []
    for _, members in sorted(repos.items()):
        delta = sum(
            p.weight * (int(p.aware in ACCEPTED) - int(p.strict in ACCEPTED))
            for p in members
        )
        clusters.append((delta, sum(p.weight for p in members)))
    interval = None
    if len(clusters) >= 2:
        rng = random.Random(20261215)
        draws = []
        for _ in range(2000):
            sample = rng.choices(clusters, k=len(clusters))
            draws.append(
                sum(delta for delta, _ in sample) / sum(weight for _, weight in sample)
            )
        draws.sort()
        interval = [draws[49], draws[1949]]
    return {
        "all": summarize(pairs),
        "by_repository": {r: summarize(items) for r, items in sorted(repos.items())},
        "by_class": {k: summarize(items) for k, items in sorted(classes.items())},
        "weighted_paired_acceptance_difference_repo_bootstrap_95": interval,
        "bootstrap_repositories": len(clusters),
        "bootstrap_seed": 20261215,
    }
