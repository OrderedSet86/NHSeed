"""Check the odds against searches that the estimate didn't use.

Modes:
    half    estimate from one half of the gated search, and count the matches in the other half
    other   estimate from the corpora of the app, and count the matches in another gated search

The error is for the conditions with 8 or more matches in the unused search. The typical error is the root mean square
of the log ratio of the estimate and the counted share.

Usage:
    $ uv run python spikes/phase3/check_odds.py half
    $ uv run python spikes/phase3/check_odds.py other --search search-2.9.2.npz
"""

from __future__ import annotations

import argparse
import math
from dataclasses import replace
from itertools import product
from pathlib import Path

import numpy as np

from nhseed import corpus, estimates, odds
from nhseed.corpus import Corpus
from nhseed.odds import OddsData
from nhseed.vocabulary import Condition, PrefilterFilter


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mode', choices=['half', 'other'])
    parser.add_argument('--search', type=Path, help='corpus file of the unused search')
    args = parser.parse_args()
    data = odds.readOddsData('2.9.3', 'RWG2_CONTINENTS')
    assert data is not None
    random_corpora = tuple(sample for sample in data.corpora if not sample.gates)
    gated = next(sample for sample in data.corpora if sample.gates)
    if args.mode == 'half':
        used, held_out = splitSearch(gated)
        reportErrors('calibration sweeps', replace(data, corpora=random_corpora), held_out)
        reportErrors(
            'calibration sweeps and half of the search',
            replace(data, corpora=(*random_corpora, used)),
            held_out,
        )
    else:
        reportErrors('corpora of the app', data, corpus.readCorpus(args.search))


def splitSearch(gated: Corpus) -> tuple[Corpus, Corpus]:
    in_first = np.random.default_rng(0).random(len(gated.seeds)) < 0.5
    halves = []
    for inside in (in_first, ~in_first):
        columns = {name: getattr(gated, name)[inside] for name in corpus.SEED_COLUMNS}
        halves.append(replace(gated, **columns, checked_seeds=gated.checked_seeds // 2))
    return halves[0], halves[1]


def reportErrors(title: str, data: OddsData, held_out: Corpus) -> None:
    LEAST_MATCHES = 8
    SHARES_OF_GATE = (0.4, 0.6, 0.8, 1.0)
    log_ratios = []
    overlaps = []
    for shares in product(SHARES_OF_GATE, repeat=len(held_out.gates)):
        filters = tuple(limitTo(gate, share) for gate, share in zip(held_out.gates, shares, strict=True))
        matches = int(corpus.checkFilters(held_out, filters).sum())
        estimated = odds.estimateOdds(data, Condition('check', filters, ())).match
        counted = estimates.estimatePassRate(matches, held_out.checked_seeds)
        overlaps.append(estimated.low <= counted.high and counted.low <= estimated.high)
        if matches >= LEAST_MATCHES:
            log_ratios.append(math.log(estimated.share / counted.share))
    typical_error = math.exp(math.sqrt(np.mean(np.square(log_ratios))))
    print(
        f'{title}: typical error x{typical_error:.2f}, median ratio {math.exp(np.median(log_ratios)):.2f}, '
        f'{len(log_ratios)} conditions. Intervals overlap for {sum(overlaps)} of {len(overlaps)} conditions',
    )


def limitTo(gate: PrefilterFilter, share: float) -> PrefilterFilter:
    blocks = round(gate.limit.value * share)
    return replace(gate, limit=replace(gate.limit, value=blocks, near_miss_value=blocks))


if __name__ == '__main__':
    main()
