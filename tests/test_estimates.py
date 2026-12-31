"""Test pass rates and times."""

from __future__ import annotations

import math

import pytest
from hypothesis import given
from hypothesis import strategies as st

from nhseed import estimates


pass_counts = st.integers(1, 10**6).flatmap(lambda seeds: st.tuples(st.integers(0, seeds), st.just(seeds)))


@given(pass_counts)
def testIntervalContainsTheMeasuredShare(counts: tuple[int, int]) -> None:
    passes, seeds = counts
    rate = estimates.estimatePassRate(passes, seeds)
    ROUNDING = 1e-12
    assert 0 <= rate.low <= passes / seeds <= rate.high + ROUNDING <= 1 + ROUNDING


@pytest.mark.parametrize(
    ('passes', 'seeds', 'low', 'high'),
    # the ends of the first two rows are from `proportion_confint(method='wilson')` of statsmodels
    [(5, 10, 0.2366, 0.7634), (1, 100, 0.0018, 0.0545), (0, 1000, 0.0, 0.003), (0, 2, 0.0, 1.0)],
)
def testKnownIntervals(
    passes: int,
    seeds: int,
    low: float,
    high: float,
) -> None:
    rate = estimates.estimatePassRate(passes, seeds)
    assert rate.low == pytest.approx(low, abs=1e-4)
    assert rate.high == pytest.approx(high, abs=1e-4)


def testMatchTimeCountsTheGeneratedWorldsOfRejectedSeeds() -> None:
    rate = estimates.PassRate(passes=10, seeds=100, low=0.05, high=0.2)
    time = estimates.estimateMatchTime(rate, 0.5, prefilter_seconds_per_seed=1, warm_seconds_per_seed=8)
    assert (time.shortest_seconds, time.longest_seconds) == (25, 100)


def testMatchTimeIsUnknownWithoutAMatch() -> None:
    time = estimates.estimateMatchTime(estimates.estimatePassRate(0, 100), 0, 1, 8)
    assert time.longest_seconds == math.inf
