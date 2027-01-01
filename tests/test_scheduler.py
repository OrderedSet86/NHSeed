"""Search with real processes of `stub_java.py`. The script stands in for the GTNH server.

Usage:
    $ python3 tests/test_scheduler.py DIR    # run the search in DIR/search until the end
"""

from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
from dataclasses import replace
from pathlib import Path

import psutil
import pytest
from stub_java import CLIENT_ONLY_MODS

from nhseed import search_folder
from nhseed.scheduler import Scheduler
from nhseed.search_folder import SearchFolder
from nhseed.vocabulary import (
    ByteCount,
    CheckOutcome,
    ChestStageFilter,
    ClayFilter,
    Condition,
    EnchantingTableFilter,
    ItemKey,
    Limit,
    LimitKind,
    LootRanking,
    LootTable,
    PrefilterStage,
    ReportFilter,
    ResourceLimits,
    SearchSettings,
    Seed,
    ServerCrashError,
    StructureChestFilter,
    VillagePieceFilter,
)


# lets the servers start on a computer with little RAM
NO_RAM_RESERVE = ByteCount(-(1024**4))
PLATES = StructureChestFilter(
    'plates',
    Limit(LimitKind.AT_LEAST, 2, 2),
    (ItemKey('TConstruct:heavyPlate:15'),),
    60,
    one_chest=True,
)
COAL_RANKING = LootRanking(LootTable({'Coal': 5}, {}), 60)


def testEachSurvivorGetsAReport(tmp_path: Path) -> None:
    folder = createFolder(tmp_path, range(100))
    summary = buildScheduler(tmp_path, folder, max_servers=3).run()

    survivors = set(range(0, 100, 2))
    assert {match.seed for match in summary.matches} == survivors
    assert all(json.loads(folder.buildReportPath(Seed(seed)).read_text())['seed'] == seed for seed in survivors)
    assert (folder.path / 'reports' / 'biomes.json').exists()
    assert not summary.failed_seeds


@pytest.mark.parametrize('crashing_seed', [1000, 4000])
def testSeedOfACrashedServerRunsAgain(tmp_path: Path, crashing_seed: int) -> None:
    folder = createFolder(tmp_path, [0, 2, 4, crashing_seed, 6, 8])
    summary = buildScheduler(tmp_path, folder, max_servers=1).run()
    assert folder.buildReportPath(Seed(crashing_seed)).exists()
    assert len(summary.matches) == 6
    assert not summary.failed_seeds


def testFailedSeedsDoNotStopTheSearch(tmp_path: Path) -> None:
    folder = createFolder(tmp_path, [0, 2000, 2, 3000, 4])
    summary = buildScheduler(tmp_path, folder, max_servers=1).run()
    assert sorted(summary.failed_seeds) == [2000, 3000]
    assert all(folder.buildReportPath(Seed(seed)).exists() for seed in (0, 2, 4))


def testServerThatNeverWorksStopsTheSearch(tmp_path: Path) -> None:
    folder = createFolder(tmp_path, [2, 4])
    scheduler = Scheduler(folder, tmp_path / 'servers', Path('/bin/false'), ResourceLimits(NO_RAM_RESERVE, 1))
    with pytest.raises(ServerCrashError, match='without a result'):
        scheduler.run()


@pytest.mark.parametrize('max_servers', [1, 4])
def testSearchLeavesOutClientOnlyMods(tmp_path: Path, max_servers: int) -> None:
    folder = createFolder(tmp_path, range(0, 16, 2))
    template_dir = tmp_path / 'servers' / 'template'
    for mod_name in (*CLIENT_ONLY_MODS, 'worldgen.jar'):
        (template_dir / 'mods' / mod_name).touch()

    scheduler = buildScheduler(tmp_path, folder, max_servers)
    assert scheduler.run().finished
    assert scheduler.progress.excluded_mods == CLIENT_ONLY_MODS
    assert scheduler.progress.crash_log is None
    assert [path.name for path in (template_dir / 'mods').iterdir()] == ['worldgen.jar']
    assert buildScheduler(tmp_path, folder, max_servers).progress.excluded_mods == CLIENT_ONLY_MODS


