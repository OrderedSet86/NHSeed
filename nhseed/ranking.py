"""Compare measured values with limits, and rank matches."""

from __future__ import annotations

import math
from typing import NamedTuple

from nhseed import conditions
from nhseed.vocabulary import Condition, Limit, LimitKind, Seed, SeedMatch


def insideLimit(limit: Limit, value: float) -> bool:
    return computeRatio(limit, value) <= 1


def insideNearMissBand(limit: Limit, value: float) -> bool:
    match limit.kind:
        case LimitKind.AT_MOST:
            return value <= limit.near_miss_value
        case LimitKind.AT_LEAST:
            return value >= limit.near_miss_value


def buildRankKey(condition: Condition, match: SeedMatch) -> RankKey:
    """`match` can lack the findings of the later stages."""
    ratios = [
        computeRatio(entry.limit, finding.value)
        for entry, finding in zip(conditions.listFilters(condition), match.findings, strict=False)
    ]
    return RankKey(
        missed_limits=sum(ratio > 1 for ratio in ratios),
        negative_loot_value=-match.loot_value,
        overshoot=sum(max(0, ratio - 1) for ratio in ratios),
        ratio_sum=sum(ratios),
        seed=match.seed,
    )


def computeRatio(limit: Limit, value: float) -> float:
    match limit.kind:
        case LimitKind.AT_MOST:
            return value / limit.value
        case LimitKind.AT_LEAST:
            return limit.value / value if value else math.inf


### vocabulary #########################################################################################################


class RankKey(NamedTuple):
    """The best match has the lowest key.

    Blocks and counts don't have a common unit, so the key has ratios to the limits. A distance of 237 blocks with a
    limit of 200 blocks has the ratio 1.185, and the overshoot 0.185.
    """

    missed_limits: int
    negative_loot_value: float
    overshoot: float
    ratio_sum: float
    seed: Seed
