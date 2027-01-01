"""Test the choice of the seeds that fail one filter, and a search with these seeds."""

from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pytest
from generated_searches import DRY_BIOMES, conditions_with_prefilter, prefilterRows
from hypothesis import given
from hypothesis import strategies as st
from test_scheduler import PLATES, buildScheduler, createFolder

from nhseed import conditions, measures, one_miss, ranking, search_folder
from nhseed.search_folder import SearchFolder
from nhseed.vocabulary import Condition, PrefilterStage, SearchFolderError, SearchSettings, Seed


SETTINGS = SearchSettings('instance', 'RWG', 8, Path('probe.jar'), None, 'fingerprint')


@given(
    conditions_with_prefilter.filter(lambda condition: len(conditions.listFilters(condition)) > 1),
    st.lists(prefilterRows(), max_size=12, unique_by=lambda row: row['seed']),
)
def testChosenSeedsMissOneSite(condition: Condition, rows: list[dict[str, Any]]) -> None:
    expected_seeds = {row['seed'] for row in rows if countSiteMisses(condition, row) == 1}
    with TemporaryDirectory() as directory:
        finished = createFinishedFolder(Path(directory), condition, rows)
        folder = createLooseFolder(Path(directory), finished)
        if not expected_seeds:
            with pytest.raises(SearchFolderError, match='two or more filters'):
                one_miss.storeSeeds(finished, folder)
            return
        one_miss.storeSeeds(finished, folder)
        folder = SearchFolder(folder.path)
        stored_rows = list(folder.readEarlierRows(PrefilterStage.SITES))
    assert set(folder.seeds) == {row['seed'] for row in stored_rows} == expected_seeds
    assert all(measures.matchRow(folder.condition, row, DRY_BIOMES) is not None for row in stored_rows)


def testSeedsOfAGateAreCheckedAgain(tmp_path: Path) -> None:
    # the prefilter drops the odd seeds at the village gate
    finished = createFolder(tmp_path, [1, 3, 5, 6000], (), (PLATES,))
    assert not buildScheduler(tmp_path, finished, max_servers=1).run().matches

    folder = createLooseFolder(tmp_path, finished)
    one_miss.storeSeeds(finished, folder)
    folder = SearchFolder(folder.path)
    assert set(folder.seeds) == {1, 3, 5}
    summary = buildScheduler(tmp_path, folder, max_servers=1).run()
    assert {match.seed for match in summary.matches} == {1, 3, 5}
    assert not any(ranking.isNearMiss(folder.condition, match) for match in summary.matches)
    assert all(ranking.buildRankKey(folder.condition, match).missed_limits == 1 for match in summary.matches)


def countSiteMisses(condition: Condition, row: dict[str, Any]) -> int:
    findings = [(entry.limit, measures.measureRow(entry, row, DRY_BIOMES)) for entry in condition.prefilter_filters]
    return sum(finding is None or not ranking.insideNearMissBand(limit, finding.value) for limit, finding in findings)


def createFinishedFolder(directory: Path, condition: Condition, rows: Iterable[dict[str, Any]]) -> SearchFolder:
    search_folder.createSearchFolder(directory / 'finished', condition, SETTINGS, [Seed(row['seed']) for row in rows])
    folder = SearchFolder(directory / 'finished')
    sites_dir = folder.path / PrefilterStage.SITES.value
    biomes = [{'id': biome, 'rainEnabled': biome not in DRY_BIOMES} for biome in range(5)]
    (sites_dir / 'biomes.json').write_text(json.dumps({'biomes': biomes}))
    (sites_dir / 'batch-0001.jsonl').write_text(''.join(json.dumps(row) + '\n' for row in rows))
    return folder


def createLooseFolder(directory: Path, finished: SearchFolder) -> SearchFolder:
    condition = one_miss.allowOneMiss(finished.condition)
    search_folder.createSearchFolder(directory / 'loose', condition, finished.settings, [])
    return SearchFolder(directory / 'loose')
