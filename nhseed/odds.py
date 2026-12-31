"""Estimate the share of random seeds that match a condition.

    Odds(match=PassRate(share=0.00027, low=0.00015, high=0.00049), ..., checked_seeds=36200, labels_without_data=())

The odds of the sites, such as a smeltery, come from corpora. A rare condition has few matching seeds in a corpus, so a
count alone changes in large steps with a limit. The estimate has two parts, and both change in small steps:
- for each filter alone, the share of the seeds inside the limit
- the count of the seeds inside all the limits

The product of the shares counts as `_PRIOR_PASSES` passes beside the count. The product is a good estimate for filters
that don't depend on each other, and the count corrects the product for filters that do.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace

import numpy as np

from nhseed import conditions, corpus, estimates, item_rates, world_sample
from nhseed.corpus import BIOME_REACH_BLOCKS, REACH_BLOCKS, Corpus
from nhseed.estimates import MeasuredShare, PassRate
from nhseed.item_rates import ItemRates
from nhseed.vocabulary import (
    BiomePairFilter,
    ChestStageFilter,
    Condition,
    CovenCircleFilter,
    LimitKind,
    PrefilterFilter,
    ReportFilter,
    StructureChestFilter,
    StructureListFilter,
    VillagePieceFilter,
)
from nhseed.world_sample import WorldSample


# `spikes/phase3/check_odds.py` has about the same error for values from 1 to 10
_PRIOR_PASSES = 3


def readOddsData(pack_version: str | None, world_type: str) -> OddsData | None:
    """Return null when the app doesn't have data for the pack version and the world type.

    Raises:
        CorpusError: a file is damaged.
    """
    corpus_paths = corpus.listCorpusPaths(pack_version, world_type)
    if not corpus_paths:
        return None
    folder = corpus_paths[0].parent
    return OddsData(
        corpora=tuple(corpus.readCorpus(path) for path in corpus_paths),
        item_rates=item_rates.readItemRates(folder / 'chests.npz'),
        world_sample=world_sample.readWorldSample(folder / 'worlds.npz'),
    )


def estimateOdds(data: OddsData, condition: Condition) -> Odds:
    """The rates are for the filters with data. At least one corpus is from a run without a gate."""
    filters = conditions.listFilters(condition)
    measured = [entry for entry in filters if _hasData(data, entry)]
    before_generation = [entry for entry in measured if not isinstance(entry, ReportFilter)]
    return Odds(
        match=_estimateRate(data, measured),
        generated=_estimateRate(data, conditions.widenLimits(before_generation)),
        checked_seeds=sum(sample.checked_seeds for sample in data.corpora if _hasValues(sample, _listSites(measured))),
        labels_without_data=tuple(entry.label for entry in filters if entry not in measured),
    )


def _hasData(data: OddsData, entry: AnyFilter) -> bool:
    if isinstance(entry, PrefilterFilter):
        return any(corpus.selectValues(sample, entry) is not None for sample in data.corpora if not sample.gates)
    return _measureContents(data, entry) is not None


def _measureContents(data: OddsData, entry: ChestStageFilter | ReportFilter) -> MeasuredShare | None:
    if isinstance(entry, StructureChestFilter):
        return item_rates.measureShare(data.item_rates, entry)
    if isinstance(entry, StructureListFilter):
        return item_rates.measureListShare(data.item_rates, entry)
    return world_sample.measureShare(data.world_sample, entry)


def _listSites(filters: Iterable[AnyFilter]) -> list[PrefilterFilter]:
    return [entry for entry in filters if isinstance(entry, PrefilterFilter)]


def _estimateRate(data: OddsData, filters: Sequence[AnyFilter]) -> PassRate:
    """The contents of chests and the ground don't depend on the sites in the samples, so the shares are multiplied."""
    # variance of the ratio between the measured share and the share in the target pack
    CONTENTS_VARIANCE = 0.04
    contents = [
        measured
        for entry in filters
        if not isinstance(entry, PrefilterFilter) and (measured := _measureContents(data, entry)) is not None
    ]
    shares = [_estimateSiteShare(data.corpora, _listSites(filters)), *contents]
    share = math.prod(measured.share for measured in shares)
    if share == 0:
        highest = [measured.share or estimates.estimatePassRate(0, measured.passes).high for measured in shares]
        return PassRate(share=0.0, low=0.0, high=math.prod(highest))
    variance = sum(1 / measured.passes for measured in shares) + CONTENTS_VARIANCE * len(contents)
    if variance == 0:
        return PassRate(share, low=share, high=share)
    return estimates.estimatePassRate(1 / variance, 1 / variance / share)


