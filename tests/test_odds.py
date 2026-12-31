"""Test the odds from generated corpora and from the corpora of the app."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import pytest
from generated_searches import DRY_BIOMES, PIECES, conditions_with_prefilter, prefilterRows
from hypothesis import given
from hypothesis import strategies as st

from nhseed import conditions, corpus, item_rates, odds
from nhseed.estimates import PassRate
from nhseed.vocabulary import (
    Condition,
    EnchantingTableFilter,
    ItemKey,
    Limit,
    LimitKind,
    PrefilterFilter,
    StructureChestFilter,
    StructureListFilter,
    VillagePieceFilter,
    WantedItem,
)


APP_DATA = odds.readOddsData('2.9.3', 'RWG2_CONTINENTS') or pytest.fail('the app does not have odds data')
SITE_FILTERS = conditions.readCondition('stargate').prefilter_filters


@given(
    conditions_with_prefilter,
    st.lists(prefilterRows(), min_size=1, max_size=20),
    st.lists(prefilterRows(), max_size=5),
)
def testRatesAreSharesInsideTheirInterval(
    condition: Condition,
    random_rows: list[dict[str, Any]],
    search_rows: list[dict[str, Any]],
) -> None:
    random_corpus, search_corpus = (
        corpus.buildCorpus(rows, PIECES, DRY_BIOMES, has_biome_pairs=True) for rows in (random_rows, search_rows)
    )
    gate = VillagePieceFilter('gate', Limit(LimitKind.AT_MOST, 300, 300), ('ComponentSmeltery',))
    gated = corpus.selectInsideGates(search_corpus, (gate,), checked_seeds=1000)
    estimated = odds.estimateOdds(replace(APP_DATA, corpora=(random_corpus, gated)), condition)
    for rate in (estimated.match, estimated.generated):
        ROUNDING = 1e-9
        assert 0 <= rate.low <= rate.share + ROUNDING
        assert rate.share <= rate.high + ROUNDING
        assert rate.high <= 1


@pytest.mark.parametrize('changed', range(len(SITE_FILTERS)))
@pytest.mark.parametrize('other_blocks', [200, 300, 500])
def testOneBlockMoreChangesTheOddsALittle(changed: int, other_blocks: int) -> None:
    LARGEST_STEP = 1.2
    limits = [other_blocks] * len(SITE_FILTERS)
    shares = []
    for blocks in range(50, corpus.REACH_BLOCKS + 1):
        limits[changed] = blocks
        filters = tuple(limitTo(entry, limit) for entry, limit in zip(SITE_FILTERS, limits, strict=True))
        shares.append(odds.estimateOdds(APP_DATA, Condition('test', filters, ())).match.share)
    steps = [later / earlier for earlier, later in zip(shares, shares[1:], strict=False)]
    ROUNDING = 1e-9
    assert min(steps) >= 1 - ROUNDING
    assert max(steps) < LARGEST_STEP


@pytest.mark.parametrize('filter_index', range(3))
def testCommonSitesHaveTheMeasuredShare(filter_index: int) -> None:
    entry = limitTo(SITE_FILTERS[filter_index], 400)
    random_corpora = [sample for sample in APP_DATA.corpora if not sample.gates]
    passes = sum(int(corpus.checkFilters(sample, [entry]).sum()) for sample in random_corpora)
    measured_share = passes / sum(sample.checked_seeds for sample in random_corpora)
    estimated = odds.estimateOdds(APP_DATA, Condition('test', (entry,), ()))
    assert estimated.match.share == pytest.approx(measured_share, rel=0.05)
    assert estimated.match.low < measured_share < estimated.match.high


@pytest.mark.parametrize(
    'entry',
    [
        VillagePieceFilter('a', Limit(LimitKind.AT_MOST, 100, 100), ('UnknownPiece',)),
        EnchantingTableFilter('a', Limit(LimitKind.AT_MOST, corpus.REACH_BLOCKS, corpus.REACH_BLOCKS + 1)),
    ],
)
def testFilterWithoutDataIsNamed(entry: PrefilterFilter) -> None:
    with_entry = odds.estimateOdds(APP_DATA, Condition('test', (SITE_FILTERS[0], entry), ()))
    without_entry = odds.estimateOdds(APP_DATA, Condition('test', (SITE_FILTERS[0],), ()))
    assert with_entry == replace(without_entry, labels_without_data=('a',))


@pytest.mark.parametrize('one_chest', [False, True])
def testChestItemsAreMoreLikelyInALargerArea(one_chest: bool) -> None:
    shares = [estimateItem(1, radius, one_chest).share for radius in range(5, 70)]
    assert shares == sorted(shares)
    assert 0 < shares[0] < shares[-1] < 1


def testMoreItemsAreLessLikely() -> None:
    shares = [estimateItem(minimum, 60, one_chest=False).share for minimum in range(1, 10)]
    assert shares == sorted(shares, reverse=True)


@pytest.mark.parametrize('name', sorted(path.stem for path in conditions.PRESETS_DIR.glob('*.json')))
def testEachPresetHasOdds(name: str) -> None:
    estimated = odds.estimateOdds(APP_DATA, conditions.readCondition(name))
    assert not estimated.labels_without_data
    assert 0 < estimated.match.low < estimated.match.share <= estimated.generated.share


def testReportFilterDoesNotChangeTheGeneratedShare() -> None:
    condition = conditions.readCondition('smeltery-and-clay')
    sites = replace(condition, report_filters=())
    assert odds.estimateOdds(APP_DATA, condition).generated == odds.estimateOdds(APP_DATA, sites).generated


def testEachItemOfThePageHasCounts() -> None:
    assert all(APP_DATA.item_rates.findItem(items) is not None for items in item_rates.readPageItems())


@pytest.mark.parametrize('radius_chunks', [10, 60])
def testMoreItemsOfAListAreLessLikely(radius_chunks: int) -> None:
    shares = [estimateList(PLATE_AND_COMMON_ITEMS, minimum, radius_chunks).share for minimum in range(1, 5)]
    assert shares == sorted(shares, reverse=True)
    assert 0 < shares[-1] < shares[0] < 1


@pytest.mark.parametrize('radius_chunks', [5, 20, 60])
def testListOfOneItemHasTheOddsOfTheItem(radius_chunks: int) -> None:
    share = estimateList(PLATE_AND_COMMON_ITEMS[:1], 1, radius_chunks).share
    assert share == pytest.approx(estimateItem(1, radius_chunks, one_chest=False).share, rel=0.02)


def testListWithAnUnknownItemHasNoOdds() -> None:
    unknown = WantedItem('Unknown', (ItemKey('mod:unknown:0'),), 1)
    entry = StructureListFilter('list', Limit(LimitKind.AT_LEAST, 1, 1), (unknown,), 60)
    estimated = odds.estimateOdds(APP_DATA, Condition('test', SITE_FILTERS, (), (entry,)))
    assert estimated.labels_without_data == ('list',)


PLATE_AND_COMMON_ITEMS = tuple(
    WantedItem(key, (ItemKey(key),), 1)
    for key in ('TConstruct:heavyPlate:15', 'minecraft:diamond:0', 'minecraft:book:0', 'minecraft:bread:0')
)


def estimateList(wanted_items: tuple[WantedItem, ...], minimum: int, radius_chunks: int) -> PassRate:
    entry = StructureListFilter('list', Limit(LimitKind.AT_LEAST, minimum, minimum), wanted_items, radius_chunks)
    return odds.estimateOdds(APP_DATA, Condition('test', (), (), (entry,))).match


def estimateItem(minimum: int, radius_chunks: int, one_chest: bool) -> PassRate:
    PLATE = (ItemKey('TConstruct:heavyPlate:15'),)
    entry = StructureChestFilter('a', Limit(LimitKind.AT_LEAST, minimum, minimum), PLATE, radius_chunks, one_chest)
    return odds.estimateOdds(APP_DATA, Condition('test', (), (), (entry,))).match


def limitTo(entry: PrefilterFilter, blocks: int) -> PrefilterFilter:
    return replace(entry, limit=replace(entry.limit, value=blocks, near_miss_value=blocks))
