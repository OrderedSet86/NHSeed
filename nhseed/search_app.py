"""State of the search page: the runs in the data folder, and the running search.

A run is a search folder with two more files:

    run.json      title, start time, pack version, and the earlier run of a run that allows one miss
    state.json    state of the run at the last change, in the format that the page reads
"""

from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections.abc import Mapping
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Any

import psutil

from nhseed import (
    conditions,
    corpus,
    determinism,
    host,
    measures,
    odds,
    one_miss,
    ranking,
    routemaps,
    search_folder,
    search_setup,
    server_files,
)
from nhseed.odds import OddsData
from nhseed.routemaps import FREE_DISK_GIB, RoutemapMaker, RoutemapRequest, SearchView
from nhseed.scheduler import Scheduler
from nhseed.search_folder import SearchFolder
from nhseed.server_process import CORES_PER_SERVER, HEAP_GIB
from nhseed.vocabulary import (
    ByteCount,
    CheckedSeed,
    CheckOutcome,
    Condition,
    ConditionError,
    CorpusError,
    Finding,
    NhseedError,
    Position,
    PrismInstance,
    ProbeJars,
    ResourceLimits,
    SearchFolderError,
    SearchProgress,
    SearchSettings,
    SearchSpeed,
    SeedMatch,
    ServerCrashError,
    ServerSetupError,
    ServerStatus,
)


LOG = logging.getLogger(__name__)

SERVER_RAM_GIB = HEAP_GIB + 2
_GIB = 1024**3
_CARD_KEYS = ('status', 'checked', 'seeds', 'matchCount', 'elapsedSeconds', 'secondsLeft')


