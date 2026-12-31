"""Store the rows of an earlier prefilter search as a corpus for the odds of the app.

The rows of a search with gates have the values of the seeds that passed the gates. Pass limits in `--gates` that are
strict enough for the search: a seed inside the limits must pass each gate of the search.

Usage:
    $ uv run python tools/convert_search_rows.py rows.jsonl --biomes biomes.json --gates gates.json --out gated.npz
    $ uv run python tools/convert_search_rows.py rest-0.jsonl rest-1.jsonl --biomes biomes.json --out random.npz

`gates.json` is a condition file. When `--gates` is missing, each row must have the values of the seed.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from nhseed import conditions, corpus, search_folder


# The 2.9.3 stargate search checked the water at this piece alone. The fix jar removes a piece in water, so the rows can
# have other pieces that a world does not have.
MEASURED_PIECES = ('ComponentSmeltery',)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('rows', type=Path, nargs='+', help='JSONL files of the prefilter')
    parser.add_argument('--biomes', type=Path, required=True, help='biomes.json of the search')
    parser.add_argument('--gates', type=Path, help='condition file with the gates')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()

    rows = {row['seed']: row for path in args.rows for row in map(json.loads, path.read_text('utf-8').splitlines())}
    measured_rows = [row for row in rows.values() if row.get('kill') is None]
    if args.gates is None and len(measured_rows) < len(rows):
        print('error: some seeds failed a gate. Pass the gates with --gates', file=sys.stderr)
        return 2
    has_biome_pairs = all('biomeregion' in row for row in measured_rows)
    dry_biomes = search_folder.parseDryBiomes(args.biomes)
    stored = corpus.buildCorpus(measured_rows, MEASURED_PIECES, dry_biomes, has_biome_pairs=has_biome_pairs)
    if args.gates is not None:
        gates = conditions.readCondition(str(args.gates)).prefilter_filters
        stored = corpus.selectInsideGates(stored, gates, checked_seeds=len(rows))
    corpus.storeCorpus(stored, args.out)
    print(f'{args.out}: {len(stored.seeds)} seeds with values, {stored.checked_seeds} checked')
    return 0


if __name__ == '__main__':
    sys.exit(main())
