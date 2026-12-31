"""Create a search of seeds that an earlier search rejected, to check the rejections with full generation reports.

The condition of the new search has a wide limit, so a warm server generates the seeds. The seeds are the rejected seeds
with the nearest village pieces. After the search, compare the reports at the limit of the earlier search:

Usage:
    $ uv run python spikes/phase2/create_rejected_search.py EARLIER_SEARCH NEW_SEARCH --seeds 40
    $ uv run nhseed resume NEW_SEARCH
    $ uv run python spikes/phase2/compare_village_hunt.py NEW_SEARCH --limit 300
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

from nhseed import measures, search_folder
from nhseed.search_folder import SearchFolder
from nhseed.vocabulary import Condition, Limit, LimitKind, PrefilterStage, Seed


WIDE_LIMIT_BLOCKS = 2000


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('earlier_search', type=Path)
    parser.add_argument('new_search', type=Path)
    parser.add_argument('--seeds', type=int, default=40)
    args = parser.parse_args()
    earlier = SearchFolder(args.earlier_search)
    entry = earlier.condition.prefilter_filters[0]
    wide_limit = Limit(LimitKind.AT_MOST, WIDE_LIMIT_BLOCKS, WIDE_LIMIT_BLOCKS)
    wide = Condition('rejected-seeds', (replace(entry, limit=wide_limit),), ())

    passed_gate, killed = [], []
    for row in earlier.readEarlierRows(PrefilterStage.SITES):
        if 'kill' in row:
            killed.append((measureKilledRow(row), Seed(row['seed'])))
        elif not measures.matchRow(earlier.condition, row, earlier.readDryBiomes()):
            match = measures.matchRow(wide, row, earlier.readDryBiomes())
            passed_gate.append((match.findings[0].value if match else float('inf'), Seed(row['seed'])))
    half = args.seeds // 2
    nearest = sorted(passed_gate)[:half] + sorted(killed)[: args.seeds - half]
    for distance_blocks, seed in nearest:
        print(f'{seed:>20}  {distance_blocks:7.1f}')
    search_folder.createSearchFolder(args.new_search, wide, earlier.settings, [seed for _, seed in nearest])
    return 0


def measureKilledRow(row: Mapping[str, Any]) -> float:
    return float('inf') if row['value'] is None else float(row['value'])


if __name__ == '__main__':
    sys.exit(main())