class SearchApp:
    """`SearchApp` runs one search at a time. The methods are thread-safe."""

    def __init__(self, data_dir: Path, prism_dir: Path | None, jars: ProbeJars) -> None:
        self._data_dir = data_dir
        self._prism_dir = prism_dir
        self._jars = jars
        self._lock = threading.RLock()
        self._active: RunningSearch | None = None
        self._servers_lock = threading.Lock()
        search_view = SearchView(self._servers_lock, self._findActiveFingerprint, self._measureUnclaimedRam)
        self._routemap_maker = RoutemapMaker(data_dir, prism_dir, jars, search_view)
        condition_paths = sorted((data_dir / 'searches').glob('*/condition.json'))
        self._runs = {path.parent.name: run for path in condition_paths if (run := _readRun(path.parent)) is not None}

    def describeSetup(self) -> dict[str, object]:
        total_ram_gib = psutil.virtual_memory().total / _GIB
        total_cores = psutil.cpu_count() or 1
        instances = [self._describeInstance(instance) for instance in determinism.listInstances(self._prism_dir)]
        return {
            'computer': {
                'totalCores': total_cores,
                'coresPerServer': CORES_PER_SERVER,
                'serverRamGb': SERVER_RAM_GIB,
                'routemapDiskGb': FREE_DISK_GIB,
                'reserveGb': min(10, max(2, round(total_ram_gib / 6))),
            },
            'instances': sorted(instances, key=_buildInstanceKey, reverse=True),
            'presets': [
                _describeCondition(conditions.readCondition(path.stem), path.stem)
                for path in sorted(conditions.PRESETS_DIR.glob('*.json'))
            ],
            'fixJar': None if self._jars.fix is None else str(self._jars.fix),
        }

    def describeState(self, viewed_id: str | None) -> dict[str, object]:
        with self._lock:
            self._refreshActive()
            runs = [run.describeCard() for run in reversed(self._runs.values())]
            viewed = self._runs.get(viewed_id or '')
            return {
                'freeRamGb': int(host.measureAvailableRam() / _GIB),
                'runs': runs,
                'viewed': None if viewed is None else self._describeViewed(viewed),
                'routemap': self._routemap_maker.describe(),
                'routemaps': self._routemap_maker.listRoutemaps(),
                'routemapSeconds': self._routemap_maker.estimateSeconds(),
            }

    def _describeViewed(self, run: Run) -> dict[str, object]:
        return {
            **run.describe(),
            'blockedReason': self._explainBlock(run),
            'canAllowMiss': run.canAllowMiss(),
            'routemapFolder': routemaps.buildFolderName(run.settings.server_fingerprint, run.settings.world_type),
        }

    def estimate(
        self,
        raw_conditions: list[Mapping[str, Any]],
        instance_name: str,
        world_type: str,
    ) -> list[dict[str, object]]:
        """
        Raises:
            ConditionError: a condition isn't valid.
            ServerSetupError: Prism doesn't have the instance.
        """
        instance = determinism.findInstance(instance_name, self._prism_dir)
        data = _readOddsData(instance.pack_version, world_type)
        parsed = [_parseCondition(raw_condition) for raw_condition in raw_conditions]
        return [
            {
                **_estimateCondition(condition, data),
                'speed': _describeSpeed(search_folder.predictSpeed(self._data_dir / 'searches', condition)),
            }
            for condition in parsed
        ]

    def start(self, raw_condition: Mapping[str, Any], request: Mapping[str, Any]) -> str:
        """
        Raises:
            ConditionError: the condition isn't valid.
            SearchFolderError: another search runs.
            ServerSetupError: the instance can't run a search.
        """
        DEFAULT_RADIUS_CHUNKS = 8
        condition = _parseCondition(raw_condition)
        instance = self._findReleaseInstance(request['instance'])
        used_fix_jar = self._findUsedFixJar(instance)
        radius_chunks = max([DEFAULT_RADIUS_CHUNKS, *map(measures.computeReportRadius, condition.report_filters)])
        with self._lock:
            self._checkIdle()
            settings = SearchSettings(
                instance_name=instance.name,
                world_type=request['worldType'],
                radius_chunks=radius_chunks,
                probe_jar=self._jars.probe,
                fix_jar=self._jars.fix,
                server_fingerprint=server_files.computeFingerprint(instance, self._jars),
            )
            path = search_setup.createSearch(self._data_dir, instance, condition, settings, int(request['seeds']))
            record = {
                'title': str(raw_condition.get('title', '')),
                'startedAt': time.time(),
                'packVersion': instance.pack_version,
                'fixModVersion': None if used_fix_jar is None else server_files.readModVersion(used_fix_jar),
            }
            return self._startRun(Run(path, condition, settings, record, _createState(int(request['seeds']))), request)

    def allowMiss(self, run_id: str, request: Mapping[str, Any]) -> str:
        """Start a run with the seeds of a finished run that fail one filter, and return the id of the new run.

        Raises:
            SearchFolderError: another search runs, or the seeds of the finished run can't continue.
        """
        with self._lock:
            self._checkIdle()
            finished = self._findRun(run_id)
            blocked_reason = self._explainBlock(finished)
            if blocked_reason is not None or not finished.canAllowMiss():
                raise SearchFolderError(blocked_reason or 'this run has matches, or has one filter only')
            condition = one_miss.allowOneMiss(finished.condition)
            path = search_setup.createFolder(self._data_dir, condition, finished.settings, [])
            record = {**finished.record, 'startedAt': time.time(), 'finishedRun': run_id}
            return self._startRun(Run(path, condition, finished.settings, record, _createState(0)), request)

    def resume(self, run_id: str, request: Mapping[str, Any], more_seeds: int = 0) -> None:
        """
        Raises:
            SearchFolderError: another search runs, or the search can't continue.
        """
        with self._lock:
            self._checkIdle()
            run = self._findRun(run_id)
            blocked_reason = self._explainBlock(run)
            if blocked_reason is not None:
                raise SearchFolderError(blocked_reason)
            if more_seeds:
                search_folder.addSeeds(run.path, search_setup.drawSeeds(more_seeds, SearchFolder(run.path).seeds))
                run.state['seeds'] += more_seeds
            self._startThread(run, request)

    def stop(self) -> None:
        with self._lock:
            if self._active is not None:
                self._active.stop_requested.set()

    def stopAndWait(self) -> None:
        self.stop()
        if self._active is not None:
            self._active.thread.join()
        self._routemap_maker.stopAndWait()

    def makeRoutemap(self, request: Mapping[str, Any]) -> str:
        """Start the routemap, and return the seed of the world.

        Raises:
            RoutemapError: the seed isn't valid, or `RoutemapMaker` can't start the routemap.
            ServerSetupError: the instance can't run a server with the world type.
        """
        seed = routemaps.parseSeed(request['seed'])
        instance = self._findReleaseInstance(request['instance'])
        world_type = request['worldType']
        if world_type not in instance.world_types:
            raise ServerSetupError(f'{instance.name} does not have the world type {world_type!r}')
        with self._lock:
            self._routemap_maker.start(
                RoutemapRequest(
                    seed=seed,
                    instance=instance,
                    world_type=world_type,
                    server_fingerprint=server_files.computeFingerprint(instance, self._jars),
                    ram_reserve=_toBytes(float(request['reserveGb'])),
                    keep_awake=bool(request.get('keepAwake', True)),
                ),
            )
        return str(seed)

    def stopRoutemap(self) -> None:
        self._routemap_maker.stop()

    def findRoutemapPage(self, folder_name: str, page_name: str) -> Path | None:
        return self._routemap_maker.findPage(folder_name, page_name)

    def changeReserve(self, reserve_gib: float) -> None:
        self._routemap_maker.changeReserve(_toBytes(reserve_gib))
        with self._lock:
            if self._active is not None and self._active.scheduler is not None:
                limits = self._active.scheduler.limits
                self._active.scheduler.limits = replace(limits, ram_reserve=_toBytes(reserve_gib))
                self._active.run.state['reserveGb'] = reserve_gib

    def star(self, run_id: str, seed: str, *, starred: bool) -> None:
        with self._lock:
            run = self._findRun(run_id)
            others = [entry for entry in run.state['starred'] if entry != seed]
            run.state['starred'] = [*others, seed] if starred else others
            run.store()

    def _startRun(self, run: Run, request: Mapping[str, Any]) -> str:
        (run.path / 'run.json').write_text(json.dumps(run.record), encoding='utf-8')
        self._runs[run.path.name] = run
        self._startThread(run, request)
        return run.path.name

    def _startThread(self, run: Run, request: Mapping[str, Any]) -> None:
        limits = ResourceLimits(_toBytes(float(request['reserveGb'])), max(1, int(request['servers'])))
        run.state.update(status='running', message='', phase='preparing', servers=[], reserveGb=request['reserveGb'])
        active = RunningSearch(run, limits, keep_awake=bool(request.get('keepAwake', True)))
        active.thread = threading.Thread(target=self._runSearch, args=(active,), name='search')
        self._active = active
        active.thread.start()

    def _runSearch(self, active: RunningSearch) -> None:
        state = active.run.state
        # an unexpected exception ends the thread, and these values stay
        status, message = 'crashed', 'The app had an unexpected error. The error is in app.log'
        try:
            folder = self._openFolder(active.run)
            servers_dir = self._data_dir / 'servers'
            instance = determinism.findInstance(folder.settings.instance_name, self._prism_dir)
            java = determinism.findJava(instance)
            with self._servers_lock:
                search_setup.prepareServers(folder, instance, self._jars, servers_dir)
            earlier_speed = search_folder.predictSpeed(self._data_dir / 'searches', folder.condition)
            scheduler = Scheduler(
                folder,
                servers_dir,
                java,
                active.limits,
                active.stop_requested,
                earlier_speed,
                self._routemap_maker.measureUnclaimedRam,
            )
            active.scheduler = scheduler
            with host.keepingAwake(enabled=active.keep_awake):
                summary = scheduler.run()
            if summary.speed.prefilter_seconds_per_seed is not None:
                folder.storeSpeed(summary.speed)
            status, message = 'finished' if summary.finished else 'stopped', ''
        except ServerCrashError as exc:
            status, message = 'crashed', str(exc)
        except NhseedError as exc:
            LOG.warning('search.failed', extra={'error': str(exc)})
            status, message = 'failed', str(exc)
        finally:
            with self._lock:
                self._refreshActive()
                state.update(status=status, message=message, phase='', servers=[])
                active.run.store()
                self._active = None

    def _openFolder(self, run: Run) -> SearchFolder:
        """
        Raises:
            SearchFolderError: a folder of the run isn't complete, or the run doesn't have a seed.
        """
        folder = SearchFolder(run.path)
        if folder.seeds:
            return folder
        run.state['phase'] = 'choosing'
        one_miss.storeSeeds(SearchFolder(self._findRun(run.record['finishedRun']).path), folder)
        folder = SearchFolder(run.path)
        run.state.update(seeds=len(folder.seeds), phase='preparing')
        return folder

    def _refreshActive(self) -> None:
        STORE_SECONDS = 15
        active = self._active
        if active is None:
            return
        active.run.state['elapsedSeconds'] = active.earlier_seconds + time.monotonic() - active.started
        if active.scheduler is None:
            active.run.state['copiedShare'] = self._measureCopiedShare(active.run.settings.instance_name)
            return
        active.run.update(active.scheduler.progress)
        active.run.state['phase'] = ''
        if time.monotonic() - active.last_store > STORE_SECONDS:
            active.last_store = time.monotonic()
            active.run.store()

    def _measureCopiedShare(self, instance_name: str) -> float:
        try:
            instance = determinism.findInstance(instance_name, self._prism_dir)
        except ServerSetupError:
            return 0
        return server_files.measureCopiedShare(instance, self._data_dir / 'servers')

    def _findActiveFingerprint(self) -> str | None:
        active = self._active
        return None if active is None else active.run.settings.server_fingerprint

    def _measureUnclaimedRam(self) -> ByteCount:
        active = self._active
        return ByteCount(0) if active is None or active.scheduler is None else active.scheduler.measureUnclaimedRam()

    def _checkIdle(self) -> None:
        if self._active is not None:
            raise SearchFolderError('another search runs. Stop that search first')

    def _findRun(self, run_id: str) -> Run:
        if run_id not in self._runs:
            raise SearchFolderError(f'no run {run_id!r}')
        return self._runs[run_id]

    def _explainBlock(self, run: Run) -> str | None:
        """Return the reason why the run can't continue, or null."""
        if run.state['status'] == 'running':
            return None
        try:
            instance = determinism.findInstance(run.settings.instance_name, self._prism_dir)
        except ServerSetupError:
            return f'{run.settings.instance_name} is not in Prism'
        if server_files.computeFingerprint(instance, self._jars) != run.settings.server_fingerprint:
            return 'The mods or this app changed'
        return None

    def _findReleaseInstance(self, instance_name: str) -> PrismInstance:
        """
        Raises:
            ServerSetupError: Prism doesn't have the instance, or the instance isn't a release of the pack.
        """
        instance = determinism.findInstance(instance_name, self._prism_dir)
        if instance.pack_version is None:
            raise ServerSetupError(f'the name of {instance.name} does not have a pack version such as 2.9.2')
        return instance

    def _findUsedFixJar(self, instance: PrismInstance) -> Path | None:
        return server_files.findFixJar(instance) or self._jars.fix

    def _describeInstance(self, instance: PrismInstance) -> dict[str, Any]:
        fix_jar = server_files.findFixJar(instance)
        used_jar = self._findUsedFixJar(instance)
        return {
            'name': instance.name,
            'packVersion': instance.pack_version,
            'worldTypes': [
                instance.default_world_type,
                *(w for w in instance.world_types if w != instance.default_world_type),
            ],
            'fixMod': None if fix_jar is None else fix_jar.name,
            'modsFolder': str(instance.minecraft_dir / 'mods'),
            'supportsCoven': used_jar is not None and server_files.supportsCovenScan(used_jar),
            'corpora': [
                world_type
                for world_type in instance.world_types
                if corpus.listCorpusPaths(instance.pack_version, world_type)
            ],
        }


