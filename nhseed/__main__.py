"""Search GTNH seeds with headless servers on this computer.

A prefilter server checks each seed without a world. When a seed passes the prefilter, a warm server generates the world
of the seed and writes a report. A warm server generates one world after another without a restart. Ctrl+C stops the
servers, and `nhseed resume` continues the search.

Usage:
    $ nhseed search --instance GT_New_Horizons_2.9.2_Java_17-26 --condition blacksmith-300 --seeds 2000 \\
          --probe-jar worldgenprobe-0.18.0.jar
    $ nhseed estimate --instance GT_New_Horizons_2.9.2_Java_17-26 --condition my-condition.json
    $ nhseed page --probe-jar worldgenprobe-0.18.0.jar --fix-jar gtnhdeterminism-0.18.0.jar
    $ nhseed resume ~/.cache/nhseed/searches/2026-12-30-143000-blacksmith-300

Exit codes:
    0    each seed has a result
    1    the full generation of a seed failed
    2    invalid arguments, or the search stopped with an error
    130  stopped with Ctrl+C
"""

from __future__ import annotations

import argparse
import logging
import os
import sys
import threading
from pathlib import Path

from nhseed import (
    conditions,
    determinism,
    field_logging,
    host,
    odds,
    result_text,
    search_folder,
    search_setup,
    server_files,
)
from nhseed.page_server import PageServer
from nhseed.scheduler import Scheduler
from nhseed.search_app import SearchApp
from nhseed.search_folder import SearchFolder
from nhseed.server_process import CORES_PER_SERVER
from nhseed.vocabulary import (
    ByteCount,
    CorpusError,
    NhseedError,
    ProbeJars,
    ResourceLimits,
    SearchFolderError,
    SearchSettings,
    ServerSetupError,
)


EXIT_SUCCESS = 0
EXIT_FAILED_SEEDS = 1
EXIT_ERROR = 2
EXIT_INTERRUPTED = 130

LOG = logging.getLogger(__name__)


def main() -> int:
    args = parseArguments()
    field_logging.configureLogging()
    data_dir: Path = args.data_dir.expanduser().resolve()
    try:
        if args.command == 'estimate':
            printEstimate(args, data_dir)
            return EXIT_SUCCESS
        if args.command == 'page':
            with host.lockingDataDir(data_dir):
                return servePage(args, data_dir)
        with host.lockingDataDir(data_dir), host.keepingAwake():
            folder_path = createSearch(args, data_dir) if args.command == 'search' else args.search_folder
            return runSearch(folder_path.expanduser().resolve(), data_dir, args)
    except NhseedError as exc:
        LOG.debug('search.aborted', exc_info=exc)
        print(f'error: {exc}', file=sys.stderr)
        return EXIT_ERROR


