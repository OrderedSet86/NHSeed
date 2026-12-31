"""Test the passes of a corpus against the match of each row."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from generated_searches import DRY_BIOMES, PIECES, conditions_with_prefilter, prefilterRows
from hypothesis import given
from hypothesis import strategies as st

from nhseed import corpus, measures, ranking
from nhseed.vocabulary import Condition, Limit, LimitKind, VillagePieceFilter


row_lists = st.lists(prefilterRows(), max_size=6)


@given(conditions_with_prefilter, row_lists)
def testCorpusPassesTheSeedsThatMatchTheRows(condition: Condition, rows: list[dict[str, Any]]) -> None:
    prefilter_condition = Condition('test', condition.prefilter_filters, ())
    passes = corpus.checkPrefilterFilters(buildTestCorpus(rows), prefilter_condition)
    candidates = [measures.matchRow(prefilter_condition, row, DRY_BIOMES) for row in rows]
    assert passes.inside_bands.tolist() == [candidate is not None for candidate in candidates]
    assert passes.inside_limits.tolist() == [
        candidate is not None and not ranking.buildRankKey(prefilter_condition, candidate).missed_limits
        for candidate in candidates
    ]


@given(row_lists, row_lists)
def testMergedPartsEqualOneCorpus(rows: list[dict[str, Any]], later_rows: list[dict[str, Any]]) -> None:
    parts = [buildTestCorpus(part_rows) for part_rows in (rows, later_rows)]
    assertEqual(corpus.mergeCorpora(parts), buildTestCorpus(rows + later_rows))


@pytest.mark.parametrize('has_biome_pairs', [False, True])
@pytest.mark.parametrize('gates', [(), (VillagePieceFilter('a', Limit(LimitKind.AT_MOST, 300, 300), ('House2',)),)])
def testCorpusRoundTripsThroughItsFile(
    tmp_path: Path,
    gates: tuple[VillagePieceFilter, ...],
    has_biome_pairs: bool,
) -> None:
    village = {'pieces': '1 pieces: House2@10,64,10..10,70,10', 'water_veto': []}
    row = {'seed': -(2**63), 'spawn': [0, 64, 0], 'village_starts': [village], 'terrain': [[0, 0, 256]]}
    built = corpus.buildCorpus([row], PIECES, DRY_BIOMES, has_biome_pairs=has_biome_pairs)
    stored = corpus.selectInsideGates(built, gates, checked_seeds=5)
    corpus.storeCorpus(stored, tmp_path / 'corpora' / 'pack.npz')
    assertEqual(corpus.readCorpus(tmp_path / 'corpora' / 'pack.npz'), stored)


def buildTestCorpus(rows: list[dict[str, Any]]) -> corpus.Corpus:
    return corpus.buildCorpus(rows, PIECES, DRY_BIOMES, has_biome_pairs=True)


def assertEqual(first: corpus.Corpus, second: corpus.Corpus) -> None:
    for name in ('pieces', *corpus.SEED_COLUMNS):
        column, other_column = getattr(first, name), getattr(second, name)
        np.testing.assert_array_equal(column, other_column)
        assert (column is None and other_column is None) or column.dtype == other_column.dtype
    assert (first.checked_seeds, first.gates) == (second.checked_seeds, second.gates)
