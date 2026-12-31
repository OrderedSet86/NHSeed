"""Measure free RAM, keep the computer awake, and lock the data folder."""

from __future__ import annotations

import ctypes
import json
import logging
import os
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psutil

from nhseed.vocabulary import ByteCount, SearchFolderError


LOG = logging.getLogger(__name__)


# the helper runs in pythonw.exe without a console, so Windows would open a console window for each child process
NO_CONSOLE_WINDOW = 0x08000000 if sys.platform == 'win32' else 0


def measureAvailableRam() -> ByteCount:
    return ByteCount(psutil.virtual_memory().available)


def measureTreeRam(pid: int | None) -> ByteCount:
    """Count the child processes too. A process that doesn't run has 0 bytes."""
    if pid is None:
        return ByteCount(0)
    try:
        parent = psutil.Process(pid)
        return ByteCount(sum(process.memory_info().rss for process in [parent, *parent.children(recursive=True)]))
    except psutil.Error:
        return ByteCount(0)


def lowerPriority(process: psutil.Process) -> None:
    LOWEST_UNIX_PRIORITY = 19
    try:
        if sys.platform == 'win32':
            process.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
        else:
            process.nice(LOWEST_UNIX_PRIORITY)
    except psutil.Error as exc:
        LOG.warning('process.priority.unchanged', extra={'pid': process.pid, 'error': str(exc)})


@contextmanager
def keepingAwake(*, enabled: bool = True) -> Iterator[None]:
    """Keep the computer from sleeping. When the system doesn't have the command for this, log a warning."""
    if not enabled:
        yield
        return
    if sys.platform == 'win32':
        # https://learn.microsoft.com/windows/win32/api/winbase/nf-winbase-setthreadexecutionstate
        ES_CONTINUOUS = 0x80000000
        ES_SYSTEM_REQUIRED = 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        try:
            yield
        finally:
            ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
        return

    # each command exits when the helper dies: `cat` at the end of stdin, and `caffeinate -w` with the process
    command = (
        ['caffeinate', '-i', '-w', str(os.getpid())]
        if sys.platform == 'darwin'
        else ['systemd-inhibit', '--what=sleep:idle', '--who=nhseed', '--why=seed search', 'cat']
    )
    try:
        inhibitor = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
    except OSError as exc:
        LOG.warning('sleep.allowed', extra={'error': str(exc)})
        yield
        return
    try:
        yield
    finally:
        inhibitor.terminate()
        inhibitor.wait()


@contextmanager
def lockingDataDir(data_dir: Path) -> Iterator[None]:
    """
    Raises:
        SearchFolderError: another helper uses `data_dir`.
    """
    data_dir.mkdir(parents=True, exist_ok=True)
    lock_path = data_dir / 'helper.lock'
    own_process = psutil.Process()
    # after the helper dies, another program can have the same PID
    own_identity = [own_process.pid, own_process.create_time()]
    if _heldByLiveProcess(lock_path):
        raise SearchFolderError(f'another search runs in {data_dir}. Stop that search, or pass --data-dir')
    lock_path.write_text(json.dumps(own_identity), encoding='utf-8')
    try:
        yield
    finally:
        lock_path.unlink(missing_ok=True)


def _heldByLiveProcess(lock_path: Path) -> bool:
    try:
        pid, create_time = json.loads(lock_path.read_text(encoding='utf-8'))
        return bool(psutil.Process(pid).create_time() == create_time)
    except (OSError, ValueError, psutil.Error):
        return False
