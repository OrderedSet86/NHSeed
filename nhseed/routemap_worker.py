"""Make the routemap of one seed. The search page runs this module in a child process.

The child process stops the running server and exits when stdin closes, so a server doesn't outlive the search page.
"""

from __future__ import annotations

import argparse
import os
import sys
import threading
from pathlib import Path

import psutil

from nhseed import determinism, host, routemap_page
from nhseed.vocabulary import NhseedError


EXIT_SUCCESS = 0
EXIT_ERROR = 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--instance', required=True, help='folder name of the GTNH instance in Prism')
    parser.add_argument('--prism-dir', type=Path, help='data folder of a portable Prism')
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--world-type', required=True)
    parser.add_argument('--server-dir', type=Path, required=True, help='assembled server')
    parser.add_argument('--working-dir', type=Path, required=True, help='folder for worlds, logs, and the routemap')
    args = parser.parse_args()
    threading.Thread(target=exitAtEof, args=(detachStdin(),), daemon=True).start()
    host.lowerPriority(psutil.Process())
    try:
        instance = determinism.findInstance(args.instance, args.prism_dir)
        world_dir = determinism.makeRoutemap(instance, args.seed, args.world_type, args.server_dir, args.working_dir)
    except NhseedError as exc:
        print(f'error: {exc}', flush=True)
        return EXIT_ERROR
    page = routemap_page.buildRoutemapPage(determinism.VIEWER_DIR, world_dir)
    (args.working_dir / f'{args.seed}.html').write_text(page, encoding='utf-8')
    return EXIT_SUCCESS


def detachStdin() -> int:
    """Return a new file descriptor of the stdin pipe, and replace stdin with the null device."""
    pipe_fd = os.dup(sys.stdin.fileno())
    # on Windows, a child process with this pipe as stdin hangs at the start while exitAtEof() reads the pipe
    with Path(os.devnull).open('rb') as null_device:
        os.dup2(null_device.fileno(), sys.stdin.fileno())
    return pipe_fd


def exitAtEof(pipe_fd: int) -> None:
    # sys.stdin.buffer.read() would lock the buffer, and Python aborts at the exit when a daemon thread has the lock
    while os.read(pipe_fd, 1):
        pass
    for process in psutil.Process().children(recursive=True):
        process.kill()
    os._exit(EXIT_ERROR)
