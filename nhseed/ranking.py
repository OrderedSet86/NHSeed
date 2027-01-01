"""Compare measured values with limits, and rank matches."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import NamedTuple

from nhseed import conditions
from nhseed.vocabulary import Condition, Finding, Limit, LimitKind, Seed, SeedMatch


def insideLimit(limit: Limit, value: float) -> bool:
    return computeRatio(limit, value) <= 1


def insideNearMissBand(limit: Limit, value: float) -> bool:
    match limit.kind:
        case LimitKind.AT_MOST:
            return value <= limit.near_miss_value
        case LimitKind.AT_LEAST:
            return value >= limit.near_miss_value


def isRejected(condition: Condition, findings: Iterable[Finding | None]) -> bool:
    return _countMisses(condition, findings, insideNearMissBand) > condition.allowed_misses


def isNearMiss(condition: Condition, match: SeedMatch) -> bool:
    return _countMisses(condition, match.findings, insideLimit) > condition.allowed_misses


def _countMisses(
    condition: Condition,
    findings: Iterable[Finding | None],
    inside: Callable[[Limit, float], bool],
) -> int:
    return sum(
        finding is None or not inside(entry.limit, finding.value)
        for entry, finding in zip(conditions.listFilters(condition), findings, strict=False)
    )


def buildRankKey(condition: Condition, match: SeedMatch) -> RankKey:
    """`match` can lack the findings of the later stages."""
    # a place outside the scan is farther away than each place in the scan
    NOT_FOUND_RATIO = 1000
    ratios = [
        NOT_FOUND_RATIO if finding is None else computeRatio(entry.limit, finding.value)
        for entry, finding in zip(conditions.listFilters(condition), match.findings, strict=False)
    ]
    return RankKey(
        near_miss=isNearMiss(condition, match),
        missed_limits=sum(ratio > 1 for ratio in ratios),
        negative_loot_value=-match.loot_value,
        overshoot=sum(max(0, ratio - 1) for ratio in ratios),
        ratio_sum=sum(ratios),
        seed=match.seed,
    )


def computeRatio(limit: Limit, value: float) -> float:
    # two infinite sums in `RankKey` are equal, even when the other ratios of the seeds differ
    LEAST_VALUE = 0.001
    match limit.kind:
        case LimitKind.AT_MOST:
            return value / limit.value
        case LimitKind.AT_LEAST:
            return limit.value / max(value, LEAST_VALUE)


### vocabulary #########################################################################################################


class RankKey(NamedTuple):
    """The best match has the lowest key.

    Blocks and counts don't have a common unit, so the key has ratios to the limits. A distance of 237 blocks with a
    limit of 200 blocks has the ratio 1.185, and the overshoot 0.185.
    """

    near_miss: bool
    missed_limits: int
    negative_loot_value: float
    overshoot: float
    ratio_sum: float
    seed: Seed
