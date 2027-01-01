"""Test the order of matches and near misses."""

from __future__ import annotations

from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from nhseed import ranking
from nhseed.vocabulary import (
    Condition,
    EnchantingTableFilter,
    Finding,
    Limit,
    LimitKind,
    Position,
    Seed,
    SeedMatch,
    WaterFilter,
)


CONDITION = Condition(
    'test',
    (
        EnchantingTableFilter('table', Limit(LimitKind.AT_MOST, 200, 250)),
        WaterFilter('water', Limit(LimitKind.AT_LEAST, 400, 100), 4),
    ),
    (),
)
value_pairs = st.tuples(st.floats(0, 250), st.integers(100, 5000))


@given(value_pairs, value_pairs)
def testMatchRanksBeforeANearMiss(first: tuple[float, int], second: tuple[float, int]) -> None:
    first_misses, second_misses = countMisses(*first), countMisses(*second)
    if first_misses < second_misses:
        assert buildKey(*first) < buildKey(*second)


@given(st.floats(0, 200), st.integers(100, 399), st.integers(100, 399))
def testNearMissWithTheSmallerOvershootRanksFirst(distance: float, water: int, other_water: int) -> None:
    if water > other_water:
        assert buildKey(distance, water) < buildKey(distance, other_water)


@given(st.floats(0, 200), st.floats(0, 200), st.floats(0, 1e6), st.floats(0, 1e6))
def testMoreLootRanksFirstAmongSeedsInsideTheLimits(
    distance: float,
    other_distance: float,
    loot_value: float,
    other_loot_value: float,
) -> None:
    keys = [
        ranking.buildRankKey(CONDITION, SeedMatch(Seed(1), Position(0, 0), (Finding(blocks, None),), value))
        for blocks, value in ((distance, loot_value), (other_distance, other_loot_value))
    ]
    if loot_value > other_loot_value:
        assert keys[0] < keys[1]


@given(st.floats(0, 250), st.floats(0, 250))
def testKeyWorksBeforeTheLaterFiltersAreMeasured(distance: float, other_distance: float) -> None:
    keys = [
        ranking.buildRankKey(CONDITION, SeedMatch(Seed(1), Position(0, 0), (Finding(value, None),)))
        for value in sorted((distance, other_distance))
    ]
    assert keys == sorted(keys)


@given(value_pairs)
def testAllowedMissRanksAfterAMatchAndBeforeANearMiss(values: tuple[float, int]) -> None:
    loose = replace(CONDITION, allowed_misses=1)
    match = buildMatch(Finding(values[0], None), Finding(values[1], None))
    without_table = buildMatch(None, Finding(400, None))
    assert ranking.isNearMiss(loose, match) == (countMisses(*values) == 2)
    assert not ranking.isRejected(loose, without_table.findings)
    assert ranking.isRejected(CONDITION, without_table.findings)
    if countMisses(*values) == 0:
        assert ranking.buildRankKey(loose, match) < ranking.buildRankKey(loose, without_table)
    if countMisses(*values) == 2:
        assert ranking.buildRankKey(loose, match) > ranking.buildRankKey(loose, without_table)


def buildMatch(*findings: Finding | None) -> SeedMatch:
    return SeedMatch(Seed(1), Position(0, 0), findings)


def countMisses(distance: float, water: int) -> int:
    return (distance > 200) + (water < 400)


def buildKey(distance: float, water: int) -> ranking.RankKey:
    findings = (Finding(distance, Position(0, 0)), Finding(water, None))
    return ranking.buildRankKey(CONDITION, SeedMatch(Seed(1), Position(0, 0), findings))
