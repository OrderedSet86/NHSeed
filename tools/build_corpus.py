"""Measure random seeds on prefilter servers, and store the values as a corpus for `nhseed estimate`.

The sweep has a folder with one corpus file for each batch of seeds. A second run with the same arguments skips the
batches that have a file, so a stopped sweep continues. The seeds of a batch depend on the batch number only.

Usage:
    $ uv run python tools/build_corpus.py --instance GT_New_Horizons_2.9.2_Java_17-26 --world-type RWG2_CONTINENTS \\
          --seeds 20000 --probe-jar worldgenprobe.jar --servers 3

Exit codes:
    0    the corpus is stored
    2    the sweep stopped with an error
    130  stopped with Ctrl+C
"""

from __future__ import annotations

import argparse
import logging
import random
import shutil
import sys
import time
from collections import deque
from pathlib import Path

from nhseed import corpus, determinism, field_logging, host, search_folder, server_files
from nhseed.corpus import CORPUS_PIECES
from nhseed.vocabulary import (
    ByteCount,
    NhseedError,
    PrefilterBatch,
    PrefilterStage,
    PrismInstance,
    ProbeJars,
    Seed,
    ServerCrashError,
    ServerSpec,
)
from nhseed.workers import PrefilterWorker


BATCH_SEEDS = 1000
EXIT_SUCCESS = 0
EXIT_ERROR = 2
EXIT_INTERRUPTED = 130

LOG = logging.getLogger(__name__)


def main() -> int:
    args = parseArguments()
    field_logging.configureLogging()
    data_dir: Path = args.data_dir.expanduser().resolve()
    try:
        with host.lockingDataDir(data_dir), host.keepingAwake():
            corpus_path = buildCorpus(args, data_dir)
    except NhseedError as exc:
        print(f'error: {exc}', file=sys.stderr)
        return EXIT_ERROR
    except KeyboardInterrupt:
        print('stopped. Run the same command to continue')
        return EXIT_INTERRUPTED
    print(f'{corpus_path}, {corpus_path.stat().st_size} bytes')
    return EXIT_SUCCESS


def parseArguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--instance', required=True, help='folder name of the GTNH instance in Prism')
    parser.add_argument('--world-type', required=True)
    parser.add_argument('--seeds', type=int, required=True, help=f'rounded up to a multiple of {BATCH_SEEDS}')
    parser.add_argument('--probe-jar', type=Path, required=True)
    parser.add_argument('--fix-jar', type=Path, help='gtnhdeterminism jar that replaces the jar of the instance')
    parser.add_argument('--servers', type=int, default=1, help='servers at the same time (default 1)')
    parser.add_argument('--ram-reserve', type=float, default=10, metavar='GIB', help='RAM that stays free (default 10)')
    parser.add_argument('--data-dir', type=Path, default=Path('~/.cache/nhseed'))
    parser.add_argument('--out', type=Path, help='corpus file (default: the file that `nhseed estimate` reads)')
    return parser.parse_args()


