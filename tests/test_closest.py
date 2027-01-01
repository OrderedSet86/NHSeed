"""Test the choice of the seeds that are closest to a match."""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

from generated_searches import DRY_BIOMES, conditions_with_prefilter, prefilterRows
from hypothesis import given
from hypothesis import strategies as st

from nhseed import conditions, measures
from nhseed.closest import ClosestSeeds, findLastGate
from nhseed.vocabulary import BiomePairFilter, CheckOutcome, Condition


STARGATE = conditions.readCondition('stargate')
NO_DRY_BIOMES: frozenset[int] = frozenset()


def testSeedThatPassedMoreFiltersIsCloser() -> None:
    closest = ClosestSeeds(STARGATE)
    closest.recordSites({'seed': 1, 'kill': 'villagepiece', 'value': 431.0}, NO_DRY_BIOMES)
    closest.recordSites({'seed': 2, 'kill': 'enchant', 'value': None}, NO_DRY_BIOMES)
    closest.recordSites({'seed': 3, 'kill': 'enchant', 'value': 900.0}, NO_DRY_BIOMES)
    closest.recordSites({'seed': 4, 'kill': 'witcherycircle', 'value': 510.0}, NO_DRY_BIOMES)
    assert [checked.seed for checked in closest.listSeeds()] == [3, 2, 4, 1]

    measures_by_index = [entry['measure'] for entry in _listRawFilters()]
    rejections = dict(zip(measures_by_index, closest.rejections, strict=True))
    assert (rejections['village_piece'], rejections['coven_circle'], rejections['enchanting_table']) == (1, 1, 2)


def testKilledSeedHasThePassedAndTheUncheckedFilters() -> None:
    closest = ClosestSeeds(STARGATE)
    closest.recordSites({'seed': 1, 'kill': 'enchant', 'value': 620.5}, NO_DRY_BIOMES)
    (checked,) = closest.listSeeds()
    outcomes = {entry['measure']: check.outcome for entry, check in zip(_listRawFilters(), checked.checks, strict=True)}
    assert outcomes['village_piece'] is outcomes['coven_circle'] is CheckOutcome.PASSED
    assert outcomes['enchanting_table'] is CheckOutcome.MISSED
    assert outcomes['biome_pair'] is CheckOutcome.UNCHECKED


def testLastGateNeedsAGateForEachSiteFilter() -> None:
    assert findLastGate(STARGATE) is None
    gated_filters = tuple(entry for entry in STARGATE.prefilter_filters if not isinstance(entry, BiomePairFilter))
    assert findLastGate(replace(STARGATE, prefilter_filters=gated_filters)) == 'enchant'
    assert findLastGate(replace(STARGATE, prefilter_filters=gated_filters[:1])) == 'villagepiece'


@given(conditions_with_prefilter, st.lists(prefilterRows(), max_size=12))
def testEachRejectedSeedHasOneRejectingFilter(condition: Condition, rows: list[dict[str, Any]]) -> None:
    closest = ClosestSeeds(condition)
    rejected = [row for row in rows if measures.matchRow(condition, row, DRY_BIOMES) is None]
    for row in rejected:
        closest.recordSites(row, DRY_BIOMES)
    assert sum(closest.rejections) == len(rejected)
    assert len(closest.listSeeds()) == min(5, len(rejected))
    for checked in closest.listSeeds():
        assert any(check.outcome is not CheckOutcome.PASSED for check in checked.checks)


def _listRawFilters() -> list[dict[str, Any]]:
    raw_filters: list[dict[str, Any]] = json.loads(conditions.formatCondition(STARGATE))['filters']
    return raw_filters
