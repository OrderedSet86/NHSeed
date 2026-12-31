"""Count the random seeds that have an item in the chests of villages and Roguelike dungeons.

`ItemRates` has the counts for each item of the page, for each radius in `RADII_CHUNKS`, and for each minimum up to
`MOST_ITEMS`. The counts come from a prefilter run with chests on random seeds.
"""

from __future__ import annotations

import functools
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from nhseed.estimates import MeasuredShare
from nhseed.vocabulary import CorpusError, ItemKey, Limit, LimitKind, StructureChestFilter, StructureListFilter


RADII_CHUNKS = (5, 10, 20, 30, 40, 50, 60)
MOST_ITEMS = 64
_ITEMS_PATH = Path(__file__).with_name('web') / 'items.js'


def readPageItems() -> list[tuple[ItemKey, ...]]:
    """Return the item keys of each choice in the item search of the page."""
    text = _ITEMS_PATH.read_text(encoding='utf-8')
    record = text[text.index('{', text.index('const ITEMS')) : text.rindex('}')].rstrip().rstrip(',') + '}'
    return [tuple(ItemKey(key) for key in keys) for keys in json.loads(record).values()]


def measureShare(rates: ItemRates, entry: StructureChestFilter) -> MeasuredShare | None:
    """Return null when the table doesn't have the item or the minimum."""
    LEAST_SEEDS = 10
    item_index = rates.findItem(entry.items)
    if item_index is None or not 1 <= entry.limit.value <= MOST_ITEMS:
        return None
    table = rates.one_chest_seeds if entry.one_chest else rates.all_chests_seeds
    seeds_by_radius = table[item_index, :, entry.limit.value - 1].astype(np.float64)
    areas = np.array([_countChunks(radius) for radius in RADII_CHUNKS], dtype=np.float64)
    if seeds_by_radius[-1] == 0:
        return MeasuredShare(0, rates.checked_seeds)

    # expected sites per seed. A few seeds at a short radius have a large random error, so the density of a longer
    # radius is a better estimate.
    sites = -np.log1p(-np.minimum(seeds_by_radius, rates.checked_seeds - 0.5) / rates.checked_seeds)
    first = int(np.argmax(seeds_by_radius >= min(LEAST_SEEDS, seeds_by_radius[-1])))
    sites[:first] = sites[first] * areas[:first] / areas[first]
    area = _countChunks(entry.radius_chunks)
    expected_sites = float(np.interp(area, [0, *areas], [0, *sites])) * max(1.0, area / areas[-1])
    share = -math.expm1(-expected_sites * float(rates.pack_ratios[item_index]))
    used = seeds_by_radius[max(first, int(np.searchsorted(areas[:-1], area)))]
    return MeasuredShare(share, float(used))


def measureListShare(rates: ItemRates, entry: StructureListFilter) -> MeasuredShare | None:
    """Return null when the table doesn't have one of the items or minimums.

    A seed with many chests has more of each item, so the items of a list aren't independent. The estimate is the mean
    over chest densities, and the items are independent at one density.
    """
    # `tools/check_item_lists.py` measures the error of the estimate
    MODEL_VARIANCE = 0.2
    HIGHEST_SHARE = 0.9999
    measured = []
    for wanted in entry.wanted_items:
        limit = Limit(LimitKind.AT_LEAST, wanted.minimum, wanted.minimum)
        item_filter = StructureChestFilter(wanted.name, limit, wanted.items, entry.radius_chunks, one_chest=False)
        item_share = measureShare(rates, item_filter)
        if item_share is None:
            return None
        measured.append(item_share)

    shape = _computeDensityShape(entry.radius_chunks)
    densities = _listChestDensities(shape)
    share_by_count = np.ones((1, len(densities)))
    for item in measured:
        # the mean of `found` over the densities is the share of the item
        expected_sites = shape * ((1 - min(item.share, HIGHEST_SHARE)) ** (-1 / shape) - 1)
        found = -np.expm1(-expected_sites * densities)
        without, with_item = np.pad(share_by_count, ((0, 1), (0, 0))), np.pad(share_by_count, ((1, 0), (0, 0)))
        share_by_count = without * (1 - found) + with_item * found
    share = float(share_by_count[entry.limit.value :].sum(axis=0).mean())
    fewest_passes = min(item.passes for item in measured)
    return MeasuredShare(share, fewest_passes if share == 0 else 1 / (1 / fewest_passes + MODEL_VARIANCE))


