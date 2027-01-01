"""Test prefilter options, and the values of the filters."""

from __future__ import annotations

import json
import math
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from generated_searches import DRY_BIOMES, conditions_with_prefilter, offsets, prefilterRows
from hypothesis import given
from hypothesis import strategies as st

from nhseed import conditions, measures, ranking
from nhseed.vocabulary import (
    BiomePairFilter,
    ChestItemFilter,
    ClayFilter,
    Condition,
    ConditionError,
    Finding,
    ItemCount,
    ItemKey,
    Limit,
    LimitKind,
    LootRanking,
    LootTable,
    LootValueFilter,
    OreVeinFilter,
    Place,
    Position,
    PrefilterStage,
    ReportFilter,
    Seed,
    SeedMatch,
    StructureChestFilter,
    StructureListFilter,
    VillagePieceFilter,
    WantedItem,
)


SPAWN_ONLY_MATCH = SeedMatch(Seed(1), Position(0, 0), ())
PLATE = ItemKey('TConstruct:heavyPlate:15')


def buildPlateChest(x: int, plate_count: int) -> dict[str, Any]:
    plate = {'id': 'TConstruct:heavyPlate', 'd': 15, 'n': plate_count, 'name': 'Alumite Large Plate'}
    return {'pos': [x, 20, 0], 'items': [plate]}


def buildPlatePlace(x: int, plate_count: int) -> Place:
    # the nominal height of a village chest isn't in the result
    return Place(Position(x, 0, 20 if x > 0 else None), plate_count, (ItemCount('Plate', plate_count),))


# from top to bottom, the chests are 3, 5, 2, and 7 chunks from the spawn chunk
CHEST_ROW = {
    'seed': 1,
    'spawn': [0, 64, 0],
    'village_starts': [{'c': [0, 0], 'chests': [{'piece': 'a', 'category': 'b', 'chest': buildPlateChest(-40, 2)}]}],
    'dungeons': [
        {'trigger': [5, 0], 'chests': [buildPlateChest(80, 2), buildPlateChest(35, 1)]},
        {'trigger': [7, 0], 'chests': [buildPlateChest(112, 2)]},
    ],
}


@given(conditions_with_prefilter, prefilterRows())
def testSeedInsideTheNearMissBandsPassesTheGates(condition: Condition, row: dict[str, Any]) -> None:
    match = measures.matchRow(condition, row, DRY_BIOMES)
    if match is None:
        return
    properties = measures.buildPrefilterProperties(condition, PrefilterStage.SITES)
    gate_names = ('enchant', 'witcherycircle', 'water')
    gates = {name: properties.get(f'probe.prefilter.gate.{name}') for name in gate_names}
    spawn = match.spawn
    tables = [dungeon['enchant_tables'][0] for dungeon in row['dungeons']]
    circles = [cell['chests'][0]['pos'] for cell in row['witchery_cells']]
    for gate, sites in ((gates['enchant'], tables), (gates['witcherycircle'], circles)):
        assert gate is None or min(math.hypot(x - spawn.x, z - spawn.z) for x, _, z in sites) <= int(gate)
    assert gates['water'] is None or sum(chunk[2] for chunk in row['terrain']) >= int(gates['water'])


@given(conditions_with_prefilter, prefilterRows())
def testEachFindingIsInsideItsNearMissBand(condition: Condition, row: dict[str, Any]) -> None:
    match = measures.matchRow(condition, row, DRY_BIOMES)
    if match is not None:
        assert all(
            ranking.insideNearMissBand(entry.limit, finding.value)
            for entry, finding in zip(condition.prefilter_filters, match.findings, strict=True)
        )


@given(st.lists(st.integers(1, 5000), min_size=1, max_size=4))
def testVillageGateAndScanCoverTheReachOfAPiece(limits: list[int]) -> None:
    filters = [buildPieceFilter(limit, 'PlainsWeaponsmith1') for limit in limits]
    properties = measures.buildPrefilterProperties(Condition('test', tuple(filters), ()), PrefilterStage.SITES)
    _, gate_blocks = properties['probe.prefilter.gate.villagepiece'].split(',')
    assert int(gate_blocks) == min(limits) + measures.PIECE_REACH_BLOCKS
    assert int(properties['probe.prefilter.radius']) * 16 >= max(limits) + measures.PIECE_REACH_BLOCKS