def parseArguments() -> argparse.Namespace:
    DEFAULT_CORE_SHARE = 0.6
    default_cores = max(CORES_PER_SERVER, int((os.cpu_count() or 1) * DEFAULT_CORE_SHARE))
    limits = argparse.ArgumentParser(add_help=False)
    limits.add_argument('--ram-reserve', type=float, default=10, metavar='GIB', help='RAM that stays free (default 10)')
    limits.add_argument(
        '--cores',
        type=int,
        default=default_cores,
        help=f'CPU cores for the servers. A server uses {CORES_PER_SERVER} (default {default_cores})',
    )
    data_folder = argparse.ArgumentParser(add_help=False)
    data_folder.add_argument(
        '--data-dir',
        type=Path,
        default=Path('~/.cache/nhseed'),
        help='folder for servers and searches (default ~/.cache/nhseed)',
    )
    target = argparse.ArgumentParser(add_help=False)
    target.add_argument('--instance', required=True, help='folder name of the GTNH instance in Prism')
    presets = ', '.join(sorted(path.stem for path in conditions.PRESETS_DIR.glob('*.json')))
    target.add_argument('--condition', required=True, help=f'condition file, or one of the presets: {presets}')
    target.add_argument('--world-type', help='world type of the worlds (default: the default of the pack)')

    jars = argparse.ArgumentParser(add_help=False)
    jars.add_argument('--probe-jar', required=True, type=Path, help='jar of the worldgenprobe mod')
    jars.add_argument('--fix-jar', type=Path, help='gtnhdeterminism jar, for an instance without the mod')

    parser = argparse.ArgumentParser(
        prog='nhseed',
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    commands = parser.add_subparsers(dest='command', required=True)
    search_help = 'start a search of random seeds'
    search = commands.add_parser('search', parents=[target, jars, limits, data_folder], help=search_help)
    search.add_argument('--seeds', required=True, type=int, metavar='COUNT', help='count of random seeds')
    search.add_argument('--radius', type=int, default=8, metavar='CHUNKS', help='full generation radius (default 8)')
    resume = commands.add_parser('resume', parents=[limits, data_folder], help='continue a stopped search')
    resume.add_argument('search_folder', type=Path)
    estimate_help = 'print the share of seeds that match a condition'
    commands.add_parser('estimate', parents=[target, data_folder], help=estimate_help)
    page = commands.add_parser('page', parents=[jars, data_folder], help='serve the search page on this computer')
    # the browser saves the settings of the page under the address with the port
    port_help = 'port of the page (default 48620). When another program has the port, the page has a random port'
    page.add_argument('--port', type=int, default=48620, help=port_help)
    page.add_argument('--prism-dir', type=Path, help='data folder of a portable Prism, with the folder instances')
    page.add_argument('--exit-on-stdin-eof', action='store_true', help='stop when the launcher closes stdin')
    return parser.parse_args()


def createSearch(args: argparse.Namespace, data_dir: Path) -> Path:
    """
    Raises:
        SearchFolderError: an option is out of range.
        ConditionError: the condition isn't readable, or a filter covers chunks beyond `--radius`.
        ServerSetupError: the server setup failed.
    """
    if args.seeds <= 0 or args.radius < 0:
        raise SearchFolderError('--seeds needs a number from 1 on, and --radius a number from 0 on')
    condition = conditions.readCondition(args.condition)
    instance = determinism.findInstance(args.instance)
    jars = resolveJars(args)
    settings = SearchSettings(
        instance_name=instance.name,
        world_type=args.world_type or instance.default_world_type,
        radius_chunks=args.radius,
        probe_jar=jars.probe,
        fix_jar=jars.fix,
        server_fingerprint=server_files.computeFingerprint(instance, jars),
    )
    return search_setup.createSearch(data_dir, instance, condition, settings, args.seeds)


def resolveJars(args: argparse.Namespace) -> ProbeJars:
    """
    Raises:
        ServerSetupError: a jar is missing.
    """
    probe_jar = args.probe_jar.expanduser().resolve()
    fix_jar = None if args.fix_jar is None else args.fix_jar.expanduser().resolve()
    for jar in (probe_jar, fix_jar):
        if jar is not None and not jar.is_file():
            raise ServerSetupError(f'{jar} is missing')
    return ProbeJars(probe_jar, fix_jar)


def servePage(args: argparse.Namespace, data_dir: Path) -> int:
    """Serve the search page until Ctrl+C, or until the launcher closes stdin.

    Raises:
        ServerSetupError: a jar is missing.
    """
    app = SearchApp(data_dir, args.prism_dir, resolveJars(args))
    try:
        server = PageServer(app, args.port)
    except OSError as exc:
        LOG.warning('page.port_unavailable', extra={'port': args.port, 'error': str(exc)})
        server = PageServer(app)
    if args.exit_on_stdin_eof:
        threading.Thread(target=shutDownAtStdinEof, args=(server,), daemon=True).start()
    print(f'page: {server.url}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        LOG.info('page.interrupted')
    finally:
        app.stopAndWait()
    return EXIT_SUCCESS


def shutDownAtStdinEof(server: PageServer) -> None:
    sys.stdin.buffer.read()
    server.shutdown()


def printEstimate(args: argparse.Namespace, data_dir: Path) -> None:
    """
    Raises:
        ConditionError: the condition isn't readable.
        CorpusError: the app doesn't have a corpus for the pack and the world type.
        ServerSetupError: Prism doesn't have the instance.
    """
    condition = conditions.readCondition(args.condition)
    instance = determinism.findInstance(args.instance)
    world_type = args.world_type or instance.default_world_type
    data = odds.readOddsData(instance.pack_version, world_type)
    if data is None:
        raise CorpusError(f'the app does not have a corpus for {world_type} worlds of pack {instance.pack_version}')
    estimated = odds.estimateOdds(data, condition)
    speed = search_folder.predictSpeed(data_dir / 'searches', condition)
    print(result_text.formatEstimate(condition, estimated, speed))


def runSearch(folder_path: Path, data_dir: Path, args: argparse.Namespace) -> int:
    """
    Raises:
        SearchFolderError: the search folder is damaged, or the mods changed after the start of the search.
        ServerSetupError: the server setup failed.
        ServerCrashError: servers stop repeatedly without a result.
    """
    folder = SearchFolder(folder_path)
    settings = folder.settings
    instance = determinism.findInstance(settings.instance_name)
    servers_dir = data_dir / 'servers'
    search_setup.prepareServers(folder, instance, ProbeJars(settings.probe_jar, settings.fix_jar), servers_dir)

    limits = ResourceLimits(
        ram_reserve=ByteCount(int(args.ram_reserve * 1024**3)),
        max_servers=max(1, args.cores // CORES_PER_SERVER),
    )
    print(f'search folder: {folder_path}', flush=True)
    try:
        summary = Scheduler(
            folder,
            servers_dir,
            determinism.findJava(instance),
            limits,
            earlier_speed=search_folder.predictSpeed(data_dir / 'searches', folder.condition),
        ).run()
    except KeyboardInterrupt:
        print(f'stopped. Continue with: nhseed resume {folder_path}')
        return EXIT_INTERRUPTED
    folder.storeSpeed(summary.speed)
    print(result_text.formatResults(folder, summary))
    return EXIT_FAILED_SEEDS if summary.failed_seeds else EXIT_SUCCESS


if __name__ == '__main__':
    sys.exit(main())
