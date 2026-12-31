"""Choose the next server to start from the waiting work and the free RAM."""

from __future__ import annotations

import math

from nhseed.vocabulary import RamForecast, ResourceLimits, ServerKind, Workload


def computeBatchSeeds(seed_count: int, max_servers: int) -> int:
    """Return the batch size at which each server runs the same number of batches."""
    # matches wait for a free server, and a batch of slow filters takes 0.4 s per seed
    MAX_BATCH_SEEDS = 2500
    rounds = math.ceil(seed_count / (max_servers * MAX_BATCH_SEEDS))
    return max(1, math.ceil(seed_count / max(1, rounds * max_servers)))


def computeWarmServers(waiting_worlds: float, booted_servers: int) -> int:
    # A boot takes about 90 s, and a world about 8 s. A server for fewer worlds finishes after the booted servers.
    WORLDS_PER_LATE_SERVER = 15
    WORLDS_PER_SERVER = 2
    return math.ceil(waiting_worlds / (WORLDS_PER_LATE_SERVER if booted_servers else WORLDS_PER_SERVER))


def chooseNextServer(workload: Workload, ram: RamForecast, limits: ResourceLimits) -> ServerKind | None:
    """Return null when a further server doesn't have work, or would exceed a limit."""
    running_servers = workload.prefilter_servers + workload.warm_servers
    if running_servers >= limits.max_servers:
        return None
    if ram.available - ram.unclaimed - ram.per_server < limits.ram_reserve:
        return None

    # when seeds wait for full generation and two or more servers fit, one place stays free for full generation
    max_prefilter_servers = max(1, limits.max_servers - (workload.waiting_survivors > 0))
    if workload.waiting_batches > 0 and workload.prefilter_servers < max_prefilter_servers:
        return ServerKind.PREFILTER
    if workload.warm_servers < computeWarmServers(workload.waiting_survivors, workload.booted_warm_servers):
        return ServerKind.WARM
    return None
