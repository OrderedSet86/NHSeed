"""Read and write the files of one search.

A later run of the helper continues the search from the files:

    condition.json
    settings.json
    seeds.txt                    one seed per line
    prefilter/batch-0001.txt     seeds of the batch
    prefilter/batch-0001.jsonl   one row per checked seed, written by the prefilter server
    prefilter/biomes.json        biomes of the pack
    chests/batch-0002.jsonl      one row per seed that passed the site stage, with the chests of the structures
    reports/seed-42.json         full generation report of a seed that passed the prefilter
    failures.jsonl               seeds whose full generation failed
    speed.json                   seconds per seed of the last run
    generating/                  unfinished reports of the running servers
    logs/
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

from nhseed import conditions
from nhseed.vocabulary import (
    Condition,
    ConditionError,
    PrefilterBatch,
    PrefilterStage,
    SearchFolderError,
    SearchSettings,
    SearchSpeed,
    Seed,
)


_SPEED_NAME = 'speed.json'


class SearchFolder:
    def __init__(self, path: Path) -> None:
        """
        Raises:
            SearchFolderError: `path` isn't a search folder, or a file of the folder is damaged.
            ConditionError: condition.json is damaged.
        """
        self.path = path
        try:
            self.condition = conditions.parseCondition((path / 'condition.json').read_text(encoding='utf-8'))
            self.settings = readSettings(path)
            self.seeds = tuple(Seed(int(line)) for line in (path / 'seeds.txt').read_text(encoding='utf-8').split())
        except (OSError, ValueError, KeyError, TypeError) as exc:
            raise SearchFolderError(f'{path} is not a search folder: {exc!r}') from exc
        self.logs_dir = path / 'logs'
        self._reports_dir = path / 'reports'
        self._dry_biomes: frozenset[int] | None = None
        for directory in (self.logs_dir, self._reports_dir, *(path / stage.value for stage in PrefilterStage)):
            directory.mkdir(exist_ok=True)

    def createBatch(self, stage: PrefilterStage, seeds: Iterable[Seed]) -> PrefilterBatch:
        # logs/ has the logs of both stages, so a batch number is unique in the search
        numbers = [int(path.stem.removeprefix('batch-')) for path in self.path.glob('*/batch-*.txt')]
        seeds_path = self.path / stage.value / f'batch-{max(numbers, default=0) + 1:04d}.txt'
        batch = PrefilterBatch(stage, seeds_path, seeds_path.with_suffix('.jsonl'), tuple(seeds))
        batch.seeds_path.write_text('\n'.join(str(seed) for seed in batch.seeds) + '\n', encoding='utf-8')
        return batch

    def readEarlierRows(self, stage: PrefilterStage) -> Iterator[Mapping[str, Any]]:
        for rows_path in sorted((self.path / stage.value).glob('batch-*.jsonl')):
            yield from RowReader(rows_path).readNewRows()

    def readDryBiomes(self) -> frozenset[int]:
        """Return the ids of the biomes without rain. A prefilter server writes biomes.json before the first row.

        Raises:
            SearchFolderError: a prefilter server hasn't written biomes.json.
        """
        if self._dry_biomes is None:
            self._dry_biomes = parseDryBiomes(self.path / PrefilterStage.SITES.value / 'biomes.json')
        return self._dry_biomes

    def deleteUnfinishedReports(self) -> None:
        shutil.rmtree(self.path / 'generating', ignore_errors=True)

    def createGeneratingDir(self, worker_number: int) -> Path:
        generating_dir = self.path / 'generating' / f'worker-{worker_number}'
        shutil.rmtree(generating_dir, ignore_errors=True)
        generating_dir.mkdir(parents=True)
        return generating_dir

    def storeReport(self, seed: Seed, generating_dir: Path) -> None:
        """Move the report of the seed from `generating_dir` into reports/."""
        report_name = self.buildReportPath(seed).name
        for path in sorted(generating_dir.iterdir(), reverse=True):
            # the probe writes a file such as seed-42.json.veincache.json beside the report
            if path.name.startswith(report_name):
                path.replace(self._reports_dir / path.name)
            elif not path.name.startswith('seed-') and not (self._reports_dir / path.name).exists():
                # the probe writes biomes.json, gtdims.json, and gtmats.json once per process
                shutil.copy2(path, self._reports_dir / path.name)

    def storeFailure(self, seed: Seed, reason: str) -> None:
        with (self.path / 'failures.jsonl').open('a', encoding='utf-8') as failures_file:
            failures_file.write(json.dumps({'seed': seed, 'reason': reason}) + '\n')

    def storeSpeed(self, speed: SearchSpeed) -> None:
        (self.path / _SPEED_NAME).write_text(json.dumps(asdict(speed)) + '\n', encoding='utf-8')

    def buildReportPath(self, seed: Seed) -> Path:
        return self._reports_dir / f'seed-{seed}.json'


def addSeeds(path: Path, seeds: Iterable[Seed]) -> None:
    with (path / 'seeds.txt').open('a', encoding='utf-8') as seeds_file:
        seeds_file.write('\n'.join(str(seed) for seed in seeds) + '\n')


def readSettings(path: Path) -> SearchSettings:
    return _parseSettings((path / 'settings.json').read_text(encoding='utf-8'))


def readFailures(path: Path) -> list[dict[str, str]]:
    failures_path = path / 'failures.jsonl'
    if not failures_path.is_file():
        return []
    records = [json.loads(line) for line in failures_path.read_text(encoding='utf-8').splitlines()]
    return [{'seed': str(record['seed']), 'reason': record['reason']} for record in records]


def createSearchFolder(
    path: Path,
    condition: Condition,
    settings: SearchSettings,
    seeds: Iterable[Seed],
) -> None:
    """
    Raises:
        SearchFolderError: `path` exists.
    """
    try:
        path.mkdir(parents=True)
    except FileExistsError as exc:
        raise SearchFolderError(f'{path} exists already') from exc
    (path / 'condition.json').write_text(conditions.formatCondition(condition), encoding='utf-8')
    (path / 'settings.json').write_text(_formatSettings(settings), encoding='utf-8')
    (path / 'seeds.txt').write_text('\n'.join(str(seed) for seed in seeds) + '\n', encoding='utf-8')


def parseDryBiomes(biomes_json_path: Path) -> frozenset[int]:
    """
    Raises:
        SearchFolderError: the file isn't readable.
    """
    try:
        table = json.loads(biomes_json_path.read_text(encoding='utf-8'))
    except OSError as exc:
        raise SearchFolderError(f'could not read the biomes of the pack: {exc}') from exc
    return frozenset(biome['id'] for biome in table['biomes'] if not biome['rainEnabled'])


def predictSpeed(searches_dir: Path, condition: Condition) -> SearchSpeed:
    """Take the speed from the latest searches.

    The time per seed of the prefilter depends on the filters, so that time comes from a search with the same kinds of
    prefilter filters. A field is null when an earlier search doesn't have the value.
    """
    site_measures = conditions.listSiteMeasures(condition)
    speed_paths = sorted(searches_dir.glob(f'*/{_SPEED_NAME}'), key=lambda path: path.stat().st_mtime)
    predicted = SearchSpeed(None, None, None)
    for speed_path in speed_paths:
        speed = SearchSpeed(**json.loads(speed_path.read_text(encoding='utf-8')))
        try:
            earlier_condition = conditions.readCondition(str(speed_path.with_name('condition.json')))
        except ConditionError:
            continue
        same_filters = (
            conditions.listSiteMeasures(earlier_condition) == site_measures
            # a search with allowed misses doesn't have gates
            and earlier_condition.allowed_misses == condition.allowed_misses
        )
        predicted = SearchSpeed(
            (speed.prefilter_seconds_per_seed if same_filters else None) or predicted.prefilter_seconds_per_seed,
            speed.warm_seconds_per_seed or predicted.warm_seconds_per_seed,
            speed.boot_seconds or predicted.boot_seconds,
        )
    return predicted


class RowReader:
    """Reads the rows that a prefilter server has written since the last read."""

    def __init__(self, rows_path: Path) -> None:
        self._rows_path = rows_path
        self._offset = 0

    def readNewRows(self) -> list[Mapping[str, Any]]:
        if not self._rows_path.is_file():
            return []
        with self._rows_path.open('rb') as rows_file:
            rows_file.seek(self._offset)
            new_bytes = rows_file.read()
        # the server flushes in blocks, so the last line can be incomplete
        complete_bytes = new_bytes[: new_bytes.rfind(b'\n') + 1]
        self._offset += len(complete_bytes)
        return [json.loads(line) for line in complete_bytes.splitlines()]


def _parseSettings(settings_text: str) -> SearchSettings:
    raw_settings = json.loads(settings_text)
    raw_fix_jar = raw_settings['fix_jar']
    return SearchSettings(
        instance_name=raw_settings['instance_name'],
        world_type=raw_settings['world_type'],
        radius_chunks=int(raw_settings['radius_chunks']),
        probe_jar=Path(raw_settings['probe_jar']),
        fix_jar=None if raw_fix_jar is None else Path(raw_fix_jar),
        server_fingerprint=raw_settings['server_fingerprint'],
    )


def _formatSettings(settings: SearchSettings) -> str:
    raw_settings = {
        'instance_name': settings.instance_name,
        'world_type': settings.world_type,
        'radius_chunks': settings.radius_chunks,
        'probe_jar': str(settings.probe_jar),
        'fix_jar': None if settings.fix_jar is None else str(settings.fix_jar),
        'server_fingerprint': settings.server_fingerprint,
    }
    return json.dumps(raw_settings, indent=2) + '\n'
