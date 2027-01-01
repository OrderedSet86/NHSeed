"""Parse and format condition files.

    {
      "name": "smeltery-and-clay",
      "filters": [
        {
          "measure": "village_piece",
          "label": "smeltery",
          "pieces": ["ComponentSmeltery"],
          "limit_blocks": 200,
          "near_miss_blocks": 250
        },
        {"measure": "enchanting_table", "label": "enchanting table", "limit_blocks": 200},
        {"measure": "coven_circle", "label": "coven circle", "dry_biome": true, "limit_blocks": 500},
        {"measure": "water_columns", "label": "water", "radius_chunks": 4, "minimum": 32},
        {"measure": "biome_pair", "label": "dry beside humid", "max_gap_chunks": 0, "limit_blocks": 200},
        {
          "measure": "structure_chest_item",
          "label": "2 plates in one chest",
          "items": ["TConstruct:heavyPlate:15"],
          "one_chest": true,
          "radius_chunks": 60,
          "minimum": 2
        },
        {
          "measure": "structure_chest_list",
          "label": "1 of 2 items",
          "wanted_items": [
            {"name": "Diamond", "items": ["minecraft:diamond:0"], "minimum": 5},
            {"name": "Obzinite Large Plate", "items": ["TConstruct:heavyPlate:15"], "minimum": 2}
          ],
          "radius_chunks": 60,
          "minimum": 1
        },
        {"measure": "clay_blocks", "label": "clay", "radius_chunks": 8, "minimum": 2000, "near_miss_minimum": 1500},
        {"measure": "ore_vein", "label": "redstone vein", "mixes": ["ore.mix.redstone"], "limit_blocks": 100},
        {
          "measure": "chest_item",
          "label": "steel ingots",
          "items": ["gregtech:gt.metaitem.01:11305"],
          "radius_chunks": 8,
          "minimum": 10
        },
        {
          "measure": "loot_value",
          "label": "loot",
          "item_values": {"Steel Ingot": 5, "Diamond": 20},
          "item_caps": {"Steel Ingot": 64},
          "radius_chunks": 8,
          "minimum": 100
        }
      ],
      "rank_by_loot": {"item_values": "meowgate", "radius_chunks": 60},
      "allowed_misses": 1
    }

A limit is hard when the filter doesn't have `near_miss_blocks` or `near_miss_minimum`. These fields are optional:

    near_miss_blocks, near_miss_minimum, item_caps, dry_biome, max_gap_chunks, one_chest, rank_by_loot,
    allowed_misses

A match can fail `allowed_misses` of the filters. When misses are allowed, each site of each seed is measured, so a seed
of the `stargate` preset takes about 10 times as long.

`pieces` has the class names of village pieces, and `mixes` has the names of GregTech ore mixes. One of the pieces or
mixes is enough. `item_values` is a mapping, or the name of a file in `value_tables/`.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import TypeVar

from nhseed.vocabulary import (
    BiomePairFilter,
    ChestItemFilter,
    ChestStageFilter,
    ClayFilter,
    Condition,
    ConditionError,
    CovenCircleFilter,
    EnchantingTableFilter,
    ItemKey,
    Limit,
    LimitKind,
    LootRanking,
    LootTable,
    LootValueFilter,
    OreVeinFilter,
    PrefilterFilter,
    ReportFilter,
    StructureChestFilter,
    StructureListFilter,
    VillagePieceFilter,
    WantedItem,
    WaterFilter,
)


PRESETS_DIR = Path(__file__).with_name('presets')

_VALUE_TABLES_DIR = Path(__file__).with_name('value_tables')
# the chest stage takes about 2 s per seed at this radius
_MAX_STRUCTURE_CHUNKS = 60

_T = TypeVar('_T')
_Filter = PrefilterFilter | ChestStageFilter | ReportFilter
_FilterT = TypeVar('_FilterT', bound=_Filter)


def readCondition(preset_or_path: str) -> Condition:
    """
    Raises:
        ConditionError: the preset or the file doesn't exist, or the file isn't a condition.
    """
    preset_path = PRESETS_DIR / f'{preset_or_path}.json'
    condition_path = preset_path if preset_path.is_file() else Path(preset_or_path).expanduser()
    try:
        condition_text = condition_path.read_text(encoding='utf-8')
    except OSError as exc:
        presets = ', '.join(sorted(path.stem for path in PRESETS_DIR.glob('*.json')))
        raise ConditionError(f'could not read the condition: {exc}. The presets are {presets}') from exc
    return parseCondition(condition_text)


def parseCondition(condition_text: str) -> Condition:
    """
    Raises:
        ConditionError: the text isn't a condition.
    """
    try:
        raw_condition = json.loads(condition_text)
    except json.JSONDecodeError as exc:
        raise ConditionError(f'the condition is not JSON: {exc}') from exc

    name = _readField(raw_condition, 'name', str)
    # the name is part of the name of the search folder
    if not re.fullmatch(r'[\w-]+', name):
        raise ConditionError(f'bad name {name!r} (expected letters, digits, "_", and "-", such as "blacksmith-300")')
    raw_filters = _readField(raw_condition, 'filters', list)
    if not raw_filters:
        raise ConditionError('"filters" is empty. A condition needs at least one filter')

    filters = [_parseFilter(raw_filter) for raw_filter in raw_filters]
    allowed_misses = _readField(raw_condition, 'allowed_misses', int, default=0)
    if not 0 <= allowed_misses < len(filters):
        raise ConditionError(f'bad allowed_misses {allowed_misses} (expected a number from 0 to {len(filters) - 1})')
    return Condition(
        name=name,
        prefilter_filters=tuple(entry for entry in filters if isinstance(entry, PrefilterFilter)),
        report_filters=tuple(entry for entry in filters if isinstance(entry, ReportFilter)),
        chest_filters=tuple(entry for entry in filters if isinstance(entry, ChestStageFilter)),
        loot_ranking=_parseLootRanking(raw_condition['rank_by_loot']) if 'rank_by_loot' in raw_condition else None,
        allowed_misses=allowed_misses,
    )


def formatCondition(condition: Condition) -> str:
    raw_condition: dict[str, object] = {
        'name': condition.name,
        'filters': [_formatFilter(entry) for entry in listFilters(condition)],
    }
    ranking = condition.loot_ranking
    if ranking is not None:
        raw_condition['rank_by_loot'] = {**_formatLootTable(ranking.table), 'radius_chunks': ranking.radius_chunks}
    if condition.allowed_misses:
        raw_condition['allowed_misses'] = condition.allowed_misses
    return json.dumps(raw_condition, indent=2, ensure_ascii=False) + '\n'


def listFilters(condition: Condition) -> tuple[_Filter, ...]:
    return condition.prefilter_filters + condition.chest_filters + condition.report_filters


def widenLimits(filters: Iterable[_FilterT]) -> list[_FilterT]:
    return [replace(entry, limit=replace(entry.limit, value=entry.limit.near_miss_value)) for entry in filters]


def listSiteMeasures(condition: Condition) -> frozenset[object]:
    return frozenset(_formatFilter(entry)['measure'] for entry in condition.prefilter_filters)


def _formatFilter(entry: _Filter) -> dict[str, object]:
    common = {'label': entry.label, **_formatLimit(entry.limit)}
    match entry:
        case VillagePieceFilter():
            return {'measure': 'village_piece', **common, 'pieces': entry.pieces}
        case EnchantingTableFilter():
            return {'measure': 'enchanting_table', **common}
        case CovenCircleFilter():
            return {'measure': 'coven_circle', **common, 'dry_biome': entry.dry_biome}
        case WaterFilter():
            return {'measure': 'water_columns', **common, 'radius_chunks': entry.radius_chunks}
        case BiomePairFilter():
            return {'measure': 'biome_pair', **common, 'max_gap_chunks': entry.max_gap_chunks}
        case StructureChestFilter():
            return {
                'measure': 'structure_chest_item',
                **common,
                'items': entry.items,
                'one_chest': entry.one_chest,
                'radius_chunks': entry.radius_chunks,
            }
        case StructureListFilter():
            return {
                'measure': 'structure_chest_list',
                **common,
                'wanted_items': [
                    {'name': wanted.name, 'items': wanted.items, 'minimum': wanted.minimum}
                    for wanted in entry.wanted_items
                ],
                'radius_chunks': entry.radius_chunks,
            }
        case ClayFilter():
            return {'measure': 'clay_blocks', **common, 'radius_chunks': entry.radius_chunks}
        case OreVeinFilter():
            return {'measure': 'ore_vein', **common, 'mixes': entry.mixes}
        case ChestItemFilter():
            return {'measure': 'chest_item', **common, 'items': entry.items, 'radius_chunks': entry.radius_chunks}
        case LootValueFilter():
            return {
                'measure': 'loot_value',
                **common,
                **_formatLootTable(entry.table),
                'radius_chunks': entry.radius_chunks,
            }


def _formatLootTable(table: LootTable) -> dict[str, object]:
    return {'item_values': dict(table.item_values), 'item_caps': dict(table.item_caps)}


def _formatLimit(limit: Limit) -> dict[str, object]:
    match limit.kind:
        case LimitKind.AT_MOST:
            return {'limit_blocks': limit.value, 'near_miss_blocks': limit.near_miss_value}
        case LimitKind.AT_LEAST:
            return {'minimum': limit.value, 'near_miss_minimum': limit.near_miss_value}


def _parseFilter(raw_filter: object) -> _Filter:
    # the game generates the 25 x 25 chunks around the spawn point before the first server tick. Hodgepodge changes the
    # generation of later chunks.
    MAX_REPORT_CHUNKS = 11
    label = _readField(raw_filter, 'label', str)
    match _readField(raw_filter, 'measure', str):
        case 'village_piece':
            pieces = _parseNames(raw_filter, 'pieces', r'\w+', 'PlainsWeaponsmith1')
            return VillagePieceFilter(label, _parseMaximum(raw_filter), pieces)
        case 'enchanting_table':
            return EnchantingTableFilter(label, _parseMaximum(raw_filter))
        case 'coven_circle':
            dry_biome = _readField(raw_filter, 'dry_biome', bool, default=False)
            return CovenCircleFilter(label, _parseMaximum(raw_filter), dry_biome)
        case 'water_columns':
            return WaterFilter(label, _parseMinimum(raw_filter), _parseRadius(raw_filter, MAX_REPORT_CHUNKS))
        case 'biome_pair':
            max_gap_chunks = _readField(raw_filter, 'max_gap_chunks', int, default=0)
            if max_gap_chunks < 0:
                raise ConditionError(f'bad max_gap_chunks {max_gap_chunks} (expected 0 for touching squares, or more)')
            return BiomePairFilter(label, _parseMaximum(raw_filter), max_gap_chunks)
        case 'structure_chest_item':
            return StructureChestFilter(
                label,
                _parseMinimum(raw_filter),
                _parseItems(raw_filter),
                _parseRadius(raw_filter, _MAX_STRUCTURE_CHUNKS),
                one_chest=_readField(raw_filter, 'one_chest', bool, default=False),
            )
        case 'structure_chest_list':
            radius_chunks = _parseRadius(raw_filter, _MAX_STRUCTURE_CHUNKS)
            return _parseItemList(label, raw_filter, radius_chunks)
        case 'clay_blocks':
            return ClayFilter(label, _parseMinimum(raw_filter), _parseRadius(raw_filter, MAX_REPORT_CHUNKS))
        case 'ore_vein':
            mixes = _parseNames(raw_filter, 'mixes', r'[\w.]+', 'ore.mix.redstone')
            return OreVeinFilter(label, _parseMaximum(raw_filter), mixes)
        case 'chest_item':
            radius_chunks = _parseRadius(raw_filter, MAX_REPORT_CHUNKS)
            return ChestItemFilter(label, _parseMinimum(raw_filter), _parseItems(raw_filter), radius_chunks)
        case 'loot_value':
            radius_chunks = _parseRadius(raw_filter, MAX_REPORT_CHUNKS)
            return LootValueFilter(label, _parseMinimum(raw_filter), _parseLootTable(raw_filter), radius_chunks)
        case measure:
            raise ConditionError(f'unknown measure {measure!r} (expected a measure such as "village_piece")')


def _parseItemList(label: str, raw_filter: object, radius_chunks: int) -> StructureListFilter:
    wanted_items = tuple(
        WantedItem(_readField(raw_item, 'name', str), _parseItems(raw_item), _parseMinimum(raw_item).value)
        for raw_item in _readField(raw_filter, 'wanted_items', list)
    )
    limit = _parseMinimum(raw_filter)
    if limit.value > len(wanted_items):
        raise ConditionError(
            f'bad minimum {limit.value} for {len(wanted_items)} wanted items (expected at most the count of the items)',
        )
    return StructureListFilter(label, limit, wanted_items, radius_chunks)


def _parseLootRanking(raw_ranking: object) -> LootRanking:
    return LootRanking(_parseLootTable(raw_ranking), _parseRadius(raw_ranking, _MAX_STRUCTURE_CHUNKS))


def readLootTable(table_name: str) -> LootTable:
    return _parseLootTable({'item_values': table_name})


def _parseLootTable(raw_record: object) -> LootTable:
    if isinstance(raw_record, dict) and isinstance(raw_record.get('item_values'), str):
        table_name = raw_record['item_values']
        table_paths = {path.stem: path for path in _VALUE_TABLES_DIR.glob('*.json')}
        if table_name not in table_paths:
            raise ConditionError(f'unknown value table {table_name!r} (expected one of {", ".join(table_paths)})')
        raw_record = json.loads(table_paths[table_name].read_text(encoding='utf-8'))
    item_caps = _parseItemNumbers(raw_record, 'item_caps', default={})
    return LootTable(_parseItemNumbers(raw_record, 'item_values'), {name: int(cap) for name, cap in item_caps.items()})


def _parseItems(raw_filter: object) -> tuple[ItemKey, ...]:
    names = _parseNames(raw_filter, 'items', r'[^:]+:.+:\d+', 'minecraft:diamond:0')
    return tuple(ItemKey(name) for name in names)


def _parseMaximum(raw_filter: object) -> Limit:
    value = _readField(raw_filter, 'limit_blocks', int)
    near_miss_value = _readField(raw_filter, 'near_miss_blocks', int, default=value)
    if not 0 < value <= near_miss_value:
        raise ConditionError(
            f'bad limit_blocks {value} with near_miss_blocks {near_miss_value} (expected positive numbers such as '
            '200 and 250)',
        )
    return Limit(LimitKind.AT_MOST, value, near_miss_value)


def _parseMinimum(raw_filter: object) -> Limit:
    value = _readField(raw_filter, 'minimum', int)
    near_miss_value = _readField(raw_filter, 'near_miss_minimum', int, default=value)
    if not 0 < near_miss_value <= value:
        raise ConditionError(
            f'bad minimum {value} with near_miss_minimum {near_miss_value} (expected positive numbers such as '
            '2000 and 1500)',
        )
    return Limit(LimitKind.AT_LEAST, value, near_miss_value)


def _parseRadius(raw_record: object, max_radius_chunks: int) -> int:
    radius_chunks = _readField(raw_record, 'radius_chunks', int)
    if not 0 <= radius_chunks <= max_radius_chunks:
        raise ConditionError(f'bad radius_chunks {radius_chunks} (expected 0 to {max_radius_chunks})')
    return radius_chunks


def _parseNames(
    raw_filter: object,
    key: str,
    pattern: str,
    example: str,
) -> tuple[str, ...]:
    names = _readField(raw_filter, key, list)
    if not names or not all(isinstance(name, str) and re.fullmatch(pattern, name) for name in names):
        raise ConditionError(f'bad {key} {names!r} (expected names such as ["{example}"])')
    return tuple(names)


def _parseItemNumbers(
    raw_filter: object,
    key: str,
    default: Mapping[str, float] | None = None,
) -> Mapping[str, float]:
    numbers = _readField(raw_filter, key, dict, default=None if default is None else dict(default))
    if (default is None and not numbers) or not all(
        isinstance(number, int | float) and number > 0 for number in numbers.values()
    ):
        raise ConditionError(f'bad {key} {numbers!r} (expected positive numbers such as {{"Steel Ingot": 5}})')
    return numbers


def _readField(
    raw_record: object,
    key: str,
    expected_type: type[_T],
    *,
    default: _T | None = None,
) -> _T:
    value = raw_record.get(key, default) if isinstance(raw_record, dict) else None
    # bool is a subclass of int
    if not isinstance(value, expected_type) or (isinstance(value, bool) and expected_type is not bool):
        raise ConditionError(f'bad or missing field "{key}" in {raw_record!r} (expected {expected_type.__name__})')
    return value
