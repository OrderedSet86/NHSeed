"""Test the stdin of the process that makes a routemap."""

from __future__ import annotations

import subprocess
import sys


TIMEOUT_SECONDS = 20
# read() returns at the end of stdin, so a child process of the worker with the open pipe as stdin times out
READ_STDIN = 'import sys; print(len(sys.stdin.read()))'
WORKER = f"""
import subprocess, sys, threading
from nhseed import routemap_worker
threading.Thread(target=routemap_worker.exitAtEof, args=(routemap_worker.detachStdin(),), daemon=True).start()
result = subprocess.run([sys.executable, '-c', {READ_STDIN!r}], stdout=subprocess.PIPE, timeout=5, text=True)
print(result.stdout, flush=True)
threading.Event().wait()
"""


def testChildrenDontInheritTheStdinPipeAndEofEndsTheWorker() -> None:
    with subprocess.Popen(
        [sys.executable, '-c', WORKER],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    ) as worker:
        assert worker.stdin is not None
        assert worker.stdout is not None
        try:
            assert worker.stdout.readline() == '0\n'
            worker.stdin.close()
            assert worker.wait(TIMEOUT_SECONDS) != 0
        finally:
            worker.kill()