def testSearchWithAllowedMissesHasTheScansWithoutTheGates() -> None:
    condition = conditions.readCondition('stargate')
    gated = measures.buildPrefilterProperties(condition, PrefilterStage.SITES)
    ungated = measures.buildPrefilterProperties(replace(condition, allowed_misses=1), PrefilterStage.SITES)
    assert {name for name in gated if name not in ungated} == {
        f'probe.prefilter.gate.{name}' for name in ('villagepiece', 'witcherycircle', 'enchant')
    }
    assert ungated == {name: value for name, value in gated.items() if name in ungated}


def testGateTextIsTheLongestSharedText() -> None:
    entry = buildPieceFilter(300, 'PlainsWeaponsmith1', 'JungleWeaponSmithy', 'TaigaWeaponsmith2')
    properties = measures.buildPrefilterProperties(Condition('test', (entry,), ()), PrefilterStage.SITES)
    assert properties['probe.prefilter.gate.villagepiece'].startswith('Weapon,')


@given(offsets, offsets, st.integers(1, 1000))
def testPieceMatchesWhenItsCentreIsInsideTheLimit(x: int, z: int, limit_blocks: int) -> None:
    condition = Condition('test', (buildPieceFilter(limit_blocks, 'House2'),), ())
    match = measures.matchRow(condition, buildPieceRow(f'House2@{x},64,{z}..{x},70,{z}'), frozenset())
    assert (match is not None) == (math.hypot(x, z) <= limit_blocks)


def testBuildingWithALongerNameDoesNotCount() -> None:
    condition = Condition('test', (buildPieceFilter(300, 'House2'),), ())
    row = buildPieceRow('PlainsSmallHouse2@10,64,10..10,70,10')
    assert measures.matchRow(condition, row, frozenset()) is None


@pytest.mark.parametrize(
    ('spawn', 'gap_chunks', 'expected_blocks'),
    [
        # inside the dry square, and 16 blocks west of the humid square
        ([64, 64, 40], 0, 16),
        ([64, 64, 40], 1, None),
        # 30 blocks west and 40 blocks north of the dry square, so 110 blocks west of the humid square
        ([-30, 64, -40], 0, math.hypot(110, 40)),
    ],
)
def testBiomePairMeasuresToTheFartherSquare(
    spawn: list[int],
    gap_chunks: int,
    expected_blocks: float | None,
) -> None:
    pair = {'pd': [0, 0], 'ph': [5, 0], 'pg': gap_chunks, 'ps': 5}
    entry = BiomePairFilter('pair', Limit(LimitKind.AT_MOST, 200, 200), 0)
    finding = measures.measureRow(entry, {'spawn': spawn, 'biomeregion': pair}, frozenset())
    assert (finding and (finding.value, finding.position)) == (
        None if expected_blocks is None else (expected_blocks, Position(80, 40))
    )


@pytest.mark.parametrize(
    ('one_chest', 'expected'),
    [
        # the nominal height of a village chest isn't in the result
        (True, Finding(2, Position(-40, 0))),
        (
            False,
            Finding(
                5,
                None,
                (Place(Position(-40, 0), 2), Place(Position(80, 0, 20), 2), Place(Position(35, 0, 20), 1)),
            ),
        ),
    ],
)
def testStructureChestCountsItemsInsideTheRadius(one_chest: bool, expected: Finding) -> None:
    entry = StructureChestFilter('plates', Limit(LimitKind.AT_LEAST, 2, 2), (PLATE,), 5, one_chest)
    match = measures.matchChests(Condition('test', (), (), (entry,)), SPAWN_ONLY_MATCH, CHEST_ROW)
    assert match is not None
    assert match.findings == (expected,)


