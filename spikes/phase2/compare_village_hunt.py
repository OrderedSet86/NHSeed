"""Compare the matches of a search with the output of village-hunt.py on the full generation reports of the search.

A match of the helper is at most the limit from the spawn point to the centre of the piece. village-hunt.py measures to
the nearest block of the piece, and counts a piece that RWG2 doesn't build. For each seed that only one of the two has,
`main()` prints the two distances. Pass a search whose condition has one filter.

Usage:
    $ uv run python spikes/phase2/compare_village_hunt.py ~/.cache/nhseed/searches/2026-12-30-143000-blacksmith-300
    $ uv run python spikes/phase2/compare_village_hunt.py SEARCH_FOLDER --limit 300

Exit codes:
    0  a difference in the measure explains each seed
    1  a seed without an explanation, or a search without reports
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from nhseed import measures
from nhseed.search_folder import SearchFolder
from nhseed.vocabulary import Condition, Limit, LimitKind, PrefilterStage, SeedMatch, VillagePieceFilter


VILLAGE_HUNT = Path(__file__).resolve().parents[2] / 'vendor' / 'gtnh-determinism' / 'seedsearch' / 'village-hunt.py'


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('search_folder', type=Path)
    parser.add_argument('--limit', type=int, help='limit in blocks (default: the limit of the condition)')
    args = parser.parse_args()
    folder = SearchFolder(args.search_folder.expanduser())
    entry = folder.condition.prefilter_filters[0]
    if not isinstance(entry, VillagePieceFilter):
        print('the first filter of the search is not a village piece', file=sys.stderr)
        return 1
    limit_blocks: int = args.limit or entry.limit.value
    condition = buildCondition(entry.pieces, limit_blocks)
    # the distance of a rejected seed is beyond the limit
    unlimited = buildCondition(entry.pieces, 10**6)

    rows = {
        row['seed']: row
        for row in folder.readEarlierRows(PrefilterStage.SITES)
        if folder.buildReportPath(row['seed']).exists()
    }
    if not rows:
        print(f'{folder.path} does not have a report yet', file=sys.stderr)
        return 1
    helper_seeds = {seed for seed, row in rows.items() if measures.matchRow(condition, row, folder.readDryBiomes())}
    hunt_distances = huntVillages(args.search_folder.expanduser() / 'reports', entry.pieces, limit_blocks)
    print(f'{len(rows)} reports, helper {len(helper_seeds)}, village-hunt.py {len(hunt_distances)}', end=', ')
    print(f'in both {len(helper_seeds & hunt_distances.keys())}')

    unexplained = 0
    for seed in sorted(helper_seeds ^ hunt_distances.keys()):
        match = measures.matchRow(unlimited, rows[seed], folder.readDryBiomes())
        centre_distance = match.findings[0].value if match else float('inf')
        if seed in hunt_distances:
            reason = explainMissingMatch(centre_distance, limit_blocks)
        else:
            reason = None if match is None else explainMissingVillage(match, rows[seed])
        unexplained += reason is None
        print(f'{seed:>20}  centre {centre_distance:6.1f}  hunt {hunt_distances.get(seed)}  {reason or "UNEXPLAINED"}')
    return 1 if unexplained else 0


def buildCondition(pieces: tuple[str, ...], limit_blocks: int) -> Condition:
    limit = Limit(LimitKind.AT_MOST, limit_blocks, limit_blocks)
    return Condition('village-hunt', (VillagePieceFilter('piece', limit, pieces),), ())


def huntVillages(reports_dir: Path, pieces: tuple[str, ...], limit_blocks: int) -> dict[int, int]:
    """Map each seed to the distance in blocks from the spawn point to the nearest block of a piece."""
    command = [sys.executable, str(VILLAGE_HUNT), str(reports_dir), '--min-pieces', '1']
    command += ['--max-dist', str(limit_blocks), '--pieces', ','.join(pieces)]
    output = subprocess.run(command, check=True, capture_output=True, text=True).stdout
    distances: dict[int, int] = {}
    # matches:
    # `  187     -14837583828491038     12,  -40`
    for line in re.finditer(r'^ *(\d+) +(-?\d+) ', output, re.MULTILINE):
        distance, seed = int(line[1]), int(line[2])
        distances[seed] = min(distance, distances.get(seed, distance))
    return distances


def explainMissingMatch(centre_distance: float, limit_blocks: int) -> str | None:
    # The largest weaponsmith in the prefilter rows of phase 1 covers 9 by 13 blocks. The constant is half the diagonal.
    HALF_DIAGONAL_BLOCKS = 8
    if 0 < centre_distance - limit_blocks <= HALF_DIAGONAL_BLOCKS:
        return 'the centre is beyond the limit, and the nearest block is inside'
    return None


def explainMissingVillage(match: SeedMatch, row: Mapping[str, Any]) -> str | None:
    # A report at radius 8 has chunks up to 13 chunks from the spawn chunk. For each chunk, Minecraft computes the
    # village starts up to 8 chunks away.
    REPORT_REACH_CHUNKS = 13 + 8
    position = match.findings[0].position
    assert position is not None
    # matches:
    # `PlainsWeaponsmith1@76,64,224..84,71,234`
    piece_box = re.compile(r'\w+@(-?\d+),-?\d+,(-?\d+)\.\.(-?\d+),-?\d+,(-?\d+)')
    for start in row['village_starts']:
        for box in piece_box.finditer(start['pieces']):
            min_x, min_z, max_x, max_z = map(int, box.groups())
            if ((min_x + max_x) // 2, (min_z + max_z) // 2) != (position.x, position.z):
                continue
            start_x, start_z = start['c']
            reach = max(abs(start_x - (match.spawn.x >> 4)), abs(start_z - (match.spawn.z >> 4)))
            if reach > REPORT_REACH_CHUNKS:
                return (
                    f'the village starts {reach} chunks from the spawn chunk, and the report does not have the village'
                )
    return None


if __name__ == '__main__':
    sys.exit(main())
