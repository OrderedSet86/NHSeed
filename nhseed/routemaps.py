"""Make the routemap of one seed at a time.

The `routemaps` folder has these files. The name of a folder has the fingerprint of the mods, and the world type:

    routemaps/69eaeada8872-RWG2_CONTINENTS/42.html    routemap of seed 42
    routemaps/69eaeada8872-RWG2_CONTINENTS/42.json    {"packVersion": "2.9.3", "worldType": "RWG2_CONTINENTS"}
    routemaps/69eaeada8872-RWG2_CONTINENTS/42.log     output of the last run for seed 42
    routemaps/step_seconds.json                       time of each step of the last routemap
    routemaps/working/                                worlds and logs of the running child process
"""

from __future__ import annotations

import json
import logging
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

import psutil

from nhseed import host, server_files
from nhseed.server_process import HEAP_GIB
from nhseed.vocabulary import ByteCount, NhseedError, PrismInstance, ProbeJars, Seed, ServerSetupError


LOG = logging.getLogger(__name__)

SERVER_RAM = ByteCount((HEAP_GIB + 2) * 1024**3)
FREE_DISK_GIB = 2


class RoutemapMaker:
    """`RoutemapMaker` makes one routemap at a time. A thread runs each routemap."""

    def __init__(
        self,
        data_dir: Path,
        prism_dir: Path | None,
        jars: ProbeJars,
        search: SearchView,
    ) -> None:
        self._servers_dir = data_dir / 'servers'
        self._routemaps_dir = data_dir / 'routemaps'
        self._working_dir = self._routemaps_dir / 'working'
        self._prism_dir = prism_dir
        self._jars = jars
        self._search = search
        self._job: RoutemapJob | None = None
        # a crash of the app leaves the worlds of the routemap
        shutil.rmtree(self._working_dir, ignore_errors=True)

    def start(self, request: RoutemapRequest) -> None:
        """
        Raises:
            RoutemapError: another routemap isn't finished, the seed has a routemap, or the disk is full.
        """
        if self._job is not None and self._job.thread.is_alive():
            raise RoutemapError('the app makes one routemap at a time')
        if self._buildPath(request, '.html').is_file():
            raise RoutemapError(f'Seed {request.seed} already has a routemap. Open the routemap from the list')
        self._routemaps_dir.mkdir(parents=True, exist_ok=True)
        free_gib = shutil.disk_usage(self._routemaps_dir).free / 1024**3
        if free_gib < FREE_DISK_GIB:
            raise RoutemapError(
                f'a routemap needs {FREE_DISK_GIB} GB of free disk space, and {free_gib:.1f} GB is free',
            )
        job = RoutemapJob(request)
        job.thread = threading.Thread(target=self._run, args=(job,), name='routemap')
        self._job = job
        job.thread.start()

    def stop(self) -> None:
        if self._job is not None:
            self._job.stop_requested.set()

    def stopAndWait(self) -> None:
        self.stop()
        if self._job is not None:
            self._job.thread.join()

    def changeReserve(self, ram_reserve: ByteCount) -> None:
        if self._job is not None:
            self._job.ram_reserve = ram_reserve

    def measureUnclaimedRam(self) -> ByteCount:
        """Return the RAM that the server of the routemap needs and hasn't taken yet."""
        job = self._job
        if job is None or job.status not in (RoutemapStatus.WAITING_FOR_RAM, RoutemapStatus.RUNNING):
            return ByteCount(0)
        if job.step is RoutemapStep.DRAWING:
            return ByteCount(0)
        return ByteCount(max(0, SERVER_RAM - host.measureTreeRam(job.worker_pid)))

    def describe(self) -> dict[str, object] | None:
        job = self._job
        if job is None or job.status is RoutemapStatus.STOPPED:
            return None
        usual_seconds = self._readUsualSeconds()
        seconds_left = job.estimateSecondsLeft(usual_seconds, self._readStepShare(job.step))
        return {
            'folder': self._buildPath(job.request, '.html').parent.name,
            'seed': str(job.request.seed),
            'status': job.status.value,
            'step': job.step.value,
            'share': 1 - seconds_left / (job.measureAge() + seconds_left),
            'secondsLeft': seconds_left,
            'message': job.message,
            'reserveGb': job.ram_reserve / 1024**3,
            'log': str(self._buildPath(job.request, '.log')),
        }

    def estimateSeconds(self) -> float:
        return sum(self._readUsualSeconds().values())

    def listRoutemaps(self) -> list[dict[str, object]]:
        """Return the finished routemaps, newest first."""
        page_paths = [path for path in self._routemaps_dir.glob('*/*.html') if path.with_suffix('.json').is_file()]
        made_at = {path: path.stat().st_mtime for path in page_paths}
        return [
            {
                'folder': path.parent.name,
                'seed': path.stem,
                'madeAt': made_at[path],
                **json.loads(path.with_suffix('.json').read_text(encoding='utf-8')),
            }
            for path in sorted(page_paths, key=made_at.__getitem__, reverse=True)
        ]

    def _buildPath(self, request: RoutemapRequest, suffix: str) -> Path:
        folder_name = buildFolderName(request.server_fingerprint, request.world_type)
        return self._routemaps_dir / folder_name / f'{request.seed}{suffix}'

    def findPage(self, folder_name: str, page_name: str) -> Path | None:
        return next(
            (path for path in self._routemaps_dir.glob('*/*.html') if path.parts[-2:] == (folder_name, page_name)),
            None,
        )

    def _run(self, job: RoutemapJob) -> None:
        # an unexpected exception ends the thread, and these values stay
        status, message = RoutemapStatus.FAILED, 'The app had an unexpected error. The error is in app.log'
        server_dir = self._servers_dir / 'routemap'
        try:
            with host.keepingAwake(enabled=job.request.keep_awake):
                self._createServer(job, server_dir)
                self._waitForRam(job)
                self._runWorker(job, server_dir)
            self._storeRoutemap(job)
            status, message = RoutemapStatus.FINISHED, ''
        except RoutemapStoppedError:
            status, message = RoutemapStatus.STOPPED, ''
        except NhseedError as exc:
            LOG.warning('routemap.failed', extra={'seed': job.request.seed, 'error': str(exc)})
            message = str(exc)
        finally:
            for finished_dir in (self._working_dir, server_dir):
                shutil.rmtree(finished_dir, ignore_errors=True)
            job.message = message
            job.status = status

    def _createServer(self, job: RoutemapJob, server_dir: Path) -> None:
        """
        Raises:
            RoutemapStoppedError: the player stopped the routemap.
            ServerSetupError: the server setup failed, or the mods changed after the start.
        """
        request = job.request
        while True:
            with self._search.servers_lock:
                # the template of a running search has the mods of the instance of that search
                if self._search.find_fingerprint() in (None, request.server_fingerprint):
                    job.status = RoutemapStatus.PREPARING
                    fingerprint = server_files.prepareTemplate(request.instance, self._jars, self._servers_dir)
                    if fingerprint != request.server_fingerprint:
                        raise ServerSetupError(f'the mods of {request.instance.name} or this app changed')
                    server_files.copyTemplate(self._servers_dir, server_dir)
                    return
            job.status = RoutemapStatus.WAITING_FOR_SEARCH
            job.pause()

    def _waitForRam(self, job: RoutemapJob) -> None:
        """
        Raises:
            RoutemapStoppedError: the player stopped the routemap.
        """
        job.status = RoutemapStatus.WAITING_FOR_RAM
        while host.measureAvailableRam() - self._search.measure_unclaimed_ram() - SERVER_RAM < job.ram_reserve:
            job.pause()

    def _runWorker(self, job: RoutemapJob, server_dir: Path) -> None:
        """
        Raises:
            RoutemapError: the child process failed.
            RoutemapStoppedError: the player stopped the routemap.
        """
        shutil.rmtree(self._working_dir, ignore_errors=True)
        self._working_dir.mkdir(parents=True)
        log_path = self._buildPath(job.request, '.log')
        log_path.parent.mkdir(exist_ok=True)
        command = buildWorkerCommand(job.request, self._prism_dir, server_dir, self._working_dir)
        with log_path.open('wb') as log_file:
            worker = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=log_file,
                stderr=subprocess.STDOUT,
                creationflags=host.NO_CONSOLE_WINDOW,
            )
        job.worker_pid = worker.pid
        job.startStep(RoutemapStep.PREFILTER)
        job.status = RoutemapStatus.RUNNING
        try:
            while worker.poll() is None:
                step = self._readStep()
                if step is not job.step:
                    job.startStep(step)
                job.pause()
        finally:
            _stopWorker(worker)
        if worker.returncode != 0:
            raise RoutemapError(_readError(log_path))

    def _readStep(self) -> RoutemapStep:
        reached = [step for step, name in _FIRST_FILES.items() if (self._working_dir / name).exists()]
        return reached[-1] if reached else RoutemapStep.PREFILTER

    def _readStepShare(self, step: RoutemapStep) -> float:
        try:
            progress_path = (self._working_dir / _FIRST_FILES[step]).with_suffix('.progress.json')
            progress = json.loads(progress_path.read_text(encoding='utf-8'))
            return float(progress['done'] / progress['total'])
        except (OSError, ValueError):
            # the probe creates the file after the boot
            return 0

    def _storeRoutemap(self, job: RoutemapJob) -> None:
        request = job.request
        record = {'packVersion': request.instance.pack_version, 'worldType': request.world_type}
        self._buildPath(request, '.json').write_text(json.dumps(record), encoding='utf-8')
        (self._working_dir / f'{request.seed}.html').replace(self._buildPath(request, '.html'))
        self._usual_seconds_path.write_text(json.dumps(job.measureStepSeconds()), encoding='utf-8')

    @property
    def _usual_seconds_path(self) -> Path:
        return self._routemaps_dir / 'step_seconds.json'

    def _readUsualSeconds(self) -> Mapping[RoutemapStep, float]:
        try:
            stored = json.loads(self._usual_seconds_path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            stored = {}
        return {step: stored.get(step.value, seconds) for step, seconds in _FIRST_ESTIMATE_SECONDS.items()}


def buildFolderName(server_fingerprint: str, world_type: str) -> str:
    # the full hash would make the paths too long for Windows
    FINGERPRINT_DIGITS = 12
    return f'{server_fingerprint[:FINGERPRINT_DIGITS]}-{world_type}'


def parseSeed(raw_seed: str) -> Seed:
    """Return the seed of the world that Minecraft creates for the text in the seed field.

        -42    ->         -42
        hello  ->    99162322

    The seed of a text that isn't a signed 64-bit integer is `String.hashCode()` in Java.

    Raises:
        RoutemapError: Minecraft picks a random seed for the text.
    """
    seed_text = raw_seed.strip()
    is_integer = re.fullmatch(r'[+-]?[0-9]{1,19}', seed_text) and -(2**63) <= int(seed_text) < 2**63
    seed = int(seed_text) if is_integer else _hashJavaString(seed_text)
    if seed == 0:
        raise RoutemapError(f'Minecraft picks a random seed for {seed_text!r}. Enter another seed')
    return Seed(seed)


def _hashJavaString(text: str) -> int:
    code_units = memoryview(text.encode('utf-16-le', 'surrogatepass')).cast('H')
    unsigned_hash = 0
    for code_unit in code_units:
        unsigned_hash = (31 * unsigned_hash + code_unit) % 2**32
    return unsigned_hash - 2**32 if unsigned_hash >= 2**31 else unsigned_hash


def buildWorkerCommand(
    request: RoutemapRequest,
    prism_dir: Path | None,
    server_dir: Path,
    working_dir: Path,
) -> list[str]:
    python = Path(sys.executable)
    # pythonw.exe doesn't have a console, so Windows would open a console window for each server
    if python.name == 'pythonw.exe':
        python = python.with_name('python.exe')
    # the embeddable Python of the Windows zip ignores PYTHONPATH and the current folder
    package_parent = Path(__file__).resolve().parent.parent
    start = (
        f'import sys; sys.path.insert(0, {str(package_parent)!r}); '
        'from nhseed.routemap_worker import main; sys.exit(main())'
    )
    options = ['--instance', request.instance.name, '--world-type', request.world_type]
    options += ['--server-dir', str(server_dir), '--working-dir', str(working_dir)]
    if prism_dir is not None:
        options += ['--prism-dir', str(prism_dir)]
    # argparse would parse a negative seed in a separate argument as an option
    return [str(python), '-c', start, *options, f'--seed={request.seed}']


def _stopWorker(worker: subprocess.Popen[bytes]) -> None:
    EXIT_SECONDS = 30
    assert worker.stdin is not None
    worker.stdin.close()
    try:
        worker.wait(EXIT_SECONDS)
    except subprocess.TimeoutExpired:
        for process in psutil.Process(worker.pid).children(recursive=True):
            process.kill()
        worker.kill()
        worker.wait()


def _readError(log_path: Path) -> str:
    log_text = log_path.read_text(encoding='utf-8', errors='replace')
    _, separator, error = log_text.rpartition('\nerror: ')
    return error.strip() if separator else 'the child process stopped without an error message'


### vocabulary #########################################################################################################


class RoutemapStatus(Enum):
    # a search with other mods uses the template server
    WAITING_FOR_SEARCH = 'waiting_for_search'
    PREPARING = 'preparing'
    WAITING_FOR_RAM = 'waiting_for_ram'
    RUNNING = 'running'
    FINISHED = 'finished'
    STOPPED = 'stopped'
    FAILED = 'failed'


class RoutemapStep(Enum):
    PREFILTER = 'prefilter'
    OVERWORLD = 'overworld'
    TWILIGHT_FOREST = 'twilight_forest'
    NETHER = 'nether'
    DRAWING = 'drawing'


# the file of the working folder that make-routemap.py creates first in each step
_FIRST_FILES: Mapping[RoutemapStep, str] = {
    RoutemapStep.PREFILTER: 'prefilter.log',
    RoutemapStep.OVERWORLD: 'dim0/probe.log',
    RoutemapStep.TWILIGHT_FOREST: 'dim7/probe.log',
    RoutemapStep.NETHER: 'dim-1/probe.log',
    RoutemapStep.DRAWING: 'veins-dim0.csv',
}
# measured with pack 2.9.3 on a Ryzen 7 5800X
_FIRST_ESTIMATE_SECONDS: Mapping[RoutemapStep, float] = {
    RoutemapStep.PREFILTER: 72,
    RoutemapStep.OVERWORLD: 326,
    RoutemapStep.TWILIGHT_FOREST: 206,
    RoutemapStep.NETHER: 204,
    RoutemapStep.DRAWING: 69,
}


class RoutemapError(NhseedError):
    pass


class RoutemapStoppedError(NhseedError):
    pass


@dataclass(frozen=True)
class RoutemapRequest:
    seed: Seed
    instance: PrismInstance
    world_type: str
    server_fingerprint: str
    ram_reserve: ByteCount
    keep_awake: bool


@dataclass(frozen=True)
class SearchView:
    """The parts of the running search that a routemap depends on."""

    # a thread locks `servers_lock` before a change of the template server
    servers_lock: threading.Lock
    # returns null without a running search
    find_fingerprint: Callable[[], str | None]
    measure_unclaimed_ram: Callable[[], ByteCount]


class RoutemapJob:
    def __init__(self, request: RoutemapRequest) -> None:
        self.request = request
        self.ram_reserve = request.ram_reserve
        self.status = RoutemapStatus.PREPARING
        self.message = ''
        self.step = RoutemapStep.PREFILTER
        self.stop_requested = threading.Event()
        self.thread = threading.Thread()
        # null until the child process runs
        self.worker_pid: int | None = None
        self._step_starts: dict[RoutemapStep, float] = {}

    def pause(self) -> None:
        """
        Raises:
            RoutemapStoppedError: the player stopped the routemap.
        """
        POLL_SECONDS = 0.5
        if self.stop_requested.wait(POLL_SECONDS):
            raise RoutemapStoppedError('the player stopped the routemap')

    def startStep(self, step: RoutemapStep) -> None:
        self._step_starts[step] = time.monotonic()
        self.step = step

    def measureAge(self) -> float:
        return time.monotonic() - self._step_starts.get(RoutemapStep.PREFILTER, time.monotonic())

    def measureStepSeconds(self) -> dict[str, float]:
        starts = [*self._step_starts.values(), time.monotonic()]
        return {
            step.value: end - start for step, start, end in zip(self._step_starts, starts, starts[1:], strict=False)
        }

    def estimateSecondsLeft(self, usual_seconds: Mapping[RoutemapStep, float], step_share: float) -> float:
        steps = list(RoutemapStep)
        position = steps.index(self.step)
        step_seconds = self.measureStepSeconds()
        # this computer or this seed can be slower than usual
        usual_finished = sum(usual_seconds[step] for step in steps[:position])
        actual_finished = sum(step_seconds.get(step.value, 0) for step in steps[:position])
        pace = actual_finished / usual_finished if actual_finished else 1
        expected_seconds = pace * usual_seconds[self.step]
        # the count of chunks doesn't change during the boot and the shutdown of a server
        if 0 < step_share < 1:
            step_left = expected_seconds * (1 - step_share)
        else:
            step_left = expected_seconds - step_seconds.get(self.step.value, 0)
        return max(0, step_left) + pace * sum(usual_seconds[step] for step in steps[position + 1 :])