@pytest.mark.parametrize(
    ('minimum', 'expected'),
    [
        (2, Finding(1, None, (buildPlatePlace(-40, 2),), ('Diamond',))),
        # the chest with 1 plate isn't needed for 4 plates
        (4, Finding(1, None, (buildPlatePlace(-40, 2), buildPlatePlace(80, 2)), ('Diamond',))),
        (6, None),
    ],
)
def testItemListHasTheChestsThatAreNeeded(minimum: int, expected: Finding | None) -> None:
    wanted_items = (WantedItem('Plate', (PLATE,), minimum), WantedItem('Diamond', (ItemKey('minecraft:diamond:0'),), 1))
    entry = StructureListFilter('list', Limit(LimitKind.AT_LEAST, 1, 1), wanted_items, 5)
    match = measures.matchChests(Condition('test', (), (), (entry,)), SPAWN_ONLY_MATCH, CHEST_ROW)
    assert (match and match.findings) == (expected and (expected,))


def testChestInAPieceThatRwg2DoesNotBuildDoesNotCount() -> None:
    village = {
        'chests': [{'piece': 'a', 'category': 'b', 'chest': buildPlateChest(x, 2)} for x in (-40, -20)],
        'water_veto': ['ComponentWorkshop@-45,64,-5..-35,70,5'],
    }
    entry = StructureChestFilter('plates', Limit(LimitKind.AT_LEAST, 1, 1), (PLATE,), 60, one_chest=False)
    row = {'seed': 1, 'spawn': [0, 64, 0], 'village_starts': [village], 'dungeons': []}
    match = measures.matchChests(Condition('test', (), (), (entry,)), SPAWN_ONLY_MATCH, row)
    assert match is not None
    assert match.findings == (Finding(2, None, (Place(Position(-20, 0), 2),)),)


def testSeedWithoutThePlatesInOneChestFails() -> None:
    entry = StructureChestFilter('plates', Limit(LimitKind.AT_LEAST, 3, 3), (PLATE,), 60, one_chest=True)
    assert measures.matchChests(Condition('test', (), (), (entry,)), SPAWN_ONLY_MATCH, CHEST_ROW) is None


@pytest.mark.parametrize(('radius_chunks', 'expected_value'), [(1, 0), (3, 300), (6, 400)])
def testLootValueCountsCappedItemsInsideTheRadius(radius_chunks: int, expected_value: float) -> None:
    ranking_by_loot = LootRanking(LootTable({'Alumite Large Plate': 100}, {'alumite large plate': 4}), radius_chunks)
    condition = Condition('test', (), (), loot_ranking=ranking_by_loot)
    match = measures.matchChests(condition, SPAWN_ONLY_MATCH, CHEST_ROW)
    assert match is not None
    assert match.loot_value == expected_value


@given(st.integers(0, 60), st.integers(0, 60))
def testChestScanCoversEachRadius(filter_radius: int, loot_radius: int) -> None:
    entry = StructureChestFilter('plates', Limit(LimitKind.AT_LEAST, 1, 1), (PLATE,), filter_radius, one_chest=False)
    condition = Condition('test', (), (), (entry,), LootRanking(LootTable({'a': 1}, {}), loot_radius))
    properties = measures.buildPrefilterProperties(condition, PrefilterStage.CHESTS)
    assert int(properties['probe.prefilter.dungeon']) > max(filter_radius, loot_radius)
    spawn_reach_chunks = measures.SPAWN_REACH_BLOCKS // 16
    assert int(properties['probe.prefilter.radius']) > max(filter_radius, loot_radius) + spawn_reach_chunks