def testSecondRunChecksOnlyTheUnfinishedSeeds(tmp_path: Path) -> None:
    folder = createFolder(tmp_path, range(20))
    buildScheduler(tmp_path, folder, max_servers=1).run()
    rows_path = folder.path / 'prefilter' / 'batch-0001.jsonl'
    kept_rows = rows_path.read_text().splitlines(keepends=True)[:7]
    # a stopped server leaves an incomplete last line
    rows_path.write_text(''.join(kept_rows) + '{"seed": 1')
    folder.buildReportPath(Seed(4)).unlink()

    summary = buildScheduler(tmp_path, SearchFolder(folder.path), max_servers=1).run()
    second_batch = (folder.path / 'prefilter' / 'batch-0002.txt').read_text().split()
    assert second_batch == [str(seed) for seed in range(7, 20)]
    assert folder.buildReportPath(Seed(4)).exists()
    assert len(summary.matches) == 10


def testReportFilterDropsSeedsAndRanksNearMissesLast(tmp_path: Path) -> None:
    clay = ClayFilter('clay', Limit(LimitKind.AT_LEAST, 80, 30), 8)
    folder = createFolder(tmp_path, [5000, 2, 5002, 4, 2000], (clay,))
    summary = buildScheduler(tmp_path, folder, max_servers=2).run()
    assert [match.seed for match in summary.matches] == [2, 4, 5000, 5002]
    assert summary.failed_seeds == (2000,)

    strict_folder = createFolder(
        tmp_path / 'strict',
        [5000, 2],
        (ClayFilter('clay', Limit(LimitKind.AT_LEAST, 80, 80), 8),),
    )
    scheduler = buildScheduler(tmp_path / 'strict', strict_folder, max_servers=1)
    summary = scheduler.run()
    assert [match.seed for match in summary.matches] == [2]
    (closest,) = scheduler.progress.closest
    assert closest.seed == 5000
    assert [check.outcome for check in closest.checks] == [CheckOutcome.PASSED, CheckOutcome.MISSED]
    assert scheduler.progress.rejections == (0, 1)
    # a second run takes the values from the stored reports
    assert buildScheduler(tmp_path / 'strict', strict_folder, max_servers=1).run().matches == summary.matches


def testChestStageDropsSeedsAndSortsByLoot(tmp_path: Path) -> None:
    folder = createFolder(tmp_path, [1, 2, 6000, 7000, 8, 4], (), (PLATES,), COAL_RANKING)
    summary = buildScheduler(tmp_path, folder, max_servers=1).run()
    assert [match.seed for match in summary.matches] == [7000, 8, 4, 2]
    assert [match.loot_value for match in summary.matches] == [35_000, 40, 20, 10]
    assert all(len(match.findings) == 2 for match in summary.matches)
    assert not folder.buildReportPath(Seed(6000)).exists()

    # a second run takes the chests from the stored rows
    assert buildScheduler(tmp_path, SearchFolder(folder.path), max_servers=1).run().matches == summary.matches


def testInterruptedChestStageContinues(tmp_path: Path) -> None:
    # the chest stage drops the seeds from 6000 on
    seeds = [2, 4, *range(6000, 6236, 2)]
    folder = createFolder(tmp_path, seeds, (), (PLATES,), COAL_RANKING)
    matches = buildScheduler(tmp_path, folder, max_servers=2).run().matches
    assert [match.seed for match in matches] == [4, 2]
    chest_rows = sorted((folder.path / PrefilterStage.CHESTS.value).glob('batch-*.jsonl'))
    assert [len(path.read_text().splitlines()) for path in chest_rows] == [50, 50, 20]

    chest_rows[0].write_text('')
    chest_rows[1].unlink()
    assert buildScheduler(tmp_path, SearchFolder(folder.path), max_servers=1).run().matches == matches


def testSpeedComesFromTheServers(tmp_path: Path) -> None:
    folder = createFolder(tmp_path, [1, 2])
    folder.storeSpeed(buildScheduler(tmp_path, folder, max_servers=1).run().speed)
    speed = search_folder.predictSpeed(tmp_path, folder.condition)
    assert (speed.prefilter_seconds_per_seed, speed.warm_seconds_per_seed) == (0.25, 0.02)
    assert speed.boot_seconds is not None

    enchanting_table = EnchantingTableFilter('table', Limit(LimitKind.AT_MOST, 300, 300))
    other_condition = replace(folder.condition, prefilter_filters=(enchanting_table,))
    assert search_folder.predictSpeed(tmp_path, other_condition) == replace(speed, prefilter_seconds_per_seed=None)


