"""Estimate the pass rate of a condition, and the time to find one match."""

from __future__ import annotations

import math
from dataclasses import dataclass


def estimatePassRate(passes: float, seeds: float) -> PassRate:
    """Return the 95% Wilson interval. When `passes` is 0, the upper end is from the rule of three."""
    Z_95 = 1.959964
    if passes == 0:
        return PassRate(share=0.0, low=0.0, high=min(1.0, 3 / seeds))
    share = passes / seeds
    centre = share + Z_95**2 / (2 * seeds)
    margin = Z_95 * math.sqrt(share * (1 - share) / seeds + Z_95**2 / (4 * seeds**2))
    scale = 1 + Z_95**2 / seeds
    return PassRate(share, low=(centre - margin) / scale, high=min(1.0, (centre + margin) / scale))


def estimateMatchTime(
    match_rate: PassRate,
    generated_share: float,
    prefilter_seconds_per_seed: float,
    warm_seconds_per_seed: float,
) -> MatchTime:
    """Return the server time to find one match. The time doesn't include the boot of a server.

    Args:
        generated_share: share of the seeds that get a full generation.
    """
    seconds_per_seed = prefilter_seconds_per_seed + generated_share * warm_seconds_per_seed
    return MatchTime(
        shortest_seconds=seconds_per_seed / match_rate.high,
        longest_seconds=seconds_per_seed / match_rate.low if match_rate.low else math.inf,
    )


### vocabulary #########################################################################################################


@dataclass(frozen=True)
class MeasuredShare:
    share: float
    # the count of passes with the same relative error. For the share 0, the count of the checked seeds
    passes: float


@dataclass(frozen=True)
class PassRate:
    share: float
    low: float
    high: float


@dataclass(frozen=True)
class MatchTime:
    shortest_seconds: float
    # infinite when the lower end of the pass rate is 0
    longest_seconds: float