def testReportFiltersMeasureTheReport(tmp_path: Path) -> None:
    ingots = {'id': 'gregtech:gt.metaitem.01', 'd': 11305, 'n': 7, 'name': 'Steel Ingot'}
    diamonds = {'id': 'minecraft:diamond', 'd': 0, 'n': 2, 'name': '§bDiamond'}
    near_chunk = {'clay': 30, 'water': 0, 'chests': [{'pos': [20, 60, 20], 'type': 'a', 'items': [ingots, diamonds]}]}
    far_chunk = {'clay': 500, 'water': 0, 'chests': [{'pos': [80, 60, 0], 'type': 'a', 'items': [diamonds]}]}
    placement = {'veinMinY': 30, 'veinWestX': -50, 'veinEastX': -10, 'veinNorthZ': 20, 'veinSouthZ': 60}
    veins = [
        {'layer': 'ore.mix.redstone', 'placement': placement},
        {'layer': 'ore.mix.gold', 'placement': {name: 0 for name in placement}},
        {'layer': 'NoOresInVein'},
    ]
    report_path = tmp_path / 'seed-1.json'
    report = {'seed': 1, 'search': {'spawn': [0, 64, 0], 'chunks': {'1,1': near_chunk, '5,0': far_chunk}}}
    report_path.write_text(json.dumps(report))
    (tmp_path / 'seed-1.json.veincache.json').write_text(json.dumps(veins))

    count = Limit(LimitKind.AT_LEAST, 1, 1)
    condition = Condition(
        'test',
        (),
        (
            ClayFilter('clay', count, 4),
            ClayFilter('clay', count, 5),
            ChestItemFilter(
                'items',
                count,
                (ItemKey('gregtech:gt.metaitem.01:11305'), ItemKey('minecraft:diamond:0')),
                4,
            ),
            LootValueFilter('loot', count, LootTable({'steel ingot': 1.5, 'Diamond': 20}, {'Steel Ingot': 4}), 4),
            OreVeinFilter('redstone', Limit(LimitKind.AT_MOST, 50, 50), ('ore.mix.redstone',)),
        ),
    )
    match = measures.matchReport(condition, SPAWN_ONLY_MATCH, report_path)
    assert match is not None
    assert [finding.value for finding in match.findings] == [30, 530, 9, 46, 50]
    assert match.findings[-1] == Finding(50, Position(-30, 40, 30))
    assert match.findings[2].places == (Place(Position(20, 20, 60), 9),)


@pytest.mark.parametrize(
    'entry',
    [
        ClayFilter('clay', Limit(LimitKind.AT_LEAST, 1, 1), 9),
        OreVeinFilter('vein', Limit(LimitKind.AT_MOST, 100, 129), ('ore.mix.gold',)),
    ],
)
def testFilterBeyondTheReportIsRejected(entry: ReportFilter) -> None:
    with pytest.raises(ConditionError, match='--radius'):
        measures.checkReportRadius(Condition('test', (), (entry,)), 8)


@pytest.mark.parametrize('preset_path', sorted(conditions.PRESETS_DIR.glob('*.json')), ids=lambda path: path.stem)
def testPresetFitsTheDefaultReport(preset_path: Path) -> None:
    measures.checkReportRadius(conditions.readCondition(preset_path.stem), 8)


def buildPieceFilter(limit_blocks: int, *pieces: str) -> VillagePieceFilter:
    return VillagePieceFilter('piece', Limit(LimitKind.AT_MOST, limit_blocks, limit_blocks), pieces)


def buildPieceRow(piece_box: str) -> dict[str, Any]:
    village = {'c': [0, 0], 'pieces': f'1 pieces: {piece_box}', 'water_veto': []}
    return {'seed': 1, 'spawn': [0, 64, 0], 'village_starts': [village]}


def testReportHasTheHeightOfAPlaceFromTheVillageScan(tmp_path: Path) -> None:
    # 80 blocks high on the west half of the chunk, and below the water surface on the east half
    chunk = {'chests': [{'pos': [3, 91, 4], 'items': []}], 'surf': ('50' * 8 + '20' * 8) * 16}
    report_path = tmp_path / 'seed-1.json'
    report_path.write_text(json.dumps({'seed': 1, 'search': {'spawn': [0, 64, 0], 'chunks': {'0,0': chunk}}}))
    (tmp_path / 'seed-1.json.veincache.json').write_text('[]')
    positions = [Position(3, 4), Position(5, 9), Position(12, 9), Position(12, 9, 40), Position(16, 0)]
    places = tuple(Place(position, 1) for position in positions)

    match = measures.matchReport(
        Condition('test', (), ()),
        SeedMatch(Seed(1), Position(0, 0), (Finding(5, positions[0], places),)),
        report_path,
    )
    assert match is not None
    (finding,) = match.findings
    assert finding.position == Position(3, 4, 91)
    assert [place.position.y for place in finding.places] == [91, 80, 62, 40, None]
