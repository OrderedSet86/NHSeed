"""Test condition files."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from generated_searches import conditions_with_prefilter
from hypothesis import given

from nhseed import conditions
from nhseed.vocabulary import Condition, ConditionError, Limit, LimitKind


PIECE_FILTER = {'measure': 'village_piece', 'label': 'a', 'pieces': ['House2'], 'limit_blocks': 200}
CHEST_FILTER = {
    'measure': 'structure_chest_item',
    'label': 'a',
    'items': ['minecraft:diamond:0'],
    'radius_chunks': 60,
    'minimum': 1,
}
CLAY_FILTER = {'measure': 'clay_blocks', 'label': 'a', 'radius_chunks': 8, 'minimum': 2000}


LIST_FILTER = {
    'measure': 'structure_chest_list',
    'label': 'list',
    'wanted_items': [{'name': 'Diamond', 'items': ['minecraft:diamond:0'], 'minimum': 5}],
    'radius_chunks': 60,
    'minimum': 1,
}


@given(conditions_with_prefilter)
def testConditionRoundTripsThroughItsFile(condition: Condition) -> None:
    for allowed_misses in range(len(conditions.listFilters(condition))):
        loose = replace(condition, allowed_misses=allowed_misses)
        assert conditions.parseCondition(conditions.formatCondition(loose)) == loose


@pytest.mark.parametrize('preset_path', sorted(conditions.PRESETS_DIR.glob('*.json')), ids=lambda path: path.stem)
def testPresetHasTheNameOfItsFile(preset_path: Path) -> None:
    assert conditions.readCondition(preset_path.stem).name == preset_path.stem


def testSampleOfTheDocstringIsACondition() -> None:
    assert conditions.__doc__ is not None
    sample = conditions.__doc__[conditions.__doc__.index('{') : conditions.__doc__.index('A limit is hard')]
    condition = conditions.parseCondition(sample)
    assert len(conditions.listFilters(condition)) == 11
    assert condition.loot_ranking is not None


def testLimitWithoutANearMissValueIsHard() -> None:
    piece_entry, clay_entry = conditions.listFilters(parseFilters(PIECE_FILTER, CLAY_FILTER))
    assert piece_entry.limit == Limit(LimitKind.AT_MOST, 200, 200)
    assert clay_entry.limit == Limit(LimitKind.AT_LEAST, 2000, 2000)


@pytest.mark.parametrize(
    'raw_filter',
    [
        {**PIECE_FILTER, 'measure': 'unknown'},
        {**PIECE_FILTER, 'pieces': ['House2,1']},
        {**PIECE_FILTER, 'pieces': []},
        {**PIECE_FILTER, 'limit_blocks': 0},
        {**PIECE_FILTER, 'limit_blocks': True},
        {**PIECE_FILTER, 'near_miss_blocks': 199},
        {**CLAY_FILTER, 'near_miss_minimum': 2001},
        {**CLAY_FILTER, 'radius_chunks': 12},
        {'measure': 'coven_circle', 'label': 'a', 'limit_blocks': 200, 'dry_biome': 1},
        {'measure': 'chest_item', 'label': 'a', 'items': ['diamond'], 'radius_chunks': 8, 'minimum': 1},
        {**CHEST_FILTER, 'radius_chunks': 61},
        {**CHEST_FILTER, 'one_chest': 1},
        {**LIST_FILTER, 'wanted_items': []},
        {**LIST_FILTER, 'minimum': 2},
        {**LIST_FILTER, 'wanted_items': [{'name': 'Diamond', 'items': ['minecraft:diamond:0'], 'minimum': 0}]},
        {'measure': 'biome_pair', 'label': 'a', 'limit_blocks': 200, 'max_gap_chunks': -1},
        {'measure': 'loot_value', 'label': 'a', 'item_values': {}, 'radius_chunks': 8, 'minimum': 1},
        {'measure': 'loot_value', 'label': 'a', 'item_values': 'no-such-table', 'radius_chunks': 8, 'minimum': 1},
        {'measure': 'loot_value', 'label': 'a', 'item_values': {'Diamond': '5'}, 'radius_chunks': 8, 'minimum': 1},
    ],
)
def testInvalidFilterIsRejected(raw_filter: dict[str, Any]) -> None:
    with pytest.raises(ConditionError):
        parseFilters(raw_filter)


@pytest.mark.parametrize(
    'raw_condition',
    [
        [],
        {'name': 'a', 'filters': []},
        {'name': '../a', 'filters': [PIECE_FILTER]},
        {'name': 'a', 'filters': [PIECE_FILTER], 'rank_by_loot': {'item_values': 'meowgate'}},
        {'name': 'a', 'filters': [PIECE_FILTER], 'allowed_misses': 1},
        {'name': 'a', 'filters': [PIECE_FILTER], 'allowed_misses': -1},
    ],
)
def testInvalidConditionIsRejected(raw_condition: object) -> None:
    with pytest.raises(ConditionError):
        conditions.parseCondition(json.dumps(raw_condition))


def testUnknownPresetIsRejected() -> None:
    with pytest.raises(ConditionError, match='blacksmith-300'):
        conditions.readCondition('no-such-preset')


def parseFilters(*raw_filters: dict[str, Any]) -> Condition:
    return conditions.parseCondition(json.dumps({'name': 'a', 'filters': raw_filters}))
