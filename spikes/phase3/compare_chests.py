"""Compare the chests of the chest stage of a search with the chests of the full generation reports.

    seed -7043596291511525877
        village: 14 same, 0 with other items, 0 missing, 140 outside the generated chunks
        dungeon: 82 same, 0 with other items, 0 missing, 404 outside the generated chunks

Run the search with `--radius 30` or more, because the nearest dungeon is often 15 or more chunks from the spawn chunk.

Usage:
    $ uv run python spikes/phase3/compare_chests.py ~/.cache/nhseed/searches/2026-12-30-163619-stargate

Exit codes:
    0  each chest has the items of the prediction
    1  a chest is missing or has other items
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterable, Mapping
from enum import Enum
from pathlib import Path
from typing import Any

from nhseed import measures
from nhseed.search_folder import SearchFolder
from nhseed.vocabulary import PrefilterStage, Seed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('search_folder', type=Path)
    folder = SearchFolder(parser.parse_args().search_folder.expanduser())
    exit_code = 0
    for row in folder.readEarlierRows(PrefilterStage.CHESTS):
        report_path = folder.buildReportPath(Seed(row['seed']))
        if not report_path.exists():
            continue
        chunks = json.loads(report_path.read_text(encoding='utf-8'))['search']['chunks']
        print(f'seed {row["seed"]}')
        dungeon_chests = [(chest, dungeon['trigger']) for dungeon in row['dungeons'] for chest in dungeon['chests']]
        counts_by_structure = {
            'village': Counter(compareChest(chest, (), chunks) for chest in measures.listVillageChests(row)),
            'dungeon': Counter(compareChest(chest, (trigger,), chunks) for chest, trigger in dungeon_chests),
        }
        for structure, counts in counts_by_structure.items():
            print(f'    {structure}: ' + ', '.join(f'{counts[result]} {result.value}' for result in Comparison))
            if counts[Comparison.MISSING] or counts[Comparison.OTHER_ITEMS]:
                exit_code = 1
    return exit_code


def compareChest(
    predicted: Mapping[str, Any],
    trigger_chunks: Iterable[tuple[int, int]],
    chunks: Mapping[str, Any],
) -> Comparison:
    """The population of each trigger chunk builds the structure of the chest."""
    x, _, z = predicted['pos']
    chest_chunk = findChunk(chunks, x >> 4, z >> 4)
    # the Y of a village chest is nominal, and a dungeon can have chests above each other
    column_items = [listItems(chest) for chest in chest_chunk.get('chests', []) if chest['pos'][::2] == [x, z]]
    if column_items:
        return Comparison.SAME if listItems(predicted) in column_items else Comparison.OTHER_ITEMS
    # Minecraft populates an area of 16 x 16 blocks at an offset of 8 blocks from the chunk
    needed_chunks = [chest_chunk, findChunk(chunks, (x - 8) >> 4, (z - 8) >> 4)]
    needed_chunks += [findChunk(chunks, *trigger_chunk) for trigger_chunk in trigger_chunks]
    # the probe writes `populated` for an unpopulated chunk only
    was_populated = all(chunk.get('populated', True) for chunk in needed_chunks)
    return Comparison.MISSING if was_populated else Comparison.NOT_GENERATED


def findChunk(chunks: Mapping[str, Any], chunk_x: int, chunk_z: int) -> Mapping[str, Any]:
    chunk: Mapping[str, Any] = chunks.get(f'{chunk_x},{chunk_z}', {'populated': False})
    return chunk


def listItems(chest: Mapping[str, Any]) -> list[tuple[str, int, int]]:
    return sorted((item['id'], item['d'], item['n']) for item in chest.get('items', []))


### vocabulary #########################################################################################################


class Comparison(Enum):
    SAME = 'same'
    OTHER_ITEMS = 'with other items'
    MISSING = 'missing'
    NOT_GENERATED = 'outside the generated chunks'


if __name__ == '__main__':
    sys.exit(main())
