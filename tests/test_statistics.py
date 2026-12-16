import pytest

from proofgate.statistics import (
    Pair,
    campaign_statistics,
    exact_mcnemar,
    summarize,
    wilson,
)


def test_weighted_rates_and_pairing() -> None:
    rows = [
        Pair("a", "BUGFIX", 9, "VERIFIED", "CONTRADICTED", 100),
        Pair("b", "FEATURE", 1, "INCONCLUSIVE", "VERIFIED", None),
    ]
    stats = campaign_statistics(rows)
    assert stats["all"]["aware"]["weighted_acceptance_proxy"] == 0.9
    assert stats["all"]["aware"]["acceptance_proxy"] == 0.5
    assert stats["all"]["paired"]["aligned_determinate"] == 1
    assert stats["all"]["observed_replay_time_ms"]["median"] == 100
    assert stats["weighted_paired_acceptance_difference_repo_bootstrap_95"] == [-1, 1]
    assert stats == campaign_statistics(list(reversed(rows)))


def test_empty_and_discordant_counts() -> None:
    assert summarize([])["paired"]["exact_mcnemar_p"] is None
    assert exact_mcnemar(5, 0) == pytest.approx(1 / 16)
    assert exact_mcnemar(0, 5) == pytest.approx(1 / 16)
    assert wilson(0, 0) is None
    assert wilson(5, 10) == pytest.approx([0.236593, 0.763407], abs=1e-6)
