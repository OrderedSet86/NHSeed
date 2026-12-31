"""Test the choice of the next server."""

from __future__ import annotations

from dataclasses import replace

from hypothesis import given
from hypothesis import strategies as st

from nhseed import server_plan
from nhseed.vocabulary import ByteCount, RamForecast, ResourceLimits, ServerKind, Workload


counts = st.integers(min_value=0, max_value=50)
byte_counts = st.integers(min_value=0, max_value=2**37).map(ByteCount)
workloads = st.builds(Workload, counts, counts, counts, counts, counts)
forecasts = st.builds(RamForecast, byte_counts, byte_counts, byte_counts)
limits_strategy = st.builds(ResourceLimits, byte_counts, st.integers(min_value=1, max_value=8))


@given(workloads, forecasts, limits_strategy)
def testStartNeverExceedsALimit(workload: Workload, ram: RamForecast, limits: ResourceLimits) -> None:
    if server_plan.chooseNextServer(workload, ram, limits) is None:
        return
    assert workload.prefilter_servers + workload.warm_servers < limits.max_servers
    assert ram.available - ram.unclaimed - ram.per_server >= limits.ram_reserve


@given(st.integers(min_value=1, max_value=50), st.integers(min_value=1, max_value=50), limits_strategy)
def testWaitingWorkStartsAServerOnAnIdleComputer(batches: int, survivors: int, limits: ResourceLimits) -> None:
    per_server = ByteCount(1)
    ram = RamForecast(ByteCount(limits.ram_reserve + per_server), ByteCount(0), per_server)
    assert server_plan.chooseNextServer(Workload(batches, 0, 0, 0, 0), ram, limits) is ServerKind.PREFILTER
    assert server_plan.chooseNextServer(Workload(0, survivors, 0, 0, 0), ram, limits) is ServerKind.WARM


def testFurtherWarmServerNeedsMoreWorldsAfterABoot() -> None:
    ram = RamForecast(ByteCount(100), ByteCount(0), ByteCount(1))
    limits = ResourceLimits(ByteCount(0), 3)
    booting = Workload(0, 13, 0, 1, 0)
    assert server_plan.chooseNextServer(booting, ram, limits) is ServerKind.WARM
    assert server_plan.chooseNextServer(replace(booting, booted_warm_servers=1), ram, limits) is None
