"""Test the text of an estimate."""

from __future__ import annotations

from nhseed import conditions, result_text
from nhseed.estimates import PassRate
from nhseed.odds import Odds
from nhseed.vocabulary import SearchSpeed


def testEstimateNamesTheFiltersWithoutData() -> None:
    text = result_text.formatEstimate(
        conditions.readCondition('smeltery-and-clay'),
        Odds(PassRate(0.1, 0.0829, 0.12), PassRate(0.15, 0.13, 0.17), 1000, ('clay blocks',)),
        SearchSpeed(prefilter_seconds_per_seed=0.2, warm_seconds_per_seed=8),
    )
    assert 'not enough data for clay blocks' in text
    assert 'time per match' not in text
    assert '10% of the seeds, 8.29% to 12%' in text


def testEstimateWithoutAPassHasAnUpperBound() -> None:
    text = result_text.formatEstimate(
        conditions.readCondition('stargate'),
        Odds(PassRate(0, 0, 0.003), PassRate(0, 0, 0.003), 1000, ()),
        SearchSpeed(None, None),
    )
    assert 'inside the limits: at most 0.3% of the seeds' in text
    assert 'time per match:    unknown' in text