def buildCorpus(args: argparse.Namespace, data_dir: Path) -> Path:
    """
    Raises:
        ServerSetupError: the server setup failed.
        ServerCrashError: a server stopped before the end of the batch.
        CorpusError: the earlier batches have other village pieces.
    """
    instance = determinism.findInstance(args.instance)
    java = determinism.findJava(instance)
    sweep_dir = data_dir / 'sweeps' / f'{instance.pack_version}-{args.world_type}'
    sweep_dir.mkdir(parents=True, exist_ok=True)
    servers_dir = sweep_dir / 'servers'
    prepareServer(instance, args, servers_dir)

    batch_numbers = range(-(-args.seeds // BATCH_SEEDS))
    waiting = deque(number for number in batch_numbers if not buildPartPath(sweep_dir, number).exists())
    workers: dict[int, tuple[int, PrefilterWorker]] = {}
    try:
        while waiting or workers:
            for slot, (batch_number, worker) in list(workers.items()):
                if worker.server.stalled():
                    raise ServerCrashError(f'a server stalled. See {worker.server.log_path}')
                if not worker.server.running():
                    storePart(worker, sweep_dir, batch_number)
                    del workers[slot]
                    LOG.info('batch.stored', extra={'batch': batch_number, 'waiting': len(waiting)})
            if waiting and len(workers) < args.servers and readyForServer(workers, args.ram_reserve):
                slot = next(slot for slot in range(args.servers) if slot not in workers)
                server_dir = servers_dir / f'worker-{slot}'
                server_files.copyTemplate(servers_dir, server_dir)
                spec = ServerSpec(
                    java=java,
                    server_dir=server_dir,
                    world_type=args.world_type,
                    preferred_port=25700 + slot * 20,
                )
                batch_number = waiting.popleft()
                workers[slot] = batch_number, startBatch(slot, spec, sweep_dir, batch_number)
            time.sleep(1)
    finally:
        for _, worker in workers.values():
            worker.server.stop()

    corpus_path: Path = args.out or corpus.buildCorpusPath(instance.pack_version, args.world_type)
    parts = [corpus.readCorpus(buildPartPath(sweep_dir, number)) for number in batch_numbers]
    corpus.storeCorpus(corpus.mergeCorpora(parts), corpus_path)
    return corpus_path


def prepareServer(instance: PrismInstance, args: argparse.Namespace, servers_dir: Path) -> None:
    """
    Raises:
        ServerSetupError: the server setup failed.
    """
    server_files.prepareTemplate(instance, ProbeJars(args.probe_jar.expanduser().resolve(), None), servers_dir)
    if args.fix_jar is not None:
        mods_dir = servers_dir / 'template' / 'mods'
        for fix_jar in mods_dir.glob('gtnhdeterminism-*.jar'):
            fix_jar.unlink()
        shutil.copy2(args.fix_jar.expanduser(), mods_dir)
    server_files.checkCovenScanSupport(servers_dir)


def readyForServer(workers: dict[int, tuple[int, PrefilterWorker]], ram_reserve_gib: float) -> bool:
    """Wait for the boot of the earlier servers, because the free RAM doesn't include the heap of a booting server."""
    SERVER_RAM = ByteCount(8 * 1024**3)
    if not all(worker.server.progress_path.exists() for _, worker in workers.values()):
        return False
    return host.measureAvailableRam() - SERVER_RAM > ram_reserve_gib * 1024**3


def startBatch(
    slot: int,
    spec: ServerSpec,
    sweep_dir: Path,
    batch_number: int,
) -> PrefilterWorker:
    RNG_SEED = 'nhseed-corpus'
    rng = random.Random(f'{RNG_SEED}-{batch_number}')
    seeds = tuple(Seed(rng.getrandbits(64) - 2**63) for _ in range(BATCH_SEEDS))
    stem = sweep_dir / f'batch-{batch_number:04d}'
    batch = PrefilterBatch(PrefilterStage.SITES, stem.with_suffix('.txt'), stem.with_suffix('.jsonl'), seeds)
    batch.seeds_path.write_text('\n'.join(map(str, seeds)) + '\n', encoding='utf-8')
    return PrefilterWorker(slot, spec, batch, corpus.buildSweepProperties(CORPUS_PIECES), sweep_dir)


def storePart(worker: PrefilterWorker, sweep_dir: Path, batch_number: int) -> None:
    """Store the values of the batch, and delete the rows. The rows of a batch have hundreds of megabytes.

    Raises:
        ServerCrashError: the server stopped before the end of the batch.
    """
    if worker.readRunTime() is None:
        raise ServerCrashError(f'a server stopped before the end of the batch. See {worker.server.log_path}')
    dry_biomes = search_folder.parseDryBiomes(sweep_dir / 'biomes.json')
    part = corpus.buildCorpus(worker.readNewRows(), CORPUS_PIECES, dry_biomes)
    corpus.storeCorpus(part, buildPartPath(sweep_dir, batch_number))
    (sweep_dir / f'batch-{batch_number:04d}.jsonl').unlink()


def buildPartPath(sweep_dir: Path, batch_number: int) -> Path:
    return sweep_dir / f'part-{batch_number:04d}.npz'


if __name__ == '__main__':
    sys.exit(main())
