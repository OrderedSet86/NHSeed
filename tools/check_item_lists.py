"""Check the odds of item lists against the chests of random seeds.

Each list has random items of the page with random amounts. The count is of the seeds with all or two thirds of the
items. The typical error is the root mean square of the log ratio of the estimate and the counted share.

Usage:
    $ uv run python tools/check_item_lists.py out-*.jsonl
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from functools import partial
from itertools import product
from pathlib import Path

import build_odds_samples
import numpy as np
from numpy.typing import NDArray

from nhseed import item_rates, odds
from nhseed.item_rates import ItemRates
from nhseed.vocabulary import ItemKey, Limit, LimitKind, StructureListFilter, WantedItem


CHECKED_RADII_CHUNKS = (20, 40, 60)
ITEMS_PER_LIST = (3, 6, 12)
# shares of seeds with each item of a list
SHARE_RANGES = ((0.05, 0.5), (0.3, 0.95))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('row_paths', type=Path, nargs='+', help='JSONL files of a prefilter run with chests')
    args = parser.parse_args()
    items = item_rates.readPageItems()
    with ProcessPoolExecutor(5) as pool:
        counts = np.concatenate(list(pool.map(partial(countItems, items), args.row_paths)))
    data = odds.readOddsData('2.9.3', 'RWG2_CONTINENTS')
    assert data is not None
    # the rows and the counts of the app are from the same pack
    rates = replace(data.item_rates, pack_ratios=np.ones_like(data.item_rates.pack_ratios))

    print('radius  items  share of each item  lists  typical error')
    for (radius_index, radius), list_length, share_range in product(
        enumerate(CHECKED_RADII_CHUNKS),
        ITEMS_PER_LIST,
        SHARE_RANGES,
    ):
        errors = measureErrors(rates, counts[:, radius_index], radius, list_length, share_range)
        typical = f'x{np.exp(np.sqrt(np.mean(np.square(errors)))):.2f}' if errors else '-'
        low, high = share_range
        print(f'{radius:>6}  {list_length:>5}  {low:>11} to {high:<4}  {len(errors):>5}  {typical}')


def countItems(items: Sequence[tuple[ItemKey, ...]], rows_path: Path) -> NDArray[np.int64]:
    """Return the count of each item for each seed and radius."""
    seeds = build_odds_samples.listItemChests(items, rows_path)
    counts = np.zeros((len(seeds), len(CHECKED_RADII_CHUNKS), len(items)), dtype=np.int64)
    for seed_index, chests_by_item in enumerate(seeds):
        for item_index, chests in chests_by_item.items():
            for radius_index, radius in enumerate(CHECKED_RADII_CHUNKS):
                inside = (chest.items for chest in chests if chest.distance_chunks <= radius)
                counts[seed_index, radius_index, item_index] = sum(inside)
    return counts


def measureErrors(
    rates: ItemRates,
    counts: NDArray[np.int64],
    radius_chunks: int,
    list_length: int,
    share_range: tuple[float, float],
) -> list[float]:
    LISTS = 40
    LEAST_SEEDS = 15
    MOST_OF_AN_ITEM = 5
    items = [tuple(ItemKey(key) for key in json.loads(keys)) for keys in rates.item_keys]
    rng = np.random.default_rng(list_length)
    errors = []
    for _ in range(LISTS):
        minimums = rng.integers(1, MOST_OF_AN_ITEM + 1, len(items))
        shares = (counts >= minimums).mean(axis=0)
        candidates = np.flatnonzero((shares > share_range[0]) & (shares < share_range[1]))
        picked = rng.choice(candidates, list_length, replace=False)
        found_items = (counts[:, picked] >= minimums[picked]).sum(axis=1)
        wanted_items = tuple(WantedItem(str(index), items[index], int(minimums[index])) for index in picked)
        for minimum in (list_length, round(list_length * 2 / 3)):
            matching = int((found_items >= minimum).sum())
            if matching < LEAST_SEEDS:
                continue
            limit = Limit(LimitKind.AT_LEAST, minimum, minimum)
            measured = item_rates.measureListShare(
                rates,
                StructureListFilter('list', limit, wanted_items, radius_chunks),
            )
            assert measured is not None
            errors.append(float(np.log(measured.share * len(counts) / matching)))
    return errors


if __name__ == '__main__':
    main()
