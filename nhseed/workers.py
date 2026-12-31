"""A worker is a server with work: a prefilter batch, or full generation of one seed after another."""

from __future__ import annotations

import json
import logging
import re
import shutil
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from nhseed.search_folder import RowReader, SearchFolder
from nhseed.server_process import ServerProcess
from nhseed.vocabulary import (
    PrefilterBatch,
    PrefilterRunTime,
    Seed,
    SeedOutcome,
    ServerActivity,
    ServerSpec,
    ServerStatus,
)


LOG = logging.getLogger(__name__)


class PrefilterWorker:
    def __init__(
        self,
        number: int,
        spec: ServerSpec,
        batch: PrefilterBatch,
        scan_properties: Mapping[str, str],
        logs_dir: Path,
    ) -> None:
        """
        Raises:
            ServerSetupError: the server doesn't start.
        """
        self.number = number
        self.stage = batch.stage
        self._row_reader = RowReader(batch.rows_path)
        self._batch_seeds = len(batch.seeds)
        self.unfinished_seeds = dict.fromkeys(batch.seeds)
        self.server = ServerProcess(
            spec,
            {
                'probe.worldtype': spec.world_type,
                'probe.prefilter': f'@{batch.seeds_path}',
                'probe.prefilter.out': str(batch.rows_path),
                **scan_properties,
            },
            logs_dir / f'{batch.rows_path.stem}.log',
        )

    def readNewRows(self) -> list[Mapping[str, Any]]:
        rows = self._row_reader.readNewRows()
        for row in rows:
            self.unfinished_seeds.pop(Seed(row['seed']), None)
        return rows

    def measureChecks(self) -> PrefilterRunTime | None:
        """Return the checked seeds and the time since the boot, or null when the count is too small for a speed."""
        MIN_SEEDS = 5
        progress = _readJson(self.server.progress_path)
        if progress is None or not self.server.booted() or progress['done'] < MIN_SEEDS:
            return None
        return PrefilterRunTime(seeds=progress['done'], seconds=self.server.measureTimeSinceBoot())

    def describeStatus(self, usual_boot_seconds: float) -> ServerStatus:
        progress = _readJson(self.server.progress_path)
        if progress is None:
            return _describeBoot(self.number, self.server, usual_boot_seconds, ServerActivity.BOOTING_CHECKS)
        return ServerStatus(
            number=self.number,
            activity=ServerActivity.CHECKING,
            done=progress['done'],
            total=self._batch_seeds,
            seed=None,
            ram=self.server.measureRam(),
        )

    def readRunTime(self) -> PrefilterRunTime | None:
        """Return the time for the seeds of the batch without the boot, or null when the run didn't finish."""
        # matches:
        # `[prefilter] done: 80 seeds in 33.7 s`
        run_time = re.search(
            r'\[prefilter\] done: (\d+) seeds in ([\d.,]+) s',
            self.server.log_path.read_text(encoding='utf-8', errors='replace'),
        )
        if run_time is None:
            return None
        # String.format() in the probe writes a decimal comma in some locales
        return PrefilterRunTime(seeds=int(run_time[1]), seconds=float(run_time[2].replace(',', '.')))


class WarmWorker:
    """The server runs in the daemon mode of the probe.

    In daemon mode, the probe polls `queue/` for a job file, and moves the job file to `done/` or `failed/` after the
    job.
    """

    def __init__(self, number: int, spec: ServerSpec, folder: SearchFolder) -> None:
        """
        Raises:
            ServerSetupError: the server doesn't start.
        """
        self.number = number
        self.seed: Seed | None = None
        self.draining = False
        self._folder = folder
        self._generating_dir = folder.createGeneratingDir(number)
        self._control_dir = spec.server_dir / 'nhseed-daemon'
        shutil.rmtree(self._control_dir, ignore_errors=True)
        (self._control_dir / 'queue').mkdir(parents=True)
        self.server = ServerProcess(
            spec,
            {'probe.daemon': str(self._control_dir), 'probe.nohash': 'true'},
            folder.logs_dir / f'warm-{time.time_ns()}.log',
            ready_path=self._control_dir / 'ready',
        )

    def describeStatus(self, usual_boot_seconds: float) -> ServerStatus:
        if not self.server.booted():
            return _describeBoot(self.number, self.server, usual_boot_seconds, ServerActivity.BOOTING_WORLDS)
        progress = _readJson(self.server.progress_path)
        # the file has the last seed until the probe starts the next seed
        is_current = progress is not None and progress.get('seed') == self.seed
        done = progress['done'] if progress is not None and is_current else 0
        if self.seed is None:
            activity = ServerActivity.IDLE
        else:
            activity = ServerActivity.GENERATING if done else ServerActivity.STARTING_WORLD
        return ServerStatus(
            number=self.number,
            activity=activity,
            done=done,
            total=progress['total'] if progress is not None and is_current else 1,
            seed=self.seed,
            ram=self.server.measureRam(),
        )

    def startSeed(self, seed: Seed) -> None:
        self.seed = seed
        self.server.resetStallClock()
        # the probe parses the numbers and booleans of a job from strings too
        job = {
            'seed': seed,
            'out': str(self._generating_dir / self._folder.buildReportPath(seed).name),
            'order': 'spiral',
            'radius': self._folder.settings.radius_chunks,
            'search': 'true',
            'dim0only': 'true',
            'progress': str(self.server.progress_path),
        }
        queue_dir = self._control_dir / 'queue'
        # the probe can read a job file before the end of the write
        part_path = queue_dir / f'{seed}.part'
        part_path.write_text(json.dumps(job), encoding='utf-8')
        part_path.replace(queue_dir / f'{seed}.json')

    def collectFinishedSeed(self) -> SeedOutcome | None:
        """Store the report of the seed when the job is finished. Return null while the job runs."""
        if self.seed is None:
            return None
        status_name = f'{self.seed}.json.status'
        for finished_dir in (self._control_dir / 'done', self._control_dir / 'failed'):
            status = _readJson(finished_dir / status_name)
            if status is None:
                continue
            seed, self.seed = self.seed, None
            error = status.get('error')
            if error is None:
                self._folder.storeReport(seed, self._generating_dir)
            return SeedOutcome(seed=seed, error=error, seconds=status['millis'] / 1000)
        return None


def _describeBoot(
    number: int,
    server: ServerProcess,
    usual_boot_seconds: float,
    activity: ServerActivity,
) -> ServerStatus:
    age = server.measureAge()
    return ServerStatus(
        number=number,
        activity=activity,
        done=age,
        total=age + server.estimateBootLeft(usual_boot_seconds),
        seed=None,
        ram=server.measureRam(),
    )


def _readJson(path: Path) -> dict[str, Any] | None:
    try:
        record: dict[str, Any] = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError):
        # the probe hasn't written the whole file yet
        return None
    return record