def testEachServerChecksAShareOfTheSeeds(tmp_path: Path) -> None:
    folder = createFolder(tmp_path, range(1, 200, 2))
    buildScheduler(tmp_path, folder, max_servers=3).run()
    batches = sorted((folder.path / PrefilterStage.SITES.value).glob('batch-*.txt'))
    assert [len(path.read_text().split()) for path in batches] == [34, 34, 32]


def testSecondReaderKeepsTheUnfinishedReports(tmp_path: Path) -> None:
    folder = createFolder(tmp_path, [2])
    report_path = folder.createGeneratingDir(0) / 'seed-2.json'
    report_path.touch()
    SearchFolder(folder.path)
    assert report_path.exists()


def testStoppedSearchContinues(tmp_path: Path) -> None:
    folder = createFolder(tmp_path, range(0, 100_000, 2))
    stop_requested = threading.Event()
    limits = ResourceLimits(NO_RAM_RESERVE, 1)
    scheduler = Scheduler(folder, tmp_path / 'servers', tmp_path / 'java', limits, stop_requested)
    threading.Timer(1, stop_requested.set).start()
    assert not scheduler.run().finished
    assert scheduler.progress.servers == ()
    assert scheduler.progress.checked_seeds > 0
    second_run = buildScheduler(tmp_path, SearchFolder(folder.path), max_servers=1)
    assert second_run.progress.checked_seeds >= scheduler.progress.checked_seeds


def testSearchStoppedWithEmptyQueuesIsNotFinished(tmp_path: Path) -> None:
    # the only server has the only batch
    folder = createFolder(tmp_path, [9001])
    stop_requested = threading.Event()
    limits = ResourceLimits(NO_RAM_RESERVE, 1)
    scheduler = Scheduler(folder, tmp_path / 'servers', tmp_path / 'java', limits, stop_requested)
    threading.Timer(1, stop_requested.set).start()
    assert not scheduler.run().finished
    assert scheduler.progress.checked_seeds == 0


def testServersExitWhenTheHelperIsKilled(tmp_path: Path) -> None:
    createFolder(tmp_path, range(0, 100_000, 2))
    helper = subprocess.Popen([sys.executable, __file__, str(tmp_path)])
    children: list[psutil.Process] = []
    deadline = time.monotonic() + 20
    while len(children) < 2 and time.monotonic() < deadline:
        children = psutil.Process(helper.pid).children()
        time.sleep(0.05)
    assert len(children) == 2

    helper.kill()
    helper.wait()
    _, running = psutil.wait_procs(children, timeout=10)
    assert not running


def createFolder(
    tmp_path: Path,
    seeds: range | list[int],
    report_filters: tuple[ReportFilter, ...] = (),
    chest_filters: tuple[ChestStageFilter, ...] = (),
    loot_ranking: LootRanking | None = None,
) -> SearchFolder:
    createStubServer(tmp_path)
    blacksmith = VillagePieceFilter('blacksmith', Limit(LimitKind.AT_MOST, 300, 300), ('House2',))
    condition = Condition('test', (blacksmith,), report_filters, chest_filters, loot_ranking)
    settings = SearchSettings('instance', 'RWG', 8, Path('probe.jar'), None, 'fingerprint')
    search_folder.createSearchFolder(tmp_path / 'search', condition, settings, [Seed(seed) for seed in seeds])
    return SearchFolder(tmp_path / 'search')


def createStubServer(tmp_path: Path) -> Path:
    template_dir = tmp_path / 'servers' / 'template'
    (template_dir / 'mods').mkdir(parents=True)
    (template_dir / 'lwjgl3ify-forgePatches.jar').touch()
    (template_dir / 'java9args.txt').touch()
    stub_path = Path(__file__).with_name('stub_java.py')
    (tmp_path / 'java').write_text(f'#!/bin/sh\nexec "{sys.executable}" "{stub_path}" "$@"\n')
    (tmp_path / 'java').chmod(0o755)
    return tmp_path / 'java'


def buildScheduler(tmp_path: Path, folder: SearchFolder, max_servers: int) -> Scheduler:
    return Scheduler(folder, tmp_path / 'servers', tmp_path / 'java', ResourceLimits(NO_RAM_RESERVE, max_servers))


if __name__ == '__main__':
    search_dir = Path(sys.argv[1])
    buildScheduler(search_dir, SearchFolder(search_dir / 'search'), max_servers=2).run()