def _buildInstanceKey(entry: Mapping[str, Any]) -> tuple[object, ...]:
    """The highest key has the newest pack version, and then a fix mod with support for each filter.

    An instance without a pack version, such as a daily build, has a low key. The date in the name sorts daily builds.
    """
    release, _, test_build = (entry['packVersion'] or '').partition('-')
    kind, _, number = test_build.partition('-')
    build_date = re.search(r'\d{4}-\d{2}-\d{2}', entry['name'])
    return (
        [int(part) for part in re.findall(r'\d+', release)],
        not test_build,
        (kind, int(number or 0)),
        '' if build_date is None else build_date[0],
        entry['fixMod'] is not None and entry['supportsCoven'],
    )


def _readRun(path: Path) -> Run | None:
    try:
        condition = conditions.parseCondition((path / 'condition.json').read_text(encoding='utf-8'))
        settings = search_folder.readSettings(path)
        seeds_path = path / 'seeds.txt'
        # `nhseed search` doesn't write run.json and state.json
        record = _readJson(path / 'run.json') or {
            'title': '',
            'startedAt': seeds_path.stat().st_mtime,
            'packVersion': None,
        }
        seed_count = len(seeds_path.read_text(encoding='utf-8').split())
        state = {**_createState(seed_count), **(_readJson(path / 'state.json') or {})}
    except (OSError, ValueError, KeyError, ConditionError) as exc:
        LOG.warning('run.skipped', extra={'path': str(path), 'error': repr(exc)})
        return None
    return Run(path, condition, settings, record, state)