def _estimateSiteShare(corpora: Sequence[Corpus], filters: Sequence[PrefilterFilter]) -> MeasuredShare:
    if not filters:
        return MeasuredShare(share=1, passes=math.inf)
    near_filters = [_limitToBiomeReach(entry) for entry in filters]
    random_corpora = [sample for sample in corpora if not sample.gates]
    usable = [sample for sample in random_corpora if _hasValues(sample, near_filters)]
    gated = next((sample for sample in corpora if sample.gates and _hasValues(sample, near_filters)), None)
    random_seeds = sum(sample.checked_seeds for sample in usable)
    expected_share = math.prod(_measureShare(random_corpora, entry) for entry in near_filters)
    if expected_share == 0:
        return MeasuredShare(share=0, passes=sum(sample.checked_seeds for sample in random_corpora))

    if gated is None:
        passes = sum(_countPasses(sample, near_filters) for sample in usable)
        parts = [_combine(passes, random_seeds, expected_share)]
    else:
        # The search checked more seeds than the calibration sweeps, but only inside the gates. The seeds inside the
        # gates and the seeds outside the gates are therefore two separate estimates.
        inside_filters = _addGates(near_filters, gated.gates)
        inside_random = sum(_countPasses(sample, near_filters, gated.gates) for sample in usable)
        outside_random = sum(_countPasses(sample, near_filters) for sample in usable) - inside_random
        inside_share = math.prod(_measureShare(random_corpora, entry) for entry in inside_filters)
        parts = [
            _combine(
                inside_random + _countPasses(gated, near_filters),
                random_seeds + gated.checked_seeds,
                inside_share,
            ),
            _combine(outside_random, random_seeds, expected_share - inside_share),
        ]
    share = sum(part.share for part in parts)
    growth = math.prod(_computeBiomeGrowth(entry) for entry in filters)
    return MeasuredShare(min(1.0, share * growth), passes=share**2 / sum(part.variance for part in parts))


def _combine(passes: float, seeds: int, expected_share: float) -> _ShareEstimate:
    if expected_share <= 0:
        return _ShareEstimate(0, 0)
    effective_seeds = seeds + _PRIOR_PASSES / expected_share
    share = (passes + _PRIOR_PASSES) / effective_seeds
    return _ShareEstimate(share, share / effective_seeds)


def _measureShare(random_corpora: Sequence[Corpus], entry: PrefilterFilter) -> float:
    """Return the share of random seeds inside the limit of one filter."""
    TAIL_SEEDS = 10
    values = np.concatenate(
        [column for sample in random_corpora if (column := corpus.selectValues(sample, entry)) is not None],
    )
    limit = entry.limit.value
    if entry.limit.kind is LimitKind.AT_LEAST:
        return float((values >= limit).mean())

    # The count of sites inside a circle grows with the area, so the share of a short distance comes from the area.
    nearest = np.sort(values)[:TAIL_SEEDS]
    tail_blocks = min(int(nearest[-1]), REACH_BLOCKS)
    if limit >= tail_blocks:
        return float((values <= limit).mean())
    return float((values <= tail_blocks).mean()) * (limit / tail_blocks) ** 2


