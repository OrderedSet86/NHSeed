"""Build the prefilter options of a condition, and measure the filters of a condition on prefilter rows and reports."""

from __future__ import annotations

import itertools
import math
import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from nhseed import determinism, ranking
from nhseed.vocabulary import (
    BiomePairFilter,
    ChestItemFilter,
    ChestStageFilter,
    ClayFilter,
    Condition,
    ConditionError,
    CovenCircleFilter,
    EnchantingTableFilter,
    Finding,
    ItemCount,
    LootValueFilter,
    OreVeinFilter,
    Place,
    Position,
    PrefilterFilter,
    PrefilterStage,
    ReportFilter,
    Seed,
    SeedMatch,
    StructureChestFilter,
    StructureListFilter,
    VillagePieceFilter,
    WaterFilter,
)


# The village scan is around the origin, and the limits are around the spawn point. In a sample of 259 seeds of pack
# 2.9.2, one spawn point was 1324 blocks from the origin, and the other spawn points were inside this distance.
SPAWN_REACH_BLOCKS = 1000
# A village gate is on the distance to the centre of the start chunk of a village. The farthest piece centre in a sample
# of 102,837 pieces was 157 blocks from that point.
PIECE_REACH_BLOCKS = 180

_BLOCKS_PER_CHUNK = 16
# the village pieces with a chest, from 1,196 villages of packs 2.9.2 and 2.9.3
_CHEST_PIECES = (
    'ComponentToolWorkshop',
    'ComponentVillageApothecary',
    'ComponentVillageBeeHouse',
    'ComponentVillageBookShop',
    'ComponentVillageKeep',
    'ComponentVillageWatchTower',
    'ComponentWizardTower',
    'ComponentWorkshop',
    'PlainsBigHouse1',
    'PlainsCartographer1',
    'PlainsFisherCottage1',
    'PlainsMediumHouse2',
    'PlainsSmallHouse7',
    'PlainsTannery1',
    'PlainsWeaponsmith1',
    'SavannaButchersShop2',
    'SavannaCartographer1',
    'SavannaMediumHouse1',
    'SavannaSmallHouse2',
    'SavannaTannery1',
    'SavannaWeaponsmith2',
    'SwampFletcherHouse',
    'SwampHutFarm',
    'SwampLargeHouse',
    'SwampLibrary',
    'SwampMasonHouse',
    'SwampToolSmithy',
    'SwampWeaponSmithy',
    'TaigaCartographerHouse1',
    'TaigaMediumHouse3',
    'TaigaSmallHouse3',
    'TaigaSmallHouse5',
    'TaigaTannery1',
    'TaigaWeaponsmith1',
    'VillageComponentPhotoshop',
)


def buildPrefilterProperties(condition: Condition, stage: PrefilterStage) -> dict[str, str]:
    """Return the `-D` options for a prefilter run. A seed outside the limits of the condition can pass the run."""
    match stage:
        case PrefilterStage.SITES:
            return _buildSiteProperties(condition)
        case PrefilterStage.CHESTS:
            return _buildChestProperties(condition)


def _buildSiteProperties(condition: Condition) -> dict[str, str]:
    filters = condition.prefilter_filters
    properties = {
        **_buildVillageProperties([entry for entry in filters if isinstance(entry, VillagePieceFilter)]),
        **_buildDungeonProperties([entry for entry in filters if isinstance(entry, EnchantingTableFilter)]),
        **_buildCovenProperties([entry for entry in filters if isinstance(entry, CovenCircleFilter)]),
        **_buildWaterProperties([entry for entry in filters if isinstance(entry, WaterFilter)]),
        **_buildBiomeProperties([entry for entry in filters if isinstance(entry, BiomePairFilter)]),
        # The default cache has 256 chunks. A seed with villages, dungeons, and coven circles needs up to 1,200 chunks.
        'probe.prefilter.chunkcache': '2048',
    }
    if condition.allowed_misses == 0:
        return properties
    # a gate drops a seed at the first miss
    return {name: value for name, value in properties.items() if not name.startswith('probe.prefilter.gate.')}


def needsChestStage(condition: Condition) -> bool:
    return bool(condition.chest_filters) or condition.loot_ranking is not None


