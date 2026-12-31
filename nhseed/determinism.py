"""Call the scripts of the gtnh-determinism submodule.

The scripts have hyphens in their names and stop with `SystemExit`. This module loads the scripts by path, and raises
`ServerSetupError` in place of `SystemExit`.
"""

from __future__ import annotations

import importlib.util
import json
import logging
import math
import re
import sys
import time
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager, redirect_stdout
from functools import lru_cache
from pathlib import Path
from types import ModuleType
from typing import Any

from nhseed.vocabulary import Finding, LootTable, Position, PrismInstance, ServerSetupError


LOG = logging.getLogger(__name__)

_SUBMODULE_DIR = Path(__file__).resolve().parent.parent / 'vendor' / 'gtnh-determinism'
_SEEDLIB_DIR = _SUBMODULE_DIR.with_name('gtnh-seedlib')
VIEWER_DIR = _SEEDLIB_DIR / 'routemap'
# the master branch of DreamAssemblerXXL has another format of the mod lists. The commit has the format that
# routemap-bootstrap.py reads, for packs up to 2.9.3
_PACK_FILES_URL = (
    'https://raw.githubusercontent.com/GTNewHorizons/DreamAssemblerXXL/a7888663af422e8f4881cea136743f3cdeb85173'
)


def listInstances(prism_dir: Path | None = None) -> list[PrismInstance]:
    """List the instances with Minecraft 1.7.10 and Forge.

    Args:
        prism_dir: data folder of a portable Prism, in addition to the usual folders.
    """
    bootstrap = _loadScript('scripts/routemap-bootstrap.py')
    prism_dirs = [*bootstrap.prism_roots(), *([] if prism_dir is None else [prism_dir])]
    unique_dirs = {path.resolve(): path for path in prism_dirs if (path / 'instances').is_dir()}
    records = {record['name']: record for record in bootstrap.find_instances(list(unique_dirs.values()))}
    return [_describeInstance(record) for _, record in sorted(records.items())]


def findInstance(name: str, prism_dir: Path | None = None) -> PrismInstance:
    """
    Raises:
        ServerSetupError: Prism doesn't have a GTNH instance of that name.
    """
    instances = {instance.name: instance for instance in listInstances(prism_dir)}
    if name not in instances:
        listed = '\n'.join(f'  {known_name}' for known_name in instances) or '  none'
        raise ServerSetupError(f'no Prism instance {name!r}. Instances with Minecraft 1.7.10 and Forge:\n{listed}')
    return instances[name]


def _describeInstance(record: Mapping[str, Any]) -> PrismInstance:
    default_world_type, world_types = _loadScript('scripts/routemap-bootstrap.py').world_types(record)
    return PrismInstance(
        name=record['name'],
        minecraft_dir=record['minecraft'],
        pack_version=record['pack_version'],
        default_world_type=default_world_type,
        world_types=tuple(world_types),
        bootstrap_record=record,
    )


def findJava(instance: PrismInstance) -> Path:
    """
    Raises:
        ServerSetupError: Prism doesn't have a Java version from the range in the instance name.
    """
    java: Path | None = _loadScript('scripts/routemap-bootstrap.py').find_jre(instance.bootstrap_record)
    if java is None:
        raise ServerSetupError(
            f'Prism has no Java for {instance.name}. Start the instance once in Prism, so Prism downloads Java',
        )
    return java


def assembleServer(instance: PrismInstance, server_dir: Path, jars: list[Path]) -> None:
    """Build a dedicated server from the mods and the config of the instance, and replace the server in `server_dir`.

    Raises:
        ServerSetupError: a download failed, or a file of the instance is missing.
    """
    log_path = server_dir.with_suffix('.log')
    log_path.parent.mkdir(parents=True, exist_ok=True)
    LOG.info('server.assembling', extra={'instance': instance.name, 'log': str(log_path)})
    # the scripts print advice about routemaps
    with log_path.open('w', encoding='utf-8') as log_file, redirect_stdout(log_file), _raisingSetupError():
        _loadAssembler().assemble(instance.bootstrap_record, server_dir, force=True)
        _loadScript('scripts/make-routemap.py').deploy_jars(server_dir, jars)
    if 'warning:' in log_path.read_text(encoding='utf-8'):
        LOG.warning('server.assembled.with_warnings', extra={'log': str(log_path)})


