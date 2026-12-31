"""Test the estimate of the time until the end of a search."""

from __future__ import annotations

from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from nhseed import time_left
from nhseed.vocabulary import RemainingWork


IDLE = RemainingWork(
    max_servers=3,
    prefilter_seconds=(),
    warm_seconds=(),
    booted_warm_servers=0,
    batch_seconds=(),
    boot_seconds=70,
    expected_worlds=0,
    world_seconds=8,
)
seconds = st.floats(min_value=0, max_value=10_000)
seconds_tuples = st.lists(seconds, max_size=4).map(tuple)
works = st.builds(
    RemainingWork,
    st.integers(1, 6),
    seconds_tuples,
    seconds_tuples,
    st.integers(0, 4),
    seconds_tuples,
    seconds,
    st.integers(0, 500),
    seconds,
)


@pytest.mark.parametrize(
    ('work', 'expected_seconds'),
    [
        (IDLE, 0),
        (replace(IDLE, prefilter_seconds=(30, 50)), 50),
        (replace(IDLE, batch_seconds=(40, 40, 40)), 110),
        (replace(IDLE, max_servers=1, batch_seconds=(40, 40)), 220),
        (replace(IDLE, prefilter_seconds=(30,), max_servers=1, expected_worlds=2), 116),
        (replace(IDLE, warm_seconds=(4, 4), booted_warm_servers=2, max_servers=2, expected_worlds=10), 44),
    ],
)
def testTimeOfKnownWork(work: RemainingWork, expected_seconds: float) -> None:
    assert time_left.estimateSecondsLeft(work) == pytest.approx(expected_seconds)


@given(works)
def testSearchEndsAfterEachRunningServer(work: RemainingWork) -> None:
    assert time_left.estimateSecondsLeft(work) >= max(*work.prefilter_seconds, *work.warm_seconds, 0, 0)


@given(works, seconds)
def testFurtherBatchNeverShortensTheChecks(work: RemainingWork, batch_seconds: float) -> None:
    checks = replace(work, expected_worlds=0)
    longer = replace(checks, batch_seconds=(*checks.batch_seconds, batch_seconds))
    assert time_left.estimateSecondsLeft(longer) >= time_left.estimateSecondsLeft(checks)