def _buildChestProperties(condition: Condition) -> dict[str, str]:
    # 13,135 dungeon chests of pack 2.9.3 are at most this far from the trigger chunk of the dungeon
    DUNGEON_REACH_CHUNKS = 12
    radii = [entry.radius_chunks for entry in condition.chest_filters]
    if condition.loot_ranking is not None:
        radii.append(condition.loot_ranking.radius_chunks)
    return {
        'probe.prefilter.chests': 'true',
        **buildVillageScanProperties(max(radii) * _BLOCKS_PER_CHUNK, _CHEST_PIECES),
        'probe.prefilter.dungeon': str(max(radii) + DUNGEON_REACH_CHUNKS),
        # Prefilter doesn't predict the spawn point when the terrain radius is negative
        'probe.prefilter.terrain': '0',
        'probe.prefilter.chunkcache': '4096',
    }


def checkReportRadius(condition: Condition, report_radius_chunks: int) -> None:
    """
    Raises:
        ConditionError: a report filter covers chunks outside the full generation reports.
    """
    for entry in condition.report_filters:
        radius_chunks = computeReportRadius(entry)
        if radius_chunks > report_radius_chunks:
            raise ConditionError(
                f'"{entry.label}" covers {radius_chunks} chunks, and a report covers {report_radius_chunks} chunks. '
                'Pass a larger --radius',
            )


def computeReportRadius(entry: ReportFilter) -> int:
    return countChunks(entry.limit.near_miss_value) if isinstance(entry, OreVeinFilter) else entry.radius_chunks


def buildVillageScanProperties(farthest_blocks: int, pieces: Iterable[str]) -> dict[str, str]:
    """`farthest_blocks` is the longest distance from the spawn point to the centre of a piece."""
    return {
        'probe.prefilter.radius': str(countChunks(SPAWN_REACH_BLOCKS + farthest_blocks + PIECE_REACH_BLOCKS)),
        'probe.prefilter.pieces': 'true',
        'probe.prefilter.villagewater': ','.join(sorted(pieces)),
    }


def buildDungeonScanProperties(farthest_blocks: int) -> dict[str, str]:
    # Roguelike can move a dungeon this far from the trigger chunk
    DUNGEON_SHIFT_BLOCKS = 160
    return {'probe.prefilter.dungeon': str(countChunks(farthest_blocks + DUNGEON_SHIFT_BLOCKS) + 1)}


def buildCovenScanProperties(farthest_blocks: int) -> dict[str, str]:
    # the scan is over the corners of the circles
    CIRCLE_SIZE_BLOCKS = 48
    return {
        'probe.prefilter.witchery': str(countChunks(farthest_blocks + CIRCLE_SIZE_BLOCKS)),
        'probe.prefilter.witchery.replay': 'true',
    }


def countChunks(blocks: int) -> int:
    return math.ceil(blocks / _BLOCKS_PER_CHUNK)


def matchRow(condition: Condition, row: Mapping[str, Any], dry_biomes: Collection[int]) -> SeedMatch | None:
    """Return null when the prefilter filters reject the seed. `dry_biomes` has the ids of the biomes without rain."""
    # a row without `spawn` is from a seed whose terrain stage failed
    if 'kill' in row or 'spawn' not in row:
        return None
    findings = tuple(measureRow(entry, row, dry_biomes) for entry in condition.prefilter_filters)
    if ranking.isRejected(condition, findings):
        return None
    return SeedMatch(seed=Seed(row['seed']), spawn=readSpawn(row), findings=findings)


def matchChests(condition: Condition, match: SeedMatch, row: Mapping[str, Any]) -> SeedMatch | None:
    """Add the findings of the chest filters and the loot value. Return null when the filters reject the seed."""
    if 'spawn' not in row:
        return None
    extended = _addFindings(condition, match, measureChests(condition, match.spawn, row))
    loot = condition.loot_ranking
    if extended is None or loot is None:
        return extended
    loot_value = determinism.computeLootValue(_listChests(row), match.spawn, loot.table, loot.radius_chunks)
    return replace(extended, loot_value=loot_value)


def matchReport(condition: Condition, match: SeedMatch, report_path: Path) -> SeedMatch | None:
    """Add the findings of the report filters to `match`. Return null when the filters reject the seed."""
    report = determinism.Report(report_path)
    findings = measureReport(condition, match.spawn, report)
    return _addFindings(condition, addHeights(match, report), findings)


def addHeights(match: SeedMatch, report: determinism.Report) -> SeedMatch:
    def complete(position: Position) -> Position:
        return position if position.y is not None else replace(position, y=report.findHeight(position))

    def completeFinding(finding: Finding) -> Finding:
        return replace(
            finding,
            position=None if finding.position is None else complete(finding.position),
            places=tuple(replace(place, position=complete(place.position)) for place in finding.places),
        )

    findings = (None if finding is None else completeFinding(finding) for finding in match.findings)
    return replace(match, findings=tuple(findings))