@lru_cache
def _loadAssembler() -> ModuleType:
    bootstrap = _loadScript('scripts/routemap-bootstrap.py')
    fetch = bootstrap.fetch

    def fetchWithRetry(url: str, binary: bool = True) -> bytes | str:
        """
        Raises:
            RuntimeError: the server doesn't have the file, or the last attempt failed.
        """
        PAUSES_SECONDS = (3, 10, 20)
        for pause_seconds in (*PAUSES_SECONDS, None):
            try:
                content: bytes | str = fetch(url, binary)
                return content
            except (OSError, RuntimeError) as exc:
                # fetch() raises RuntimeError with the status, such as `https://example.org/a.jar -> HTTP 404`
                if pause_seconds is None or '-> HTTP 4' in str(exc):
                    raise RuntimeError(f'could not download {url}: {exc}') from exc
                LOG.warning('download.failed', extra={'url': url, 'error': str(exc)})
                time.sleep(pause_seconds)
        raise AssertionError('the last attempt returns or raises')

    vars(bootstrap).update(
        ASSETS_URL=f'{_PACK_FILES_URL}/gtnh-assets.json',
        MODPACK_URL=f'{_PACK_FILES_URL}/gtnh-modpack.json',
        MANIFEST_URL=f'{_PACK_FILES_URL}/releases/manifests/{{version}}.json',
        fetch=fetchWithRetry,
    )
    return bootstrap


def writeServerProperties(server_dir: Path, preferred_port: int, world_type: str) -> None:
    """Accept the EULA too, and take the first free port from `preferred_port` on.

    Raises:
        ServerSetupError: 20 ports in a row are taken.
    """
    # the probe discards the world of this seed
    BOOT_SEED = 1
    make_routemap = _loadScript('scripts/make-routemap.py')
    with _raisingSetupError():
        port = make_routemap.free_port(preferred_port)
        make_routemap.write_server_properties(server_dir, BOOT_SEED, port, world_type)


def findLaunchJar(server_dir: Path) -> str:
    """
    Raises:
        ServerSetupError: `server_dir` doesn't have a launch jar.
    """
    with _raisingSetupError():
        name: str = _loadScript('scripts/make-routemap.py').launch_jar(server_dir)
    return name


def makeRoutemap(
    instance: PrismInstance,
    seed: int,
    world_type: str,
    server_dir: Path,
    working_dir: Path,
) -> Path:
    """Return the folder with the files of the routemap. The server in `server_dir` generates the world.

    Raises:
        ServerSetupError: a server or a script of the routemap failed.
    """
    FIRST_PORT = 25600
    worlds_dir = working_dir / 'worlds'
    make_routemap = _loadScript('scripts/make-routemap.py')
    run_java = make_routemap.run_java

    def runJavaWithProgress(
        server: Path,
        java: Path,
        properties: Mapping[str, str],
        log_path: Path,
        *rest: object,
    ) -> Path:
        progress_path = log_path.with_suffix('.progress.json')
        progress_path.unlink(missing_ok=True)
        finished_log: Path = run_java(server, java, {**properties, 'probe.progress': progress_path}, log_path, *rest)
        return finished_log

    vars(make_routemap).update(run_java=runJavaWithProgress)
    with _raisingSetupError():
        biome_colors, client_jar = _loadAssembler().palette_sources(instance.bootstrap_record)
        options = {
            'seed': seed,
            'server': server_dir,
            'java': findJava(instance),
            'out': worlds_dir,
            'scratch': working_dir,
            'pack': instance.pack_version,
            'level-type': world_type,
            'seedlib': _SEEDLIB_DIR,
            'port': FIRST_PORT,
            'amidst': biome_colors,
            'mc-jar': client_jar,
        }
        given_options = [f'--{name}={value}' for name, value in options.items() if value is not None]
        sys.argv = ['make-routemap.py', *given_options, '--keep-scratch']
        make_routemap.main()
    return worlds_dir / str(seed)


