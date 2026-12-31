"""Hypothesis strategies for conditions and prefilter rows."""

from __future__ import annotations

import string
from typing import Any

from hypothesis import strategies as st

from nhseed.corpus import WATER_RADIUS_CHUNKS
from nhseed.vocabulary import (
    BiomePairFilter,
    ChestItemFilter,
    ClayFilter,
    Condition,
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


PIECES = ('ComponentSmeltery', 'PlainsWeaponsmith1', 'JungleWeaponSmithy', 'House2')
DRY_BIOMES = frozenset({2, 3})

labels = st.text(max_size=10)
maximums = st.lists(st.integers(1, 500), min_size=2, max_size=2).map(
    lambda ends: Limit(LimitKind.AT_MOST, min(ends), max(ends)),
)
minimums = st.lists(st.integers(1, 20_000), min_size=2, max_size=2).map(
    lambda ends: Limit(LimitKind.AT_LEAST, max(ends), min(ends)),
)
radii = st.integers(0, 8)
item_names = st.text(string.ascii_letters + ' ', min_size=1, max_size=10)

items = st.just((ItemKey('minecraft:diamond:0'),))
loot_tables = st.builds(
    LootTable,
    st.dictionaries(item_names, st.floats(0.001, 1000), min_size=1, max_size=3),
    st.dictionaries(item_names, st.integers(1, 64), max_size=3),
)

prefilter_filters: st.SearchStrategy[PrefilterFilter] = st.one_of(
    st.builds(
        VillagePieceFilter,
        labels,
        maximums,
        st.lists(st.sampled_from(PIECES), min_size=1, max_size=3, unique=True).map(tuple),
    ),
    st.builds(EnchantingTableFilter, labels, maximums),
    st.builds(CovenCircleFilter, labels, maximums, st.booleans()),
    st.builds(WaterFilter, labels, minimums, st.integers(0, WATER_RADIUS_CHUNKS)),
    st.builds(BiomePairFilter, labels, maximums, st.integers(0, 3)),
)
report_filters: st.SearchStrategy[ReportFilter] = st.one_of(
    st.builds(ClayFilter, labels, minimums, radii),
    st.builds(OreVeinFilter, labels, maximums, st.just(('ore.mix.redstone', 'ore.mix.gold'))),
    st.builds(ChestItemFilter, labels, minimums, items, radii),
    st.builds(LootValueFilter, labels, minimums, loot_tables, radii),
)
wanted_items = st.lists(st.builds(WantedItem, item_names, items, st.integers(1, 64)), min_size=3, max_size=5).map(tuple)
list_limits = st.sampled_from([Limit(LimitKind.AT_LEAST, 3, 2), Limit(LimitKind.AT_LEAST, 1, 1)])
chest_filters = st.one_of(
    st.builds(StructureChestFilter, labels, minimums, items, st.integers(0, 60), st.booleans()),
    st.builds(StructureListFilter, labels, list_limits, wanted_items, st.integers(0, 60)),
)
conditions_with_prefilter = st.builds(
    Condition,
    name=st.from_regex(r'[a-z0-9-]{1,20}', fullmatch=True),
    prefilter_filters=st.lists(prefilter_filters, min_size=1, max_size=4).map(tuple),
    report_filters=st.lists(report_filters, max_size=3).map(tuple),
    chest_filters=st.lists(chest_filters, max_size=2).map(tuple),
    loot_ranking=st.none() | st.builds(LootRanking, loot_tables, st.integers(0, 60)),
)

offsets = st.integers(-600, 600)


@st.composite
def prefilterRows(draw: st.DrawFn) -> dict[str, Any]:
    spawn_x, spawn_z = draw(offsets), draw(offsets)
    pieces = draw(st.lists(st.tuples(st.sampled_from(PIECES), offsets, offsets, st.booleans()), max_size=5))
    boxes = [(f'{name}@{x},64,{z}..{x + 5},70,{z + 7}', is_vetoed) for name, x, z, is_vetoed in pieces]
    tables = draw(st.lists(st.tuples(offsets, st.integers(10, 60), offsets), max_size=3))
    circles = draw(st.lists(st.tuples(st.integers(0, 4), offsets, offsets), max_size=3))
    square_corners = st.lists(st.integers(-40, 40), min_size=2, max_size=2)
    pair = {'pd': draw(square_corners), 'ph': draw(square_corners), 'pg': draw(st.integers(0, 4)), 'ps': 5}
    return {
        'seed': draw(st.integers(-(2**63), 2**63 - 1)),
        'spawn': [spawn_x, 64, spawn_z],
        'village_starts': [
            {
                'c': [0, 0],
                'pieces': f'{len(boxes)} pieces: ' + '; '.join(box for box, _ in boxes),
                'water_veto': [box for box, is_vetoed in boxes if is_vetoed],
            },
        ],
        'dungeons': [{'trigger': [0, 0], 'enchant_tables': [list(table)]} for table in tables],
        'witchery_cells': [
            {'winner': 'WorldHandlerCoven', 'biome': biome, 'chests': [{'pos': [x, 70, z]}]} for biome, x, z in circles
        ],
        'biomeregion': draw(st.sampled_from([{}, pair])),
        'terrain': [
            [(spawn_x >> 4) + offset, (spawn_z >> 4) - offset, draw(st.integers(0, 256))] for offset in range(9)
        ],
    }
