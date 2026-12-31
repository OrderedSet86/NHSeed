"""Store the clay, ore veins, and chests around the spawn points of generated worlds.

The worlds come from earlier searches, so more of the worlds than of random seeds have a village near the spawn point.
`weights` corrects the share of a measure for this difference.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from nhseed import conditions
from nhseed.estimates import MeasuredShare
from nhseed.vocabulary import (
    ChestItemFilter,
    ClayFilter,
    CorpusError,
    LootValueFilter,
    OreVeinFilter,
    ReportFilter,
)


# radius of the generated worlds
WORLD_RADIUS_CHUNKS = 8
# a farther vein can be outside the generated world
VEIN_REACH_BLOCKS = 112


def measureShare(sample: WorldSample, entry: ReportFilter) -> MeasuredShare | None:
    """Return null when the worlds don't have the values of the filter."""
    match entry:
        case OreVeinFilter():
            return _measureVeins(sample, entry)
        case ClayFilter():
            # clay is in proportion to the area
            minimum = entry.limit.value / _computeAreaRatio(entry.radius_chunks)
            return _weigh(sample, sample.clay_blocks[:, _clipRadius(entry.radius_chunks)] >= minimum)
        case ChestItemFilter():
            wanted = np.isin(sample.item_keys, entry.items)[sample.chest_item_indexes]
            inside = sample.chest_distances <= entry.radius_chunks
            counts = np.bincount(
                sample.chest_seed_indexes[wanted & inside],
                weights=sample.chest_item_counts[wanted & inside],
                minlength=len(sample.weights),
            )
            return _growWithArea(_weigh(sample, counts >= entry.limit.value), entry.radius_chunks)
        case LootValueFilter():
            if entry.table != conditions.readLootTable(LOOT_TABLE):
                return None
            values = sample.loot_values[:, _clipRadius(entry.radius_chunks)]
            return _growWithArea(_weigh(sample, values >= entry.limit.value), entry.radius_chunks)


def _measureVeins(sample: WorldSample, entry: OreVeinFilter) -> MeasuredShare | None:
    if not set(entry.mixes) <= set(sample.mixes.tolist()):
        return None
    nearest = sample.vein_blocks[:, np.isin(sample.mixes, entry.mixes)].min(axis=1)
    reached_blocks = min(entry.limit.value, VEIN_REACH_BLOCKS)
    measured = _weigh(sample, nearest <= reached_blocks)
    return _grow(measured, (entry.limit.value / reached_blocks) ** 2)


def _weigh(sample: WorldSample, passes: NDArray[np.bool_]) -> MeasuredShare:
    weights = sample.weights / sample.weights.sum()
    share = float(weights[passes].sum())
    if share == 0:
        return MeasuredShare(0, 1 / float((weights**2).sum()))
    return MeasuredShare(share, share**2 / float((weights[passes] ** 2).sum()))


def _growWithArea(measured: MeasuredShare, radius_chunks: int) -> MeasuredShare:
    return _grow(measured, _computeAreaRatio(radius_chunks))


def _grow(measured: MeasuredShare, area_ratio: float) -> MeasuredShare:
    return MeasuredShare(1 - (1 - measured.share) ** area_ratio, measured.passes)


def _clipRadius(radius_chunks: int) -> int:
    return min(radius_chunks, WORLD_RADIUS_CHUNKS)


def _computeAreaRatio(radius_chunks: int) -> float:
    return max(1.0, ((2 * radius_chunks + 1) / (2 * WORLD_RADIUS_CHUNKS + 1)) ** 2)


def computeWeights(site_blocks: Sequence[float], random_site_blocks: NDArray[Any]) -> NDArray[np.float32]:
    """Return weights that correct the village distances of the worlds to the distances of random seeds.

    Both arguments have the distance to the nearest village piece. The last distance band includes the random seeds
    without a village, because a village past the generated world doesn't have an effect on the world.
    """
    BAND_ENDS = (64, 128, 192, math.inf)
    worlds = np.asarray(site_blocks, dtype=np.float64)
    weights = np.zeros(len(worlds), dtype=np.float32)
    band_start = -1.0
    for band_end in BAND_ENDS:
        in_band = (worlds > band_start) & (worlds <= band_end)
        random_share = ((random_site_blocks > band_start) & (random_site_blocks <= band_end)).mean()
        weights[in_band] = random_share / max(1, in_band.sum())
        band_start = band_end
    return weights


def storeWorldSample(sample: WorldSample, sample_path: Path) -> None:
    np.savez_compressed(sample_path, **{field.name: getattr(sample, field.name) for field in fields(WorldSample)})


def readWorldSample(sample_path: Path) -> WorldSample:
    """
    Raises:
        CorpusError: the file doesn't exist, or doesn't have the values.
    """
    try:
        with np.load(sample_path) as columns:
            return WorldSample(**{field.name: columns[field.name] for field in fields(WorldSample)})
    except (OSError, ValueError, KeyError) as exc:
        raise CorpusError(f'could not read the world sample {sample_path}: {exc}') from exc


### vocabulary #########################################################################################################

# name of the item values behind `WorldSample.loot_values`
LOOT_TABLE = 'meowgate'


@dataclass(frozen=True)
class WorldSample:
    """The first axis of `weights`, `clay_blocks`, `loot_values`, and `vein_blocks` is the seed."""

    seeds: NDArray[np.int64]
    weights: NDArray[np.float32]
    # a column for each radius in chunks from 0 on
    clay_blocks: NDArray[np.uint32]
    loot_values: NDArray[np.float32]
    mixes: NDArray[np.str_]
    # a column for each mix. The highest number of the type means that the world doesn't have the vein
    vein_blocks: NDArray[np.uint16]
    item_keys: NDArray[np.str_]
    # an element for each item in each chest
    chest_seed_indexes: NDArray[np.uint16]
    chest_item_indexes: NDArray[np.uint16]
    chest_distances: NDArray[np.uint8]
    chest_item_counts: NDArray[np.uint16]
