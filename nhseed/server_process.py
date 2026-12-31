"""Start, watch, and stop one GTNH server.

The server exits when the stdin pipe closes. The pipe closes too when the helper dies.
"""

from __future__ import annotations

import logging
import subprocess
import time
from collections.abc import Mapping
from pathlib import Path

import psutil

from nhseed import determinism, host
from nhseed.vocabulary import ByteCount, ServerSetupError, ServerSpec


LOG = logging.getLogger(__name__)

HEAP_GIB = 6
CORES_PER_SERVER = 2


class ServerProcess:
    def __init__(
        self,
        spec: ServerSpec,
        probe_properties: Mapping[str, str],
        log_path: Path,
        ready_path: Path | None = None,
    ) -> None:
        """The probe creates `ready_path` after the boot. The default is the progress file.

        Raises:
            ServerSetupError: the server folder isn't complete, or Java doesn't start.
        """
        determinism.writeServerProperties(spec.server_dir, spec.preferred_port, spec.world_type)
        self.log_path = log_path
        self._progress_path = log_path.with_suffix('.progress.json')
        self._progress_path.unlink(missing_ok=True)
        self._ready_path = ready_path or self._progress_path
        # null during the boot
        self.boot_seconds: float | None = None
        properties = {
            'probe.exitOnStdinEof': 'true',
            'probe.progress': str(self._progress_path),
            'gtnhdet.tracescope': 'none',
            'fml.readTimeout': '180',
            'fml.queryResult': 'confirm',
            **probe_properties,
        }
        command = _buildCommand(spec, properties)
        try:
            with log_path.open('wb') as log_file:
                self._popen = subprocess.Popen(
                    command,
                    cwd=spec.server_dir,
                    stdin=subprocess.PIPE,
                    stdout=log_file,
                    stderr=subprocess.STDOUT,
                    creationflags=host.NO_CONSOLE_WINDOW,
                )
        except OSError as exc:
            raise ServerSetupError(f'could not start {spec.java}: {exc}') from exc
        self._process = psutil.Process(self._popen.pid)
        host.lowerPriority(self._process)
        self._activity = self._readActivity()
        self._started = self._last_change = time.monotonic()
        LOG.info('server.started', extra={'pid': self._popen.pid, 'log': str(log_path)})

    @property
    def progress_path(self) -> Path:
        return self._progress_path

    def booted(self) -> bool:
        if self.boot_seconds is None and self._ready_path.exists():
            self.boot_seconds = self.measureAge()
        return self.boot_seconds is not None

    def estimateBootLeft(self, usual_boot_seconds: float) -> float:
        # a boot can take longer than the usual boot
        MIN_SECONDS = 1
        return 0 if self.booted() else max(MIN_SECONDS, usual_boot_seconds - self.measureAge())

    def measureAge(self) -> float:
        return time.monotonic() - self._started

    def measureTimeSinceBoot(self) -> float:
        return self.measureAge() - (self.boot_seconds or 0)

    def running(self) -> bool:
        return self._popen.poll() is None

    def measureRam(self) -> ByteCount:
        try:
            return ByteCount(self._process.memory_info().rss)
        except psutil.NoSuchProcess:
            return ByteCount(0)

    def stalled(self) -> bool:
        """The server is stalled when the log and the progress count don't change for `STALL_SECONDS`."""
        STALL_SECONDS = 600
        activity = self._readActivity()
        if activity != self._activity:
            self.resetStallClock()
            self._activity = activity
        return time.monotonic() - self._last_change > STALL_SECONDS

    def resetStallClock(self) -> None:
        self._last_change = time.monotonic()

    def stop(self) -> None:
        EXIT_SECONDS = 30
        assert self._popen.stdin is not None
        try:
            self._popen.stdin.close()
        except BrokenPipeError:
            LOG.debug('server.stdin.broken', extra={'pid': self._popen.pid})
        try:
            self._popen.wait(EXIT_SECONDS)
        except subprocess.TimeoutExpired:
            LOG.warning('server.killed', extra={'pid': self._popen.pid, 'waited_s': EXIT_SECONDS})
            self._popen.kill()
            self._popen.wait()
        LOG.info('server.stopped', extra={'pid': self._popen.pid, 'exit_code': self._popen.returncode})

    def _readActivity(self) -> tuple[int, str]:
        try:
            progress_text = self._progress_path.read_text(encoding='utf-8')
        except OSError:
            # the probe creates the file after the boot, and replaces the file about once per second
            progress_text = ''
        return self.log_path.stat().st_size, progress_text


def _buildCommand(spec: ServerSpec, properties: Mapping[str, str]) -> list[str]:
    return [
        str(spec.java),
        '@java9args.txt',
        f'-Xms{HEAP_GIB}G',
        f'-Xmx{HEAP_GIB}G',
        '-XX:+UseParallelGC',
        f'-XX:ActiveProcessorCount={CORES_PER_SERVER}',
        '-XX:+ExitOnOutOfMemoryError',
        *(f'-D{name}={value}' for name, value in properties.items()),
        '-jar',
        determinism.findLaunchJar(spec.server_dir),
        'nogui',
    ]