def _readJson(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    record: dict[str, Any] = json.loads(path.read_text(encoding='utf-8'))
    return record


def _createState(seed_count: int) -> dict[str, Any]:
    return {
        'status': 'stopped',
        'message': '',
        'phase': '',
        'seeds': seed_count,
        'checked': 0,
        'passed': 0,
        'waiting': 0,
        'generated': 0,
        'matchCount': 0,
        'nearMissCount': 0,
        'matches': [],
        'closest': [],
        'rejections': [],
        'elapsedSeconds': 0,
        'secondsLeft': None,
        'copiedShare': 0,
        'servers': [],
        'crashLog': None,
        'excludedMods': [],
        'failures': [],
        'starred': [],
    }


@lru_cache(maxsize=4)
def _readOddsData(pack_version: str | None, world_type: str) -> OddsData | None:
    try:
        return odds.readOddsData(pack_version, world_type)
    except CorpusError:
        return None


def _parseCondition(raw_condition: Mapping[str, Any]) -> Condition:
    """
    Raises:
        ConditionError: the condition isn't valid.
    """
    title = str(raw_condition.get('title', ''))
    name = re.sub(r'\W+', '-', title.lower(), flags=re.ASCII).strip('-')[:40] or 'search'
    filters = raw_condition.get('filters')
    if not isinstance(filters, list):
        raise ConditionError('the condition does not have a list of filters')
    file_condition: dict[str, object] = {'name': name, 'filters': filters}
    if raw_condition.get('rankByLoot'):
        file_condition['rank_by_loot'] = {'item_values': 'meowgate', 'radius_chunks': 60}
    return conditions.parseCondition(json.dumps(file_condition))


def _describeCondition(condition: Condition, title: str) -> dict[str, object]:
    raw_condition = json.loads(conditions.formatCondition(condition))
    return {
        'title': title,
        'filters': raw_condition['filters'],
        'rankByLoot': condition.loot_ranking is not None,
        'allowedMisses': condition.allowed_misses,
    }


def _estimateCondition(condition: Condition, data: OddsData | None) -> dict[str, object]:
    if data is None:
        return {'kind': 'no_corpus', 'shares': [None] * len(conditions.listFilters(condition))}
    estimated = odds.estimateOdds(data, condition)
    filter_count = len(conditions.listFilters(condition))
    unknown_count = len(estimated.labels_without_data)
    return {
        'kind': 'full' if unknown_count == 0 else 'none' if unknown_count == filter_count else 'partial',
        'rate': {'share': estimated.match.share, 'low': estimated.match.low, 'high': estimated.match.high},
        'generatedShare': estimated.generated.share if unknown_count < filter_count else 0,
    }


def _describeMatch(match: SeedMatch) -> dict[str, object]:
    return {
        # a number in JavaScript has 53 bits
        'seed': str(match.seed),
        'spawn': _describePosition(match.spawn),
        'findings': [_describeFinding(finding) for finding in match.findings],
        'loot': round(match.loot_value),
    }


def _describeCheckedSeed(checked: CheckedSeed) -> dict[str, object]:
    return {
        'seed': str(checked.seed),
        'spawn': _describePosition(checked.spawn),
        'findings': [{**_describeFinding(check.finding), 'outcome': check.outcome.value} for check in checked.checks],
    }


def _describeFinding(finding: Finding | None) -> dict[str, object]:
    MAX_PLACES = 10
    if finding is None:
        return {
            'outcome': CheckOutcome.NOT_FOUND.value,
            'value': None,
            'position': None,
            'places': [],
            'morePlaces': 0,
            'missingItems': [],
        }
    # a player needs each chest of an item list
    has_contents = any(place.contents for place in finding.places)
    places = finding.places if has_contents else finding.places[:MAX_PLACES]
    return {
        'value': round(finding.value),
        'position': _describePosition(finding.position),
        'places': [
            {
                'value': round(place.value),
                'position': _describePosition(place.position),
                'contents': [{'name': item.name, 'count': item.count} for item in place.contents],
            }
            for place in places
        ],
        'morePlaces': len(finding.places) - len(places),
        'missingItems': finding.missing_items,
    }


def _describePosition(position: Position | None) -> dict[str, int | None] | None:
    return None if position is None else {'x': position.x, 'y': position.y, 'z': position.z}


def _describeSpeed(speed: SearchSpeed) -> dict[str, float | None]:
    return {
        'prefilter': speed.prefilter_seconds_per_seed,
        'warm': speed.warm_seconds_per_seed,
        'boot': speed.boot_seconds,
    }


def _describeServer(status: ServerStatus) -> dict[str, object]:
    return {
        'number': status.number + 1,
        'activity': status.activity.value,
        'done': status.done,
        'total': status.total,
        'seed': None if status.seed is None else str(status.seed),
        'ramGb': status.ram / _GIB,
    }


def _toBytes(gib: float) -> ByteCount:
    return ByteCount(int(gib * _GIB))


### vocabulary #########################################################################################################


class Run:
    def __init__(
        self,
        path: Path,
        condition: Condition,
        settings: SearchSettings,
        record: Mapping[str, Any],
        state: dict[str, Any],
    ) -> None:
        self.path = path
        self.condition = condition
        self.settings = settings
        self.state = state
        self.record = record

    def canAllowMiss(self) -> bool:
        has_other_filters = len(conditions.listFilters(self.condition)) > 1 and bool(self.condition.prefilter_filters)
        return (
            has_other_filters
            and self.condition.allowed_misses == 0
            and self.state['status'] in {'finished', 'stopped'}
            and self.state['checked'] > 0
            and self.state['matchCount'] == 0
        )

    def update(self, progress: SearchProgress) -> None:
        MAX_LISTED_MATCHES = 500
        matches = [_describeMatch(match) for match in progress.matches[:MAX_LISTED_MATCHES]]
        match_count = sum(not ranking.isNearMiss(self.condition, match) for match in progress.matches)
        self.state.update(
            checked=progress.checked_seeds,
            passed=progress.candidates,
            waiting=progress.waiting_seeds,
            generated=progress.generated_seeds,
            matchCount=match_count,
            nearMissCount=len(progress.matches) - match_count,
            matches=matches,
            closest=[_describeCheckedSeed(checked) for checked in progress.closest],
            rejections=list(progress.rejections),
            servers=[_describeServer(status) for status in progress.servers],
            secondsLeft=progress.seconds_left,
            crashLog=None if progress.crash_log is None else str(progress.crash_log),
            excludedMods=list(progress.excluded_mods),
            failures=search_folder.readFailures(self.path),
        )

    def store(self) -> None:
        # a closed app doesn't have a running search
        status = 'stopped' if self.state['status'] == 'running' else self.state['status']
        part_path = self.path / 'state.json.part'
        part_path.write_text(json.dumps({**self.state, 'status': status, 'servers': [], 'phase': ''}), encoding='utf-8')
        part_path.replace(self.path / 'state.json')

    def describeCard(self) -> dict[str, object]:
        return {
            'id': self.path.name,
            'condition': _describeCondition(self.condition, self.record['title']),
            'startedAt': self.record['startedAt'],
            **{key: self.state[key] for key in _CARD_KEYS},
        }

    def describe(self) -> dict[str, object]:
        return {
            **self.state,
            **self.describeCard(),
            'instanceName': self.settings.instance_name,
            'worldType': self.settings.world_type,
            'packVersion': self.record['packVersion'],
            # a run of an earlier version of the app doesn't have the version of the fix mod
            'fixModVersion': self.record.get('fixModVersion'),
        }


class RunningSearch:
    def __init__(self, run: Run, limits: ResourceLimits, *, keep_awake: bool) -> None:
        self.run = run
        self.limits = limits
        self.keep_awake = keep_awake
        self.stop_requested = threading.Event()
        # null until the servers are ready
        self.scheduler: Scheduler | None = None
        self.thread = threading.Thread()
        self.started = time.monotonic()
        self.last_store = self.started
        self.earlier_seconds: float = run.state['elapsedSeconds']
