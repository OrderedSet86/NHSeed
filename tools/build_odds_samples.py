"""Build the samples for the odds of chest, clay, ore, and loot filters from the files of earlier runs.

Modes:
    chests   count the items in the chests of a prefilter run with chests. `--compare` has rows of the target pack
    worlds   store the clay, veins, and chests of the generated worlds of search folders

Usage:
    $ uv run python tools/build_odds_samples.py chests out-*.jsonl --compare rest-*.jsonl --out chests.npz
    $ uv run python tools/build_odds_samples.py worlds SEARCH_FOLDER ... --random-corpus random.npz --out worlds.npz
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from collections.abc import Iterator, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
from numpy.typing import NDArray

from nhseed import conditions, corpus, determinism, item_rates, measures, world_sample
from nhseed.corpus import CORPUS_PIECES, REACH_BLOCKS
from nhseed.item_rates import RADII_CHUNKS, ItemChest, ItemRates, ItemSeedCounts
from nhseed.vocabulary import ItemKey, Limit, LimitKind, OreVeinFilter, Position, VillagePieceFilter
from nhseed.world_sample import WORLD_RADIUS_CHUNKS, WorldSample


PROCESSES = 5
NO_VEIN = np.iinfo(np.uint16).max


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mode', choices=['chests', 'worlds'])
    parser.add_argument('sources', type=Path, nargs='+', help='JSONL files, or search folders')
    parser.add_argument('--compare', type=Path, nargs='+', help='JSONL files of random seeds in the target pack')
    parser.add_argument('--random-corpus', type=Path, help='corpus with the village distances of random seeds')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    if args.mode == 'chests':
        item_rates.storeItemRates(buildItemRates(args.sources, args.compare), args.out)
    else:
        world_sample.storeWorldSample(buildWorldSample(args.sources, args.random_corpus), args.out)
    print(f'{args.out}: {args.out.stat().st_size} bytes')


### chests


def buildItemRates(row_paths: Sequence[Path], target_paths: Sequence[Path]) -> ItemRates:
    items = item_rates.readPageItems()
    with ProcessPoolExecutor(PROCESSES) as pool:
        target_seeds = [seed for part in pool.map(partial(listItemChests, items), target_paths) for seed in part]
        parts = list(pool.map(partial(countPart, items), row_paths))
    checked_seeds = sum(part.seeds for part in parts)
    near_chests = np.sum([part.near_chests for part in parts], axis=0)
    return ItemRates(
        item_keys=np.array([json.dumps(keys) for keys in items], dtype=np.str_),
        one_chest_seeds=np.sum([part.item_seeds.one_chest_seeds for part in parts], axis=0, dtype=np.uint16),
        all_chests_seeds=np.sum([part.item_seeds.all_chests_seeds for part in parts], axis=0, dtype=np.uint16),
        pack_ratios=computePackRatios(
            near_chests * len(target_seeds) / checked_seeds,
            countNearChests(target_seeds, len(items)),
        ),
        checked_seeds=checked_seeds,
    )


def computePackRatios(expected_chests: NDArray[np.float64], found_chests: NDArray[np.float64]) -> NDArray[np.float32]:
    # chests that count as found at the expected rate, so an item with few chests has a ratio near 1
    PRIOR_CHESTS = 10
    return ((found_chests + PRIOR_CHESTS) / (expected_chests + PRIOR_CHESTS)).astype(np.float32)


def countPart(items: Sequence[tuple[ItemKey, ...]], rows_path: Path) -> CountedPart:
    seeds = listItemChests(items, rows_path)
    return CountedPart(len(seeds), item_rates.countItemSeeds(seeds, len(items)), countNearChests(seeds, len(items)))


def countNearChests(seeds: Sequence[Mapping[int, Sequence[ItemChest]]], item_count: int) -> NDArray[np.float64]:
    # the scan of the target pack has each dungeon inside this radius
    COMPARED_RADIUS_CHUNKS = 30
    near_chests = np.zeros(item_count)
    for chests_by_item in seeds:
        for item_index, chests in chests_by_item.items():
            near_chests[item_index] += sum(chest.distance_chunks <= COMPARED_RADIUS_CHUNKS for chest in chests)
    return near_chests


def listItemChests(items: Sequence[tuple[ItemKey, ...]], rows_path: Path) -> list[dict[int, list[ItemChest]]]:
    indexes_by_key: dict[str, list[int]] = defaultdict(list)
    for item_index, keys in enumerate(items):
        for key in keys:
            indexes_by_key[key].append(item_index)
    seeds = []
    for row in readRows(rows_path):
        spawn = measures.readSpawn(row)
        chests_by_item: dict[int, list[ItemChest]] = defaultdict(list)
        chests = [*measures.listVillageChests(row), *(c for d in row['dungeons'] for c in d.get('chests', []))]
        for chest in chests:
            distance = measures.measureChunkDistance(spawn, readPosition(chest))
            if distance > RADII_CHUNKS[-1]:
                continue
            for item_index, count in countItems(chest, indexes_by_key).items():
                chests_by_item[item_index].append(ItemChest(distance, count))
        seeds.append(dict(chests_by_item))
    return seeds


def countItems(chest: Mapping[str, Any], indexes_by_key: Mapping[str, list[int]]) -> Counter[int]:
    counts: Counter[int] = Counter()
    for item in chest.get('items', []):
        for item_index in indexes_by_key.get(f'{item["id"]}:{item["d"]}', ()):
            counts[item_index] += item['n']
    return counts


def readPosition(chest: Mapping[str, Any]) -> Position:
    x, y, z = chest['pos']
    return Position(x, z, y)


def readRows(rows_path: Path) -> Iterator[dict[str, Any]]:
    with rows_path.open(encoding='utf-8') as rows:
        for line in rows:
            # a stopped run can have a part of a row at the end of the file
            if line.endswith('}\n') and (row := json.loads(line)).get('kill') is None:
                yield row


### worlds


def buildWorldSample(search_dirs: Sequence[Path], corpus_path: Path) -> WorldSample:
    mixes = sorted(readPageMixes())
    items = sorted({key for keys in item_rates.readPageItems() for key in keys})
    seen: set[int] = set()
    tasks = []
    for search_dir in search_dirs:
        rows = {row['seed']: row for path in (search_dir / 'prefilter').glob('*.jsonl') for row in readRows(path)}
        for report_path in sorted((search_dir / 'reports').glob('seed-*.json')):
            raw_seed = report_path.stem.removeprefix('seed-')
            if raw_seed.lstrip('-').isdigit() and int(raw_seed) not in seen and int(raw_seed) in rows:
                seen.add(int(raw_seed))
                tasks.append((report_path, rows[int(raw_seed)]))
    with ProcessPoolExecutor(PROCESSES) as pool:
        worlds = list(pool.map(partial(measureWorld, mixes, items), tasks, chunksize=8))
    random_blocks = corpus.readCorpus(corpus_path).piece_blocks.min(axis=1)
    chest_items = [(index, *stack) for index, world in enumerate(worlds) for stack in world.chest_items]
    columns = np.array(chest_items, dtype=np.int64).reshape(-1, 4)
    return WorldSample(
        seeds=np.array([world.seed for world in worlds], dtype=np.int64),
        weights=world_sample.computeWeights([world.village_blocks for world in worlds], random_blocks),
        clay_blocks=np.array([world.clay_blocks for world in worlds], dtype=np.uint32),
        loot_values=np.array([world.loot_values for world in worlds], dtype=np.float32),
        mixes=np.array(mixes, dtype=np.str_),
        vein_blocks=np.array([world.vein_blocks for world in worlds], dtype=np.uint16),
        item_keys=np.array(items, dtype=np.str_),
        chest_seed_indexes=columns[:, 0].astype(np.uint16),
        chest_item_indexes=columns[:, 1].astype(np.uint16),
        chest_distances=columns[:, 2].astype(np.uint8),
        chest_item_counts=columns[:, 3].astype(np.uint16),
    )


def readPageMixes() -> set[str]:
    catalogue = (conditions.PRESETS_DIR.parent / 'web' / 'catalogue.js').read_text(encoding='utf-8')
    return {word for word in catalogue.split('"') if word.startswith('ore.mix.')}


def measureWorld(mixes: Sequence[str], items: Sequence[str], task: tuple[Path, Mapping[str, Any]]) -> MeasuredWorld:
    report_path, row = task
    NEAREST = Limit(LimitKind.AT_MOST, REACH_BLOCKS, REACH_BLOCKS)
    report = determinism.Report(report_path)
    spawn = measures.readSpawn(row)
    village = measures.measureRow(VillagePieceFilter('', NEAREST, CORPUS_PIECES), row, frozenset())
    veins = [report.findNearestVein(OreVeinFilter('', NEAREST, (mix,)).mixes) for mix in mixes]
    indexes = {key: index for index, key in enumerate(items)}
    chests = report.listChests()
    table = conditions.readLootTable(world_sample.LOOT_TABLE)
    radii = range(WORLD_RADIUS_CHUNKS + 1)
    return MeasuredWorld(
        seed=row['seed'],
        village_blocks=math.inf if village is None else village.value,
        clay_blocks=[report.countClay(radius) for radius in radii],
        loot_values=[determinism.computeLootValue(chests, spawn, table, radius) for radius in radii],
        vein_blocks=[NO_VEIN if vein is None else math.ceil(vein.value) for vein in veins],
        chest_items=[
            (indexes[key], measures.measureChunkDistance(spawn, readPosition(chest)), item['n'])
            for chest in chests
            for item in chest.get('items', [])
            if (key := f'{item["id"]}:{item["d"]}') in indexes
        ],
    )


### vocabulary #########################################################################################################


class CountedPart(NamedTuple):
    seeds: int
    item_seeds: ItemSeedCounts
    near_chests: NDArray[np.float64]


class MeasuredWorld(NamedTuple):
    seed: int
    village_blocks: float
    clay_blocks: list[int]
    loot_values: list[float]
    vein_blocks: list[int]
    chest_items: list[tuple[int, int, int]]


if __name__ == '__main__':
    main()
