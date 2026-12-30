"""Compare the warm reports of two runs seed by seed, such as a Linux run and a Windows run.

Usage:
    $ python3 compare.py results/warm/linux results/warm/windows

For each seed, compare.py compares the block hash, tile entity hash, and section hashes of each chunk, and the search
data of each chunk, such as ores and chests:

    seed 42: 289 chunks, 289 same blocks, 289 same tile entities, 289 same search data

Exit codes:
    0  each seed of the first folder has a report in the second folder, with the same data in each chunk
    1  a report is missing, or a chunk differs
"""

import json
import sys
from pathlib import Path


EXIT_SUCCESS = 0
EXIT_FAILURE = 1


def main() -> int:
    first_dir, second_dir = Path(sys.argv[1]), Path(sys.argv[2])
    all_same = True
    for first_report_path in sorted(first_dir.glob('seed-*.json')):
        if first_report_path.name.endswith('.veincache.json'):
            continue
        second_report_path = second_dir / first_report_path.name
        if not second_report_path.is_file():
            print(f'{first_report_path.name}: missing in {second_dir}')
            all_same = False
            continue
        all_same = compareReports(first_report_path, second_report_path) and all_same
    return EXIT_SUCCESS if all_same else EXIT_FAILURE


def compareReports(first_report_path: Path, second_report_path: Path) -> bool:
    first = json.loads(first_report_path.read_text())
    second = json.loads(second_report_path.read_text())
    chunk_keys = first['chunks'].keys() | second['chunks'].keys()
    same_blocks: int = sum(
        first['chunks'].get(k, {}).get('b') == second['chunks'].get(k, {}).get('b')
        and first['chunks'].get(k, {}).get('s') == second['chunks'].get(k, {}).get('s')
        for k in chunk_keys
    )
    same_tiles: int = sum(
        first['chunks'].get(k, {}).get('t') == second['chunks'].get(k, {}).get('t') for k in chunk_keys
    )
    search_keys = first['search']['chunks'].keys() | second['search']['chunks'].keys()
    same_search: int = sum(first['search']['chunks'].get(k) == second['search']['chunks'].get(k) for k in search_keys)
    print(
        f'seed {first["seed"]}: {len(chunk_keys)} chunks, {same_blocks} same blocks, {same_tiles} same tile entities,'
        f' {same_search} same search data',
    )
    return same_blocks == same_tiles == len(chunk_keys) and same_search == len(search_keys)


if __name__ == '__main__':
    sys.exit(main())
