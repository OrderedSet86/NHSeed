"""Test the text of an estimate."""

from __future__ import annotations

from nhseed import conditions, result_text
from nhseed.corpus import PassCounts
from nhseed.vocabulary import SearchSpeed


def testEstimateNamesTheFiltersWithoutData() -> None:
    text = result_text.formatEstimate(
        conditions.readCondition('smeltery-and-clay'),
        PassCounts(seeds=1000, inside_limits=100, inside_bands=150, labels_without_data=('clay blocks',)),
        SearchSpeed(prefilter_seconds_per_seed=0.2, warm_seconds_per_seed=8),
    )
    assert 'not enough data for clay blocks' in text
    assert 'time per match' not in text
    assert '10% of the seeds, 8.29% to 12%' in text


def testEstimateWithoutAPassHasAnUpperBound() -> None:
    text = result_text.formatEstimate(
        conditions.readCondition('stargate'),
        PassCounts(1000, 0, 0, ()),
        SearchSpeed(None, None),
    )
    assert 'inside the limits: at most 0.3% of the seeds' in text
    assert 'time per match:    unknown' in text