def findNearestVillagePiece(row: Mapping[str, object], pieces: Iterable[str]) -> Finding | None:
    """Measure from the predicted spawn point to the centre of the piece, and skip a piece that RWG2 doesn't build."""
    # findNearestBuiltPiece() searches for a regex. A bare `House2` matches the end of `PlainsSmallHouse2` too
    piece_regex = rf'\b(?:{"|".join(map(re.escape, pieces))})'
    site = _loadScript('seedsearch/prefilter_sites.py').findNearestBuiltPiece(row, piece_regex)
    return None if site is None else Finding(site.distance, Position(site.x, site.z))


def listBuiltCovenCells(row: Mapping[str, object]) -> list[Mapping[str, Any]]:
    cells: list[Mapping[str, Any]] = _loadScript('seedsearch/prefilter_sites.py').listBuiltCovenCells(row)
    return cells


def computeLootValue(
    chests: Iterable[Mapping[str, Any]],
    spawn: Position,
    table: LootTable,
    radius_chunks: int,
) -> float:
    loot_score = _loadScript('seedsearch/loot-score.py')
    scored_chests = [loot_score.Chest('', '', chest['pos'], chest.get('items', [])) for chest in chests]
    nearby_chests = loot_score.Seed(None, (spawn.x, 0, spawn.z), scored_chests).in_scope(radius_chunks)
    value: float = loot_score.score_seed(
        nearby_chests,
        {loot_score.norm(name): item_value for name, item_value in table.item_values.items()},
        {loot_score.norm(name): cap for name, cap in table.item_caps.items()},
    )[0]
    return value


def _loadScript(relative_path: str) -> ModuleType:
    script_path = _SUBMODULE_DIR / relative_path
    module_name = 'nhseed_vendor_' + script_path.stem.replace('-', '_')
    if module_name in sys.modules:
        return sys.modules[module_name]
    if not script_path.is_file():
        raise ServerSetupError(f'{script_path} is missing. Run `git submodule update --init` in the NHseed repository')

    spec = importlib.util.spec_from_file_location(module_name, script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    # @dataclass looks up the module of a class in sys.modules
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


@contextmanager
def _raisingSetupError() -> Iterator[None]:
    try:
        yield
    except (SystemExit, OSError, RuntimeError) as exc:
        raise ServerSetupError(str(exc).removeprefix('error: ')) from exc


### vocabulary #########################################################################################################


class Report:
    """Full generation report of one seed."""

    def __init__(self, report_path: Path) -> None:
        self._seed_report = _loadScript('scripts/searchlib.py').SeedReport(report_path)
        veins_path = report_path.with_name(f'{report_path.name}.veincache.json')
        self._veins: list[Mapping[str, Any]] = json.loads(veins_path.read_text(encoding='utf-8'))

    def countClay(self, radius_chunks: int) -> int:
        clay_blocks: int = self._seed_report.clay(radius_chunks)
        return clay_blocks

    def listChests(self) -> list[Mapping[str, Any]]:
        return [chest for chunk in self._seed_report.chunks.values() for chest in chunk.get('chests', [])]

    def findHeight(self, position: Position) -> int | None:
        """Return the height of the chest at the position, or of the ground or water surface there.

        The height is null outside the chunks of the report.
        """
        SEA_LEVEL = 62
        x, z = position.x, position.z
        chunk = self._seed_report.chunks.get(f'{x >> 4},{z >> 4}')
        if chunk is None:
            return None
        for chest in chunk.get('chests', []):
            chest_x, chest_y, chest_z = chest['pos']
            if (chest_x, chest_z) == (x, z):
                return int(chest_y)

        # two hexadecimal digits for each column, in rows from north to south
        surface: str | None = chunk.get('surf')
        if surface is None:
            return None
        start = 2 * (16 * (z & 15) + (x & 15))
        return max(SEA_LEVEL, int(surface[start : start + 2], 16))

    def findNearestVein(self, mixes: Iterable[str]) -> Finding | None:
        spawn_x, _, spawn_z = self._seed_report.spawn
        wanted_mixes = set(mixes)
        findings = []
        for vein in self._veins:
            if vein.get('layer') not in wanted_mixes or 'placement' not in vein:
                continue
            placement = vein['placement']
            x = (placement['veinWestX'] + placement['veinEastX']) // 2
            z = (placement['veinNorthZ'] + placement['veinSouthZ']) // 2
            findings.append(Finding(math.hypot(x - spawn_x, z - spawn_z), Position(x, z, placement.get('veinMinY'))))
        return min(findings, key=lambda finding: finding.value, default=None)