def _addFindings(condition: Condition, match: SeedMatch, findings: Iterable[Finding | None]) -> SeedMatch | None:
    extended = replace(match, findings=(*match.findings, *findings))
    return None if ranking.isRejected(condition, extended.findings) else extended


def measureChests(condition: Condition, spawn: Position, row: Mapping[str, Any]) -> list[Finding | None]:
    chests = _listChests(row)
    return [_measureStructureChests(entry, spawn, chests) for entry in condition.chest_filters]


def measureReport(condition: Condition, spawn: Position, report: determinism.Report) -> list[Finding | None]:
    return [_measureReport(entry, spawn, report) for entry in condition.report_filters]


def _listChests(row: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    # the prefilter has one nominal height for all village buildings
    village_chests = [{**chest, 'pos': (chest['pos'][0], None, chest['pos'][2])} for chest in listVillageChests(row)]
    return [*village_chests, *(chest for dungeon in row.get('dungeons', []) for chest in dungeon['chests'])]


def measureRow(entry: PrefilterFilter, row: Mapping[str, Any], dry_biomes: Collection[int]) -> Finding | None:
    """Return null when the scan of the prefilter doesn't have a site."""
    match entry:
        case VillagePieceFilter():
            return determinism.findNearestVillagePiece(row, entry.pieces)
        case EnchantingTableFilter():
            dungeons = row.get('dungeons', [])
            return _findNearest(row, (table for dungeon in dungeons for table in dungeon.get('enchant_tables', [])))
        case CovenCircleFilter():
            cells = determinism.listBuiltCovenCells(row)
            wanted = [cell for cell in cells if cell['biome'] in dry_biomes or not entry.dry_biome]
            return _findNearest(row, (cell['chests'][0]['pos'] for cell in wanted))
        case WaterFilter():
            return Finding(value=countWaterColumns(row, entry.radius_chunks), position=None)
        case BiomePairFilter():
            return _measureBiomePair(row, entry.max_gap_chunks)


def _measureBiomePair(row: Mapping[str, Any], max_gap_chunks: int) -> Finding | None:
    """The position is halfway between the two squares."""
    region = row.get('biomeregion', {})
    if 'pg' not in region or region['pg'] > max_gap_chunks:
        return None
    spawn = readSpawn(row)
    side_chunks = region['ps']
    (dry_x, dry_z), (humid_x, humid_z) = region['pd'], region['ph']
    side_blocks = side_chunks * _BLOCKS_PER_CHUNK
    squares = tuple(
        Place(
            Position(corner_x * _BLOCKS_PER_CHUNK + side_blocks // 2, corner_z * _BLOCKS_PER_CHUNK + side_blocks // 2),
            _measureSquareDistance(spawn, corner_x, corner_z, side_chunks),
        )
        for corner_x, corner_z in ((dry_x, dry_z), (humid_x, humid_z))
    )
    middle = Position(
        (dry_x + humid_x + side_chunks) * _BLOCKS_PER_CHUNK // 2,
        (dry_z + humid_z + side_chunks) * _BLOCKS_PER_CHUNK // 2,
    )
    return Finding(max(square.value for square in squares), middle, squares)


def _measureSquareDistance(
    spawn: Position,
    corner_chunk_x: int,
    corner_chunk_z: int,
    side_chunks: int,
) -> float:
    """Return the distance to the nearest block of the square, or 0 inside the square."""
    west, north = corner_chunk_x * _BLOCKS_PER_CHUNK, corner_chunk_z * _BLOCKS_PER_CHUNK
    east = west + side_chunks * _BLOCKS_PER_CHUNK - 1
    south = north + side_chunks * _BLOCKS_PER_CHUNK - 1
    return math.hypot(max(west - spawn.x, 0, spawn.x - east), max(north - spawn.z, 0, spawn.z - south))


def listVillageChests(row: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    """Skip a chest in a piece that RWG2 doesn't build because of water."""
    return [
        entry['chest']
        for village in row.get('village_starts', [])
        for entry in village.get('chests', [])
        if not any(_containsColumn(piece_box, entry['chest']['pos']) for piece_box in village.get('water_veto', []))
    ]


def _containsColumn(piece_box: str, block_position: tuple[int, int, int]) -> bool:
    # such as `ComponentWorkshop@40,64,240..50,70,248`
    west, _, north, east, _, south = map(int, re.split(r',|\.\.', piece_box.partition('@')[2]))
    x, _, z = block_position
    return west <= x <= east and north <= z <= south


def _measureStructureChests(entry: ChestStageFilter, spawn: Position, chests: list[Mapping[str, Any]]) -> Finding:
    match entry:
        case StructureChestFilter():
            return _countStructureItems(entry, spawn, chests)
        case StructureListFilter():
            return _checkWantedItems(entry, spawn, chests)


def _countStructureItems(
    entry: StructureChestFilter,
    spawn: Position,
    chests: Iterable[Mapping[str, Any]],
) -> Finding:
    """In a search for one chest, `position` is the nearest of the chests with the highest count."""
    item_chests = _listItemChests(entry, spawn, chests)
    if not entry.one_chest:
        return _sumChests(item_chests)
    if not item_chests:
        return Finding(0, None)
    fullest = min(item_chests, key=lambda chest: (-chest.value, _measureDistance(spawn, chest.position)))
    return Finding(fullest.value, fullest.position)


def _checkWantedItems(entry: StructureListFilter, spawn: Position, chests: list[Mapping[str, Any]]) -> Finding:
    """Return the chests that a player needs for the items. The nearest chest is first.

    `places` leaves out a chest when the fuller chests have the minimum of each item in the chest.
    """
    stacks_by_position: dict[Position, Counter[str]] = defaultdict(Counter)
    for chest in chests:
        position = _readChestPosition(chest)
        if measureChunkDistance(spawn, position) <= entry.radius_chunks:
            for item in chest.get('items', []):
                stacks_by_position[position][f'{item["id"]}:{item["d"]}'] += item['n']

    contents: dict[Position, list[ItemCount]] = defaultdict(list)
    needed: set[Position] = set()
    missing_items = []
    for wanted in entry.wanted_items:
        counts = {position: sum(stacks[key] for key in wanted.items) for position, stacks in stacks_by_position.items()}
        filled = _rankFilledChests(counts, spawn)
        for position in filled:
            contents[position].append(ItemCount(wanted.name, counts[position]))
        sums = itertools.accumulate(counts[position] for position in filled)
        needed_count = next((index for index, total in enumerate(sums, start=1) if total >= wanted.minimum), None)
        if needed_count is None:
            missing_items.append(wanted.name)
        else:
            needed.update(filled[:needed_count])

    places = tuple(
        Place(position, sum(item.count for item in contents[position]), tuple(contents[position]))
        for position in sorted(needed, key=lambda position: _measureDistance(spawn, position))
    )
    return Finding(len(entry.wanted_items) - len(missing_items), None, places, tuple(missing_items))


def _rankFilledChests(counts: Mapping[Position, int], spawn: Position) -> list[Position]:
    """The order is the count from high to low, and then the distance."""
    filled = [position for position, count in counts.items() if count]
    return sorted(filled, key=lambda position: (-counts[position], _measureDistance(spawn, position)))


def _listItemChests(
    entry: StructureChestFilter | ChestItemFilter,
    spawn: Position,
    chests: Iterable[Mapping[str, Any]],
) -> list[Place]:
    item_chests = []
    for chest in chests:
        position = _readChestPosition(chest)
        item_count = sum(item['n'] for item in chest.get('items', []) if f'{item["id"]}:{item["d"]}' in entry.items)
        if item_count and measureChunkDistance(spawn, position) <= entry.radius_chunks:
            item_chests.append(Place(position, item_count))
    return item_chests


def _measureLoot(entry: LootValueFilter, spawn: Position, chests: list[Mapping[str, Any]]) -> Finding:
    def computeValue(counted_chests: list[Mapping[str, Any]]) -> float:
        return determinism.computeLootValue(counted_chests, spawn, entry.table, entry.radius_chunks)

    valued_chests = [Place(_readChestPosition(chest), computeValue([chest])) for chest in chests]
    # `item_caps` is a limit for all chests together, so the values of the chests can have a higher sum
    return replace(_sumChests([chest for chest in valued_chests if chest.value]), value=computeValue(chests))


def _sumChests(chests: list[Place]) -> Finding:
    """`places` starts with the chest of the highest value."""
    ranked = sorted(chests, key=lambda chest: chest.value, reverse=True)
    return Finding(sum(chest.value for chest in ranked), None, tuple(ranked))


def _readChestPosition(chest: Mapping[str, Any]) -> Position:
    x, y, z = chest['pos']
    return Position(x, z, y)


def measureChunkDistance(spawn: Position, position: Position) -> int:
    return max(abs((position.x >> 4) - (spawn.x >> 4)), abs((position.z >> 4) - (spawn.z >> 4)))


def _measureDistance(spawn: Position, position: Position) -> float:
    return math.hypot(position.x - spawn.x, position.z - spawn.z)


def readSpawn(row: Mapping[str, Any]) -> Position:
    x, _, z = row['spawn']
    return Position(x, z)


def _measureReport(entry: ReportFilter, spawn: Position, report: determinism.Report) -> Finding | None:
    match entry:
        case ClayFilter():
            return Finding(value=report.countClay(entry.radius_chunks), position=None)
        case OreVeinFilter():
            return report.findNearestVein(entry.mixes)
        case ChestItemFilter():
            return _sumChests(_listItemChests(entry, spawn, report.listChests()))
        case LootValueFilter():
            return _measureLoot(entry, spawn, report.listChests())


def _findNearest(row: Mapping[str, Any], block_positions: Iterable[tuple[int, int, int]]) -> Finding | None:
    spawn = readSpawn(row)
    positions = [Position(x, z, y) for x, y, z in block_positions]
    findings = [Finding(_measureDistance(spawn, position), position) for position in positions]
    return min(findings, key=lambda finding: finding.value, default=None)


def countWaterColumns(row: Mapping[str, Any], radius_chunks: int) -> int:
    spawn_x, _, spawn_z = row['spawn']
    return sum(
        chunk[2]
        for chunk in row.get('terrain', [])
        if max(abs(chunk[0] - (spawn_x >> 4)), abs(chunk[1] - (spawn_z >> 4))) <= radius_chunks
    )


def _buildVillageProperties(filters: list[VillagePieceFilter]) -> dict[str, str]:
    if not filters:
        return {'probe.prefilter.radius': '0', 'probe.prefilter.pieces': 'false'}
    # the probe has one village piece gate per run, and the gate takes one text that the class name contains
    strictest = min(filters, key=lambda entry: entry.limit.near_miss_value)
    gate_blocks = strictest.limit.near_miss_value + PIECE_REACH_BLOCKS
    return {
        **buildVillageScanProperties(
            max(entry.limit.near_miss_value for entry in filters),
            {piece for entry in filters for piece in entry.pieces},
        ),
        'probe.prefilter.gate.villagepiece': f'{_findCommonText(strictest.pieces)},{gate_blocks}',
    }


def _buildDungeonProperties(filters: list[EnchantingTableFilter]) -> dict[str, str]:
    if not filters:
        return {}
    limits = [entry.limit.near_miss_value for entry in filters]
    return {**buildDungeonScanProperties(max(limits)), 'probe.prefilter.gate.enchant': str(min(limits))}


def _buildCovenProperties(filters: list[CovenCircleFilter]) -> dict[str, str]:
    if not filters:
        return {}
    limits = [entry.limit.near_miss_value for entry in filters]
    return {**buildCovenScanProperties(max(limits)), 'probe.prefilter.gate.witcherycircle': str(min(limits))}


def _buildWaterProperties(filters: list[WaterFilter]) -> dict[str, str]:
    if not filters:
        return {'probe.prefilter.terrain': '0'}
    return {
        'probe.prefilter.terrain': str(max(entry.radius_chunks for entry in filters)),
        'probe.prefilter.gate.water': str(min(entry.limit.near_miss_value for entry in filters)),
    }


def _buildBiomeProperties(filters: list[BiomePairFilter]) -> dict[str, str]:
    if not filters:
        return {}
    SQUARE_CHUNKS = 5
    farthest_blocks = max(entry.limit.near_miss_value for entry in filters)
    return {
        'probe.prefilter.biomeregion': str(countChunks(farthest_blocks) + SQUARE_CHUNKS),
        'probe.prefilter.biomeregion.min': str(SQUARE_CHUNKS),
    }


def _findCommonText(names: tuple[str, ...]) -> str:
    """Return the longest text that each name contains. The text is empty when the names don't share a letter."""
    first = names[0]
    spans = [first[start:end] for start in range(len(first)) for end in range(start + 1, len(first) + 1)]
    return max((span for span in spans if all(span in name for name in names)), key=len, default='')
