"""Choose the seeds that fail one site filter of a finished search, for a search that allows one miss.

The finished search rejected these seeds before the chest stage and the full generation. Seeds with a smaller miss come
first. A row of the finished search with the value of each site filter goes into the new search, so the new search
doesn't check the sites of the seed again. The row of a seed that a gate dropped has the value of one filter. Such a
seed is in the new search only when the other site filters passed.
"""

from __future__ import annotations

import json
import shutil
from collections.abc import Mapping
from dataclasses import replace
from typing import Any

from nhseed import measures, search_folder
from nhseed.closest import ClosestSeeds, findLastGate
from nhseed.search_folder import SearchFolder
from nhseed.vocabulary import Condition, PrefilterStage, SearchFolderError, Seed


def allowOneMiss(condition: Condition) -> Condition:
    return replace(condition, allowed_misses=1)


def storeSeeds(finished: SearchFolder, folder: SearchFolder) -> None:
    """Write the seeds and the rows into `folder`. The condition of `folder` is from `allowOneMiss()`.

    Raises:
        SearchFolderError: each rejected seed of `finished` fails two or more site filters.
    """
    # the chest stage takes 2 s per seed, and the full generation takes 9 s
    max_seeds = 1500 if folder.condition.chest_filters else 300
    closest = ClosestSeeds(finished.condition, max_seeds)
    dry_biomes = finished.readDryBiomes()
    last_gate = findLastGate(finished.condition)
    rows: dict[Seed, Mapping[str, Any]] = {}
    for row in finished.readEarlierRows(PrefilterStage.SITES):
        if measures.matchRow(finished.condition, row, dry_biomes) is not None:
            continue
        # the other site filters of a seed from the last gate passed
        from_last_gate = row.get('kill', '') == last_gate
        has_one_miss = measures.matchRow(folder.condition, row, dry_biomes) is not None
        if from_last_gate or has_one_miss:
            closest.recordSites(row, dry_biomes)
        if has_one_miss:
            rows[Seed(row['seed'])] = _deleteDungeonChests(row)
        if len(rows) > 2 * max_seeds:
            rows = _selectRows(rows, closest)

    rows = _selectRows(rows, closest)
    seeds = [checked.seed for checked in closest.listSeeds()]
    if not seeds:
        raise SearchFolderError('each rejected seed fails two or more filters')
    if rows:
        shutil.copy2(
            finished.path / PrefilterStage.SITES.value / 'biomes.json',
            folder.path / PrefilterStage.SITES.value,
        )
        batch = folder.createBatch(PrefilterStage.SITES, rows)
        batch.rows_path.write_text(''.join(json.dumps(row) + '\n' for row in rows.values()), encoding='utf-8')
    search_folder.addSeeds(folder.path, seeds)


def _selectRows(rows: Mapping[Seed, Mapping[str, Any]], closest: ClosestSeeds) -> dict[Seed, Mapping[str, Any]]:
    return {checked.seed: rows[checked.seed] for checked in closest.listSeeds() if checked.seed in rows}


def _deleteDungeonChests(row: Mapping[str, Any]) -> Mapping[str, Any]:
    # the chests take 500 KB per seed, and the chest stage writes them again
    if 'dungeons' not in row:
        return row
    return {**row, 'dungeons': [{**dungeon, 'chests': []} for dungeon in row['dungeons']]}
