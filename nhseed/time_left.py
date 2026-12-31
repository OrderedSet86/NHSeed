"""Estimate the time until the end of a search from the work that is left for the servers."""

from __future__ import annotations

import heapq

from nhseed import server_plan
from nhseed.vocabulary import RemainingWork


def estimateSecondsLeft(work: RemainingWork) -> float:
    idle_slots = max(0, work.max_servers - len(work.prefilter_seconds) - len(work.warm_seconds))
    # time until each server slot is free
    slots = [*work.prefilter_seconds, *([0.0] * idle_slots)] or [min(work.warm_seconds)]
    heapq.heapify(slots)
    for batch_seconds in work.batch_seconds:
        heapq.heapreplace(slots, slots[0] + work.boot_seconds + batch_seconds)
    return max(*slots, *work.warm_seconds, _estimateGenerationEnd(work, slots))


def _estimateGenerationEnd(work: RemainingWork, slots: list[float]) -> float:
    if work.expected_worlds == 0:
        return 0
    server_count = max(
        len(work.warm_seconds),
        server_plan.computeWarmServers(work.expected_worlds, work.booted_warm_servers),
    )
    starts = sorted([*work.warm_seconds, *(slot + work.boot_seconds for slot in slots)])[:server_count]
    return (sum(starts) + work.expected_worlds * work.world_seconds) / len(starts)
