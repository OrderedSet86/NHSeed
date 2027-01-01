"""Create the folder of a search, and prepare the servers of a search."""

from __future__ import annotations

import random
import time
from collections.abc import Collection, Iterable
from pathlib import Path

from nhseed import measures, search_folder, server_files
from nhseed.search_folder import SearchFolder
from nhseed.vocabulary import (
    Condition,
    CovenCircleFilter,
    PrismInstance,
    ProbeJars,
    SearchFolderError,
    SearchSettings,
    Seed,
    ServerSetupError,
)


def createSearch(
    data_dir: Path,
    instance: PrismInstance,
    condition: Condition,
    settings: SearchSettings,
    seed_count: int,
) -> Path:
    """
    Raises:
        ConditionError: a filter covers chunks beyond the radius of `settings`.
        SearchFolderError: a search with the name started in this second.
        ServerSetupError: the pack doesn't have the world type of `settings`.
    """
    measures.checkReportRadius(condition, settings.radius_chunks)
    if settings.world_type not in instance.world_types:
        world_types = ', '.join(instance.world_types)
        raise ServerSetupError(f'bad --world-type {settings.world_type!r} (expected one of {world_types})')
    return createFolder(data_dir, condition, settings, drawSeeds(seed_count))


def createFolder(
    data_dir: Path,
    condition: Condition,
    settings: SearchSettings,
    seeds: Iterable[Seed],
) -> Path:
    """
    Raises:
        SearchFolderError: a search with the name started in this second.
    """
    folder_path = data_dir / 'searches' / f'{time.strftime("%Y-%m-%d-%H%M%S")}-{condition.name}'
    search_folder.createSearchFolder(folder_path, condition, settings, seeds)
    return folder_path


def drawSeeds(seed_count: int, used_seeds: Collection[Seed] = ()) -> list[Seed]:
    # Minecraft's seeds are signed 64-bit integers
    MIN_SEED = -(2**63)
    used = set(used_seeds)
    seeds: set[Seed] = set()
    while len(seeds) < seed_count:
        seed = Seed(MIN_SEED + random.getrandbits(64))
        if seed not in used:
            seeds.add(seed)
    return list(seeds)


def prepareServers(
    folder: SearchFolder,
    instance: PrismInstance,
    jars: ProbeJars,
    servers_dir: Path,
) -> None:
    """
    Raises:
        SearchFolderError: the mods changed after the start of the search.
        ServerSetupError: the server setup failed.
    """
    if server_files.prepareTemplate(instance, jars, servers_dir) != folder.settings.server_fingerprint:
        raise SearchFolderError(
            f'the mods of {instance.name} or the probe jar changed after the start of this search. Start a new search',
        )
    if any(isinstance(entry, CovenCircleFilter) for entry in folder.condition.prefilter_filters):
        server_files.checkCovenScanSupport(servers_dir)
