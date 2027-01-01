"""Start servers while RAM is free, give seeds to the servers, and collect the results."""

from __future__ import annotations

import heapq
import logging
import math
import statistics
import threading
import time
from collections import Counter, deque
from collections.abc import Callable, Mapping
from itertools import count
from pathlib import Path
from typing import Any

from nhseed import client_mods, host, measures, ranking, server_files, server_plan, time_left
from nhseed.closest import ClosestSeeds
from nhseed.search_folder import SearchFolder
from nhseed.server_process import HEAP_GIB, ServerProcess
from nhseed.vocabulary import (
    ByteCount,
    PrefilterBatch,
    PrefilterRunTime,
    PrefilterStage,
    RamForecast,
    RemainingWork,
    ResourceLimits,
    SearchProgress,
    SearchSpeed,
    SearchSummary,
    Seed,
    SeedMatch,
    ServerCrashError,
    ServerKind,
    ServerSpec,
    Workload,
)
from nhseed.workers import PrefilterWorker, WarmWorker


LOG = logging.getLogger(__name__)

_GIB = 1024**3
_CHEST_BATCH_SEEDS = 50


class Scheduler:
    def __init__(
        self,
        folder: SearchFolder,
        servers_dir: Path,
        java: Path,
        limits: ResourceLimits,
        stop_requested: threading.Event | None = None,
        earlier_speed: SearchSpeed | None = None,
        measure_routemap_ram: Callable[[], ByteCount] = lambda: ByteCount(0),
    ) -> None:
        """The time left comes from `earlier_speed` until the first measurement.

        `measure_routemap_ram()` returns the RAM that stays free for the server of a routemap.
        """
        # the JVM uses memory outside the heap too
        FIRST_RAM_ESTIMATE_GIB = HEAP_GIB + 2
        self._folder = folder
        self._servers_dir = servers_dir
        self._java = java
        # another thread can replace the limits during a search
        self.limits = limits
        self._stop_requested = stop_requested or threading.Event()
        self._needs_chest_stage = measures.needsChestStage(folder.condition)
        # seeds that pass the filters of the finished stages
        self._candidates: dict[Seed, SeedMatch] = {}
        # candidates that aren't in a chest batch yet
        self._waiting_for_chests: list[Seed] = []
        self._chest_checked_seeds: set[Seed] = set()
        # seeds that pass each filter
        self._matches: dict[Seed, SeedMatch] = {}
        self._closest = ClosestSeeds(folder.condition)
        self._generated_seeds = 0
        self._checked_seeds: set[Seed] = set()
        # heap of the candidates without a report
        self._survivors: list[ranking.RankKey] = []
        self._failed_seeds: list[Seed] = []
        self._crashes_by_seed: Counter[Seed] = Counter()
        self._crashes_without_result = 0
        self._crash_log: Path | None = None
        self._excluded_mods = client_mods.listExcludedMods(servers_dir / 'template')
        self._prefilter_workers: list[PrefilterWorker] = []
        self._warm_workers: list[WarmWorker] = []
        self._run_times: dict[PrefilterStage, list[PrefilterRunTime]] = {stage: [] for stage in PrefilterStage}
        self._warm_seconds: list[float] = []
        self._boot_seconds: list[float] = []
        self._earlier_speed = earlier_speed or SearchSpeed(None, None)
        self._measure_routemap_ram = measure_routemap_ram
        self._ram_per_server = ByteCount(FIRST_RAM_ESTIMATE_GIB * _GIB)

        folder.deleteUnfinishedReports()
        for stage in PrefilterStage:
            for row in folder.readEarlierRows(stage):
                self._recordRow(stage, row)
        self._waiting_for_chests = [seed for seed in self._waiting_for_chests if seed not in self._chest_checked_seeds]
        unchecked_seeds = [seed for seed in folder.seeds if seed not in self._checked_seeds]
        batch_seeds = server_plan.computeBatchSeeds(len(unchecked_seeds), limits.max_servers)
        self._batches = deque(self._createBatches(PrefilterStage.SITES, unchecked_seeds, batch_seeds))
        # another thread can read the progress during a search
        self.progress = self._describeProgress()

    def run(self) -> SearchSummary:
        """Return when each seed has a result, or after a stop request.

        Raises:
            ServerCrashError: servers stop repeatedly without a result.
            ServerSetupError: a server doesn't start.
        """
        POLL_SECONDS = 0.25
        PROGRESS_SECONDS = 1
        LOG_SECONDS = 15
        next_progress = next_log = time.monotonic()
        try:
            while not (self._finished() or self._stop_requested.is_set()):
                self._recordBoots()
                self._collectRows()
                self._collectReports()
                self._removeStoppedServers()
                self._queueChestBatches()
                self._stopSpareServers()
                self._assignSeeds()
                self._startServer()
                if time.monotonic() >= next_progress:
                    self.progress = self._describeProgress()
                    next_progress = time.monotonic() + PROGRESS_SECONDS
                if time.monotonic() >= next_log:
                    self._logProgress()
                    next_log = time.monotonic() + LOG_SECONDS
                time.sleep(POLL_SECONDS)
            # the seeds of the running servers aren't in the queues
            finished = self._finished()
        finally:
            for server in self._listServers():
                server.stop()
            self._prefilter_workers.clear()
            self._warm_workers.clear()
            self.progress = self._describeProgress()
        self._logProgress()
        return SearchSummary(self.progress.matches, tuple(self._failed_seeds), self._measureSpeed(), finished)

    def _createBatches(self, stage: PrefilterStage, seeds: list[Seed], batch_seeds: int) -> list[PrefilterBatch]:
        return [
            self._folder.createBatch(stage, seeds[start : start + batch_seeds])
            for start in range(0, len(seeds), batch_seeds)
        ]

    def _queueChestBatches(self) -> None:
        """Wait for a full batch while `SITES` runs, because the boot of a server takes as long as 40 seeds."""
        # a server writes the last result of a batch of this size after 5 minutes
        MAX_LAST_BATCH_SEEDS = 150
        unfinished_stages = [batch.stage for batch in self._batches]
        unfinished_stages += [worker.stage for worker in self._prefilter_workers]
        waiting = self._waiting_for_chests
        batch_seeds, partial_batch_seeds = _CHEST_BATCH_SEEDS, len(waiting) % _CHEST_BATCH_SEEDS
        if PrefilterStage.SITES not in unfinished_stages:
            share = math.ceil(len(waiting) / self.limits.max_servers)
            batch_seeds, partial_batch_seeds = min(MAX_LAST_BATCH_SEEDS, max(_CHEST_BATCH_SEEDS, share)), 0
        queued_seeds = len(waiting) - partial_batch_seeds
        self._batches.extend(self._createBatches(PrefilterStage.CHESTS, waiting[:queued_seeds], batch_seeds))
        self._waiting_for_chests = waiting[queued_seeds:]

    def _finished(self) -> bool:
        generating = any(worker.seed is not None for worker in self._warm_workers)
        waiting = self._batches or self._waiting_for_chests or self._survivors
        return not (waiting or self._prefilter_workers or generating)

    def _listServers(self) -> list[ServerProcess]:
        prefilter_servers = [worker.server for worker in self._prefilter_workers]
        return prefilter_servers + [worker.server for worker in self._warm_workers]

    def _recordBoots(self) -> None:
        for server in self._listServers():
            if server.boot_seconds is None and server.booted():
                self._boot_seconds.append(server.measureAge())

    def _collectRows(self) -> None:
        for worker in self._prefilter_workers:
            for row in worker.readNewRows():
                self._recordRow(worker.stage, row)
                self._crashes_without_result = 0

    def _recordRow(self, stage: PrefilterStage, row: Mapping[str, Any]) -> None:
        match stage:
            case PrefilterStage.SITES:
                self._recordSites(row)
            case PrefilterStage.CHESTS:
                self._recordChests(row)

    def _recordSites(self, row: Mapping[str, Any]) -> None:
        seed = Seed(row['seed'])
        if seed in self._checked_seeds:
            return
        self._checked_seeds.add(seed)
        dry_biomes = self._folder.readDryBiomes()
        candidate = measures.matchRow(self._folder.condition, row, dry_biomes)
        if candidate is None:
            self._closest.recordSites(row, dry_biomes)
            return
        self._candidates[seed] = candidate
        if self._needs_chest_stage:
            self._waiting_for_chests.append(seed)
        else:
            self._queueGeneration(seed)

    def _recordChests(self, row: Mapping[str, Any]) -> None:
        seed = Seed(row['seed'])
        if seed in self._chest_checked_seeds:
            return
        self._chest_checked_seeds.add(seed)
        candidate = measures.matchChests(self._folder.condition, self._candidates[seed], row)
        if candidate is None:
            self._closest.recordChests(self._candidates.pop(seed), row)
            return
        self._candidates[seed] = candidate
        self._queueGeneration(seed)

    def _queueGeneration(self, seed: Seed) -> None:
        if self._folder.buildReportPath(seed).exists():
            self._recordReport(seed)
        else:
            self._queueSurvivor(seed)

    def _queueSurvivor(self, seed: Seed) -> None:
        heapq.heappush(self._survivors, ranking.buildRankKey(self._folder.condition, self._candidates[seed]))

    def _recordReport(self, seed: Seed) -> None:
        report_path = self._folder.buildReportPath(seed)
        match = measures.matchReport(self._folder.condition, self._candidates[seed], report_path)
        self._generated_seeds += 1
        if match is None:
            self._closest.recordReport(self._candidates[seed], report_path)
        else:
            self._matches[seed] = match

    def _collectReports(self) -> None:
        for worker in self._warm_workers:
            outcome = worker.collectFinishedSeed()
            if outcome is None:
                continue
            self._crashes_without_result = 0
            if outcome.error is None:
                self._warm_seconds.append(outcome.seconds)
                self._recordReport(outcome.seed)
                LOG.debug('seed.generated', extra={'seed': outcome.seed, 'seconds': outcome.seconds})
            else:
                self._recordFailure(outcome.seed, outcome.error)

    def _recordFailure(self, seed: Seed, reason: str) -> None:
        self._failed_seeds.append(seed)
        self._folder.storeFailure(seed, reason)
        LOG.warning('seed.failed', extra={'seed': seed, 'reason': reason})

    def _removeStoppedServers(self) -> None:
        """Queue the unfinished seeds of a stopped or stalled server again."""
        MAX_CRASHES_PER_SEED = 2
        for prefilter_worker in list(self._prefilter_workers):
            if not _stoppedOrStalled(prefilter_worker.server):
                continue
            # the server can write rows between the last read and the exit
            for row in prefilter_worker.readNewRows():
                self._recordRow(prefilter_worker.stage, row)
            self._prefilter_workers.remove(prefilter_worker)
            run_time = prefilter_worker.readRunTime()
            if run_time is not None:
                self._run_times[prefilter_worker.stage].append(run_time)
            if prefilter_worker.unfinished_seeds:
                unfinished_seeds = list(prefilter_worker.unfinished_seeds)
                self._batches.extend(
                    self._createBatches(prefilter_worker.stage, unfinished_seeds, len(unfinished_seeds)),
                )
                self._countCrash(prefilter_worker.server)

        for warm_worker in list(self._warm_workers):
            if not _stoppedOrStalled(warm_worker.server):
                continue
            self._warm_workers.remove(warm_worker)
            seed = warm_worker.seed
            if seed is not None:
                self._crashes_by_seed[seed] += warm_worker.server.booted()
                if self._crashes_by_seed[seed] < MAX_CRASHES_PER_SEED:
                    self._queueSurvivor(seed)
                else:
                    self._recordFailure(seed, f'the server crashed. See {warm_worker.server.log_path}')
            self._countCrash(warm_worker.server)

    def _countCrash(self, server: ServerProcess) -> None:
        MAX_CRASHES_WITHOUT_RESULT = 3
        template_dir = self._servers_dir / 'template'
        excluded_mod = client_mods.excludeCrashedMod(template_dir, server.log_path)
        if excluded_mod is not None:
            self._excluded_mods = client_mods.listExcludedMods(template_dir)
            LOG.warning('mod.excluded', extra={'mod': excluded_mod, 'log': str(server.log_path)})
            return
        self._crashes_without_result += 1
        self._crash_log = server.log_path
        LOG.warning('server.crashed', extra={'log': str(server.log_path)})
        if self._crashes_without_result >= MAX_CRASHES_WITHOUT_RESULT:
            raise ServerCrashError(
                f'servers crashed {self._crashes_without_result} times in a row without a result. '
                f'See {server.log_path}',
            )

    def _stopSpareServers(self) -> None:
        """Stop warm servers without further seeds, and one warm server when the free RAM is below the reserve."""
        ram_is_short = host.measureAvailableRam() - self._measure_routemap_ram() < self.limits.ram_reserve
        if ram_is_short and self._warm_workers and not any(worker.draining for worker in self._warm_workers):
            self._warm_workers[-1].draining = True
            LOG.info('server.draining', extra={'reason': 'free RAM is below the reserve'})

        more_seeds_expected = bool(
            self._survivors or self._batches or self._waiting_for_chests or self._prefilter_workers,
        )
        for worker in list(self._warm_workers):
            if worker.seed is None and (worker.draining or not more_seeds_expected):
                self._warm_workers.remove(worker)
                worker.server.stop()

    def _assignSeeds(self) -> None:
        for worker in self._warm_workers:
            if worker.seed is not None or worker.draining:
                continue
            if self._survivors:
                worker.startSeed(heapq.heappop(self._survivors).seed)
            else:
                worker.server.resetStallClock()

    def _startServer(self) -> None:
        FIRST_PORT = 25700
        # free_port() of make-routemap.py tests this many ports from the preferred port on
        PORTS_PER_SERVER = 20
        kind = server_plan.chooseNextServer(self._describeWorkload(), self._forecastRam(), self.limits)
        if kind is None:
            return

        used_numbers = {worker.number for worker in self._prefilter_workers}
        used_numbers |= {worker.number for worker in self._warm_workers}
        number = next(candidate for candidate in count() if candidate not in used_numbers)
        server_dir = self._servers_dir / f'worker-{number}'
        server_files.copyTemplate(self._servers_dir, server_dir)
        spec = ServerSpec(
            java=self._java,
            server_dir=server_dir,
            world_type=self._folder.settings.world_type,
            preferred_port=FIRST_PORT + number * PORTS_PER_SERVER,
        )
        match kind:
            case ServerKind.PREFILTER:
                batch = self._batches.popleft()
                properties = measures.buildPrefilterProperties(self._folder.condition, batch.stage)
                worker = PrefilterWorker(number, spec, batch, properties, self._folder.logs_dir)
                self._prefilter_workers.append(worker)
            case ServerKind.WARM:
                self._warm_workers.append(WarmWorker(number, spec, self._folder))

    def _describeWorkload(self) -> Workload:
        return Workload(
            waiting_batches=len(self._batches),
            waiting_survivors=len(self._survivors),
            prefilter_servers=len(self._prefilter_workers),
            warm_servers=len(self._warm_workers),
            booted_warm_servers=self._countBootedWarmServers(),
        )

    def _countBootedWarmServers(self) -> int:
        return sum(worker.server.booted() for worker in self._warm_workers)

    def _forecastRam(self) -> RamForecast:
        used = [server.measureRam() for server in self._listServers()]
        self._ram_per_server = max(self._ram_per_server, *used, ByteCount(0))
        return RamForecast(
            available=host.measureAvailableRam(),
            unclaimed=ByteCount(self.measureUnclaimedRam() + self._measure_routemap_ram()),
            per_server=self._ram_per_server,
        )

    def measureUnclaimedRam(self) -> ByteCount:
        return ByteCount(sum(max(0, self._ram_per_server - server.measureRam()) for server in self._listServers()))

    def _measureSpeed(self) -> SearchSpeed:
        return SearchSpeed(
            prefilter_seconds_per_seed=self._measureCheckSeconds(PrefilterStage.SITES),
            warm_seconds_per_seed=statistics.mean(self._warm_seconds) if self._warm_seconds else None,
            boot_seconds=statistics.mean(self._boot_seconds) if self._boot_seconds else None,
        )

    def _estimateSecondsLeft(self) -> float | None:
        """Return null before the first measurement of the time per check."""
        USUAL_WORLD_SECONDS = 10
        CHEST_STAGE_FACTOR = 10
        USUAL_CHEST_SECONDS = 2
        site_seconds = self._measureCheckSeconds(PrefilterStage.SITES) or self._earlier_speed.prefilter_seconds_per_seed
        unchecked_seeds = len(self._folder.seeds) - len(self._checked_seeds)
        if site_seconds is None:
            if unchecked_seeds:
                return None
            site_seconds = 0
        chest_seconds = (
            self._measureCheckSeconds(PrefilterStage.CHESTS) or site_seconds * CHEST_STAGE_FACTOR or USUAL_CHEST_SECONDS
        )
        seconds_per_check = {PrefilterStage.SITES: site_seconds, PrefilterStage.CHESTS: chest_seconds}
        speed = self._measureSpeed()
        boot_seconds = self._estimateBootSeconds()
        world_seconds = speed.warm_seconds_per_seed or self._earlier_speed.warm_seconds_per_seed or USUAL_WORLD_SECONDS

        batch_seconds = [len(batch.seeds) * seconds_per_check[batch.stage] for batch in self._batches]
        chest_dropped = sum(seed not in self._candidates for seed in self._chest_checked_seeds)
        passed_sites = len(self._candidates) + chest_dropped
        expected_passes = unchecked_seeds * passed_sites / max(1, len(self._checked_seeds))
        expected_worlds = expected_passes + len(self._waiting_for_chests)
        if self._needs_chest_stage:
            batch_seconds += [expected_worlds * chest_seconds] if expected_worlds else []
            expected_worlds *= 1 - chest_dropped / max(1, len(self._chest_checked_seeds))
        return time_left.estimateSecondsLeft(
            RemainingWork(
                max_servers=self.limits.max_servers,
                prefilter_seconds=tuple(
                    worker.server.estimateBootLeft(boot_seconds)
                    + len(worker.unfinished_seeds) * seconds_per_check[worker.stage]
                    for worker in self._prefilter_workers
                ),
                warm_seconds=tuple(
                    worker.server.estimateBootLeft(boot_seconds) + (0 if worker.seed is None else world_seconds)
                    for worker in self._warm_workers
                ),
                booted_warm_servers=self._countBootedWarmServers(),
                batch_seconds=tuple(batch_seconds),
                boot_seconds=boot_seconds,
                expected_worlds=expected_worlds + len(self._survivors),
                world_seconds=world_seconds,
            ),
        )

    def _estimateBootSeconds(self) -> float:
        USUAL_BOOT_SECONDS = 90
        return self._measureSpeed().boot_seconds or self._earlier_speed.boot_seconds or USUAL_BOOT_SECONDS

    def _measureCheckSeconds(self, stage: PrefilterStage) -> float | None:
        run_times = [
            *self._run_times[stage],
            *(worker.measureChecks() for worker in self._prefilter_workers if worker.stage is stage),
        ]
        measured = [run_time for run_time in run_times if run_time is not None]
        seeds = sum(run_time.seeds for run_time in measured)
        return sum(run_time.seconds for run_time in measured) / seeds if seeds else None

    def _describeProgress(self) -> SearchProgress:
        matches = sorted(self._matches.values(), key=lambda match: ranking.buildRankKey(self._folder.condition, match))
        boot_seconds = self._estimateBootSeconds()
        statuses = [worker.describeStatus(boot_seconds) for worker in self._prefilter_workers]
        statuses += [worker.describeStatus(boot_seconds) for worker in self._warm_workers]
        return SearchProgress(
            checked_seeds=len(self._checked_seeds),
            candidates=len(self._candidates),
            waiting_seeds=len(self._survivors) + len(self._waiting_for_chests),
            generated_seeds=self._generated_seeds,
            matches=tuple(matches),
            closest=self._closest.listSeeds(),
            rejections=tuple(self._closest.rejections),
            servers=tuple(sorted(statuses, key=lambda status: status.number)),
            seconds_left=self._estimateSecondsLeft(),
            crash_log=self._crash_log,
            excluded_mods=self._excluded_mods,
        )

    def _logProgress(self) -> None:
        server_ram = sum(server.measureRam() for server in self._listServers())
        LOG.info(
            'search.progress',
            extra={
                'checked': f'{len(self._checked_seeds)}/{len(self._folder.seeds)}',
                'candidates': len(self._candidates),
                'generated': self._generated_seeds,
                'matches': len(self._matches),
                'prefilter_servers': len(self._prefilter_workers),
                'warm_servers': len(self._warm_workers),
                'server_ram_gib': round(server_ram / _GIB, 1),
                'free_ram_gib': round(host.measureAvailableRam() / _GIB, 1),
            },
        )


def _stoppedOrStalled(server: ServerProcess) -> bool:
    if not server.running():
        return True
    if not server.stalled():
        return False
    LOG.warning('server.stalled', extra={'log': str(server.log_path)})
    server.stop()
    return True
