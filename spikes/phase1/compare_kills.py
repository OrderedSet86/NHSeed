"""Compare the kill decisions of two prefilter runs on the same seeds.

Usage:
    $ python3 compare_kills.py rows baseline.jsonl new.jsonl
    $ python3 compare_kills.py gates sweep.jsonl new.jsonl
    $ python3 compare_kills.py measure new.jsonl measure.jsonl --limit village=20 --limit tower=900

Modes:
    rows     each row of the second run is the same as in the first run, apart from the `value` field of a kill row
    gates    each seed has the same kill gate, or survives in both runs
    measure  the limits and the measured values of the second run give the kill decisions of the first run

The comparison stops at the end of the shorter run. compare_kills.py prints the first 10 differences and a summary:

    seed 5: kill village, expected None
    80 seeds, 1 different, kills: tower 40, village 12

Exit codes:
    0  no difference
    1  a difference, or a kill row without a value
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from collections.abc import Iterator, Mapping
from pathlib import Path


EXIT_SUCCESS = 0
EXIT_FAILURE = 1
DISTANCE_GATES = frozenset(
    {'mineshafttrig', 'roguetrig', 'village', 'villagepiece', 'witcherycircle', 'enchant', 'tower'},
)

Row = Mapping[str, object]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mode', choices=['rows', 'gates', 'measure'])
    parser.add_argument('first_jsonl_path', type=Path)
    parser.add_argument('second_jsonl_path', type=Path)
    parser.add_argument('--limit', action='append', default=[], help='GATE=LIMIT, or GATE=SIDE,GAP for biomeregion')
    args = parser.parse_args()
    limits = dict(raw_limit.split('=', 1) for raw_limit in args.limit)

    kills: Counter[str] = Counter()
    differences: list[str] = []
    seed_count = 0
    for first, second in zip(readRows(args.first_jsonl_path), readRows(args.second_jsonl_path), strict=False):
        seed_count += 1
        kills[str(first.get('kill', 'survived'))] += 1
        match args.mode:
            case 'rows':
                difference = compareRows(first, second)
            case 'gates':
                difference = compareGates(first, second)
            case _:
                difference = compareMeasured(first, second, limits)
        if difference:
            differences.append(f'seed {first["seed"]}: {difference}')

    print('\n'.join(differences[:10]))
    print(f'{seed_count} seeds, {len(differences)} different, kills:', ', '.join(f'{k} {n}' for k, n in kills.items()))
    return EXIT_FAILURE if differences or seed_count == 0 else EXIT_SUCCESS


def readRows(jsonl_path: Path) -> Iterator[Row]:
    with jsonl_path.open() as lines:
        for line in lines:
            yield json.loads(line)


def compareRows(first: Row, second: Row) -> str:
    if 'kill' in second and 'value' not in second:
        return 'kill row without a value'
    unvalued = {key: value for key, value in second.items() if key != 'value'}
    if first == unvalued:
        return ''
    changed = sorted(key for key in first.keys() | unvalued.keys() if first.get(key) != unvalued.get(key))
    return f'different fields {changed}, kill {first.get("kill")} and {second.get("kill")}'


def compareGates(first: Row, second: Row) -> str:
    if first['seed'] != second['seed']:
        return f'second run has seed {second["seed"]}'
    if first.get('kill') == second.get('kill'):
        return ''
    return f'kill {second.get("kill")}, expected {first.get("kill")}'


def compareMeasured(killed: Row, measured: Row, limits: Mapping[str, str]) -> str:
    gates = measured['gates']
    assert isinstance(gates, dict)
    first_failed = next((gate for gate, value in gates.items() if not passesGate(gate, value, limits[gate])), None)
    if killed.get('kill') != first_failed:
        return f'measured values kill at {first_failed}, expected {killed.get("kill")}'
    if first_failed is None:
        return ''

    # a kill row of these gates has the nearest of the dungeons that the gate checked
    value, bound = gates[first_failed], killed['value']
    if first_failed in {'enchant', 'tower', 'roguetrig'}:
        is_consistent = bound is None or (value is not None and value <= bound)
    else:
        is_consistent = value == bound
    return '' if is_consistent else f'measured {first_failed} {value}, kill row {bound}'


def passesGate(gate: str, value: object, raw_limit: str) -> bool:
    match value:
        case None:
            return False
        case {'side': int(side), 'gap': gap}:
            min_side, max_gap = map(int, raw_limit.split(','))
            return side >= min_side and isinstance(gap, int) and gap <= max_gap
        case {'plate': int(count)} | {'drop': int(count)}:
            return count >= int(raw_limit)
        case int() | float() if gate in DISTANCE_GATES:
            return value <= int(raw_limit)
        case int():
            return value >= int(raw_limit)
        case _:
            raise UnknownGateError(f'gate {gate} has the value {value!r} (expected a number, null, or an object)')


### vocabulary #########################################################################


class UnknownGateError(RuntimeError):
    pass


if __name__ == '__main__':
    sys.exit(main())
