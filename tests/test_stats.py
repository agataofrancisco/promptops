"""Estatistica: Wilson, Newcombe, bootstrap, poder/MDE e decisao sem vencedores prematuros."""

import random

import pytest

from promptops.stats.continuous import bootstrap_mean_difference
from promptops.stats.decision import BinaryArm, decide, mde_for_n, required_n_per_arm
from promptops.stats.proportions import newcombe_difference, wilson


def test_wilson_matches_known_value_for_50_of_100():
    interval = wilson(50, 100)
    assert interval.estimate == 0.5
    assert round(interval.low, 4) == 0.4038
    assert round(interval.high, 4) == 0.5962


def test_wilson_stays_inside_unit_interval_at_the_extremes():
    zero = wilson(0, 10)
    full = wilson(10, 10)
    assert zero.low == 0.0 and 0.0 < zero.high < 0.35
    assert 0.65 < full.low < 1.0 and full.high == 1.0


def test_wilson_with_no_data_is_the_whole_interval():
    interval = wilson(0, 0)
    assert (interval.low, interval.high) == (0.0, 1.0)


@pytest.mark.parametrize("successes, n", [(-1, 10), (11, 10), (0, -3)])
def test_wilson_rejects_impossible_counts(successes, n):
    with pytest.raises(ValueError):
        wilson(successes, n)


def test_newcombe_contains_the_point_estimate_and_is_symmetric_for_equal_arms():
    same = newcombe_difference(50, 100, 50, 100)
    assert same.estimate == 0.0
    assert same.low < 0.0 < same.high
    shifted = newcombe_difference(40, 100, 60, 100)
    assert shifted.low < shifted.estimate < shifted.high


def test_newcombe_excludes_zero_for_a_clear_large_difference():
    interval = newcombe_difference(400, 1000, 500, 1000)
    assert interval.excludes_zero and interval.estimate == pytest.approx(0.1)


def test_required_sample_for_mde_five_points_on_sixty_percent_baseline():
    n = required_n_per_arm(0.60, 0.05)
    assert 1400 <= n <= 1550
    assert mde_for_n(0.60, n) == pytest.approx(0.05, abs=0.002)


def test_decision_with_tiny_sample_reports_insufficient_and_no_winner():
    decision = decide(BinaryArm(20, 40), BinaryArm(28, 40), min_n_per_arm=1471)
    assert decision.winner is None
    assert decision.insufficient_sample_size is True
    assert any("40 < 1471" in reason for reason in decision.reasons)


def test_decision_declares_winner_only_with_enough_sample_and_ci_away_from_zero():
    decision = decide(BinaryArm(1800, 3000), BinaryArm(2100, 3000), min_n_per_arm=1471)
    assert decision.winner == "treatment"
    assert decision.insufficient_sample_size is False


def test_decision_without_effect_stays_inconclusive():
    decision = decide(BinaryArm(1500, 2500), BinaryArm(1500, 2500), min_n_per_arm=1471)
    assert decision.winner is None
    assert decision.insufficient_sample_size is False
    assert "inclui zero" in decision.reasons[0]


def test_known_effect_is_detected_from_synthetic_bernoulli_data():
    rng = random.Random(11)
    control = sum(rng.random() < 0.60 for _ in range(4000))
    treatment = sum(rng.random() < 0.65 for _ in range(4000))
    decision = decide(
        BinaryArm(control, 4000),
        BinaryArm(treatment, 4000),
        min_n_per_arm=required_n_per_arm(0.60, 0.05),
    )
    assert decision.winner == "treatment"


def test_small_known_effect_is_not_declared_with_small_sample():
    rng = random.Random(3)
    control = sum(rng.random() < 0.60 for _ in range(60))
    treatment = sum(rng.random() < 0.70 for _ in range(60))
    decision = decide(
        BinaryArm(control, 60),
        BinaryArm(treatment, 60),
        min_n_per_arm=required_n_per_arm(0.60, 0.05),
    )
    assert decision.winner is None and decision.insufficient_sample_size is True


def test_bootstrap_recovers_a_known_mean_shift():
    control = [100.0 + (i % 7) for i in range(400)]
    treatment = [value + 5.0 for value in control]
    interval = bootstrap_mean_difference(control, treatment, resamples=500)
    assert interval.estimate == pytest.approx(5.0)
    assert interval.low <= 5.0 <= interval.high


def test_bootstrap_is_reproducible_with_fixed_seed():
    a = bootstrap_mean_difference([1.0, 2.0, 3.0], [2.0, 3.0, 4.0], resamples=200)
    b = bootstrap_mean_difference([1.0, 2.0, 3.0], [2.0, 3.0, 4.0], resamples=200)
    assert a == b


def test_bootstrap_rejects_empty_arm():
    with pytest.raises(ValueError):
        bootstrap_mean_difference([], [1.0])