def _addGates(filters: Sequence[PrefilterFilter], gates: Sequence[PrefilterFilter]) -> list[PrefilterFilter]:
    """Return the filters of the seeds that are inside both the limits and the gates."""
    narrowed = list(filters)
    for gate in gates:
        indexes = [index for index, entry in enumerate(filters) if _hasSitesOf(gate, entry)]
        if not indexes:
            narrowed.append(gate)
        for index in indexes:
            narrowed[index] = _limitTo(narrowed[index], gate.limit.value)
    return narrowed


def _hasSitesOf(gate: PrefilterFilter, entry: PrefilterFilter) -> bool:
    """Check that each site of the filter is a site of the gate too."""
    if isinstance(gate, VillagePieceFilter) and isinstance(entry, VillagePieceFilter):
        return set(entry.pieces) <= set(gate.pieces)
    if isinstance(gate, CovenCircleFilter) and isinstance(entry, CovenCircleFilter):
        return entry.dry_biome or not gate.dry_biome
    return type(gate) is type(entry)


def _limitToBiomeReach(entry: PrefilterFilter) -> PrefilterFilter:
    return _limitTo(entry, BIOME_REACH_BLOCKS) if isinstance(entry, BiomePairFilter) else entry


def _computeBiomeGrowth(entry: PrefilterFilter) -> float:
    # The measured share grows about linearly up to `BIOME_REACH_BLOCKS`. The growth at longer distances is an
    # assumption.
    return max(1.0, entry.limit.value / BIOME_REACH_BLOCKS) if isinstance(entry, BiomePairFilter) else 1.0


def _limitTo(entry: PrefilterFilter, longest_blocks: int) -> PrefilterFilter:
    blocks = min(entry.limit.value, longest_blocks)
    return replace(entry, limit=replace(entry.limit, value=blocks, near_miss_value=blocks))


def _hasValues(sample: Corpus, filters: Sequence[PrefilterFilter]) -> bool:
    return all(corpus.selectValues(sample, entry) is not None for entry in filters)


def _countPasses(
    sample: Corpus,
    filters: Sequence[PrefilterFilter],
    gates: Sequence[PrefilterFilter] = (),
) -> float:
    """Return the mean count for limits a little below and above the limits of the filters.

    One seed at a limit changes the count by 1, and the mean by a part of 1.
    """
    LIMIT_SHIFTS = (-1.0, -0.75, -0.5, -0.25, 0.0, 0.25, 0.5, 0.75, 1.0)
    counts = [
        corpus.checkFilters(sample, [*(_shiftLimit(entry, shift) for entry in filters), *gates]).sum()
        for shift in LIMIT_SHIFTS
    ]
    return float(np.mean(counts))


def _shiftLimit(entry: PrefilterFilter, shift: float) -> PrefilterFilter:
    LONGEST_SHIFT_SHARE = 0.1
    if entry.limit.kind is LimitKind.AT_LEAST:
        return entry
    # a corpus doesn't have the distances past the reach
    reach_blocks = BIOME_REACH_BLOCKS if isinstance(entry, BiomePairFilter) else REACH_BLOCKS
    longest_shift = min(entry.limit.value * LONGEST_SHIFT_SHARE, reach_blocks - entry.limit.value)
    blocks = round(entry.limit.value + shift * longest_shift)
    return replace(entry, limit=replace(entry.limit, value=blocks, near_miss_value=blocks))


### vocabulary #########################################################################################################


AnyFilter = PrefilterFilter | ChestStageFilter | ReportFilter


@dataclass(frozen=True)
class OddsData:
    corpora: tuple[Corpus, ...]
    item_rates: ItemRates
    world_sample: WorldSample


@dataclass(frozen=True)
class Odds:
    # seeds inside the limits
    match: PassRate
    # the near misses of the filters before the full generation get a full generation too
    generated: PassRate
    checked_seeds: int
    # the rates are for the other filters
    labels_without_data: tuple[str, ...]


@dataclass(frozen=True)
class _ShareEstimate:
    share: float
    variance: float