def _computeDensityShape(radius_chunks: int) -> float:
    """Return the shape of the gamma distribution of the chest density. A small area has a low shape."""
    # fitted to random item lists on 5,000 seeds at radius 20 and radius 60
    SHAPE_AT_60_CHUNKS = 10.0
    LOWEST_SHAPE = 0.05
    return max(LOWEST_SHAPE, SHAPE_AT_60_CHUNKS * _countChunks(radius_chunks) / _countChunks(60))


@functools.lru_cache
def _listChestDensities(shape: float) -> NDArray[np.float64]:
    """Return densities of equal probability. The mean density is 1."""
    DENSITIES = 64
    SAMPLES_PER_DENSITY = 500
    samples = np.random.default_rng(0).gamma(shape, 1 / shape, DENSITIES * SAMPLES_PER_DENSITY)
    densities = np.sort(samples).reshape(DENSITIES, SAMPLES_PER_DENSITY).mean(axis=1)
    return np.asarray(densities / densities.mean(), dtype=np.float64)


def storeItemRates(rates: ItemRates, rates_path: Path) -> None:
    columns: dict[str, Any] = {field.name: np.array(getattr(rates, field.name)) for field in fields(ItemRates)}
    np.savez_compressed(rates_path, **columns)


def readItemRates(rates_path: Path) -> ItemRates:
    """
    Raises:
        CorpusError: the file doesn't exist, or doesn't have the counts.
    """
    try:
        with np.load(rates_path) as columns:
            values: dict[str, Any] = {field.name: columns[field.name] for field in fields(ItemRates)}
    except (OSError, ValueError, KeyError) as exc:
        raise CorpusError(f'could not read the item rates {rates_path}: {exc}') from exc
    return ItemRates(**{**values, 'checked_seeds': int(values['checked_seeds'])})


def countItemSeeds(
    item_chests: Sequence[Mapping[int, Sequence[ItemChest]]],
    item_count: int,
) -> ItemSeedCounts:
    """
    Args:
        item_chests: the chests of each item for each seed. The keys are indexes of the item list.
    """
    shape = (item_count, len(RADII_CHUNKS), MOST_ITEMS)
    one_chest_seeds, all_chests_seeds = np.zeros(shape, dtype=np.uint16), np.zeros(shape, dtype=np.uint16)
    for chests_by_item in item_chests:
        for item_index, chests in chests_by_item.items():
            for radius_index, radius in enumerate(RADII_CHUNKS):
                counts = [chest.items for chest in chests if chest.distance_chunks <= radius]
                if counts:
                    one_chest_seeds[item_index, radius_index, : min(max(counts), MOST_ITEMS)] += 1
                    all_chests_seeds[item_index, radius_index, : min(sum(counts), MOST_ITEMS)] += 1
    return ItemSeedCounts(one_chest_seeds, all_chests_seeds)


def _countChunks(radius_chunks: int) -> int:
    return (2 * radius_chunks + 1) ** 2


### vocabulary #########################################################################################################


@dataclass(frozen=True)
class ItemChest:
    distance_chunks: int
    items: int


@dataclass(frozen=True)
class ItemSeedCounts:
    """Both arrays have the axes item, radius, and minimum."""

    one_chest_seeds: NDArray[np.uint16]
    all_chests_seeds: NDArray[np.uint16]


@dataclass(frozen=True)
class ItemRates:
    # a JSON list of item keys for each item
    item_keys: NDArray[np.str_]
    # seeds for each item, radius, and minimum
    one_chest_seeds: NDArray[np.uint16]
    all_chests_seeds: NDArray[np.uint16]
    # chests with the item in the target pack, for each chest in the pack of the counts
    pack_ratios: NDArray[np.float32]
    checked_seeds: int

    def findItem(self, items: tuple[ItemKey, ...]) -> int | None:
        matches = np.flatnonzero(self.item_keys == json.dumps(items))
        return int(matches[0]) if len(matches) else None
