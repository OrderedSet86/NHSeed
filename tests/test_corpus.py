"""Test the counts of a corpus against the match of each row."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pytest
from generated_searches import DRY_BIOMES, PIECES, conditions_with_prefilter, prefilterRows
from hypothesis import given
from hypothesis import strategies as st

from nhseed import conditions, corpus, measures, ranking
from nhseed.vocabulary import (
    BiomePairFilter,
    Condition,
    CovenCircleFilter,
    EnchantingTableFilter,
    Limit,
    LimitKind,
    VillagePieceFilter,
    WaterFilter,
)


row_lists = st.lists(prefilterRows(), max_size=6)


@given(conditions_with_prefilter, row_lists)
def testCorpusCountsTheSeedsThatMatchTheRows(condition: Condition, rows: list[dict[str, Any]]) -> None:
    counts = corpus.countPasses(corpus.buildCorpus(rows, PIECES, DRY_BIOMES), condition)
    in_corpus = tuple(entry for entry in condition.prefilter_filters if not isinstance(entry, BiomePairFilter))
    condition_in_corpus = Condition('test', in_corpus, ())
    candidates = [measures.matchRow(condition_in_corpus, row, DRY_BIOMES) for row in rows]
    keys = [ranking.buildRankKey(condition_in_corpus, candidate) for candidate in candidates if candidate is not None]
    assert counts == corpus.PassCounts(
        seeds=len(rows),
        inside_limits=sum(not key.missed_limits for key in keys),
        inside_bands=len(keys),
        labels_without_data=tuple(
            entry.label
            for entry in conditions.listFilters(condition)
            if not isinstance(entry, VillagePieceFilter | EnchantingTableFilter | CovenCircleFilter | WaterFilter)
        ),
    )


@given(row_lists, row_lists)
def testMergedPartsEqualOneCorpus(rows: list[dict[str, Any]], later_rows: list[dict[str, Any]]) -> None:
    parts = [corpus.buildCorpus(part_rows, PIECES, DRY_BIOMES) for part_rows in (rows, later_rows)]
    assertEqual(corpus.mergeCorpora(parts), corpus.buildCorpus(rows + later_rows, PIECES, DRY_BIOMES))


def testCorpusRoundTripsThroughItsFile(tmp_path: Path) -> None:
    village = {'pieces': '1 pieces: House2@10,64,10..10,70,10', 'water_veto': []}
    row = {'seed': -(2**63), 'spawn': [0, 64, 0], 'village_starts': [village], 'terrain': [[0, 0, 256]]}
    stored = corpus.buildCorpus([row], PIECES, DRY_BIOMES)
    corpus.storeCorpus(stored, tmp_path / 'corpora' / 'pack.npz')
    assertEqual(corpus.readCorpus(tmp_path / 'corpora' / 'pack.npz'), stored)


@pytest.mark.parametrize(('piece', 'limit_blocks'), [('House2', 501), ('House3', 300)])
def testFilterWithoutDataIsNamedAndSkipped(piece: str, limit_blocks: int) -> None:
    entry = VillagePieceFilter('a', Limit(LimitKind.AT_MOST, limit_blocks, limit_blocks), (piece,))
    row = {'seed': 1, 'spawn': [0, 64, 0], 'village_starts': [], 'terrain': []}
    counts = corpus.countPasses(corpus.buildCorpus([row], PIECES, DRY_BIOMES), Condition('test', (entry,), ()))
    assert counts == corpus.PassCounts(1, 1, 1, ('a',))


def assertEqual(first: corpus.Corpus, second: corpus.Corpus) -> None:
    for name, column in vars(first).items():
        np.testing.assert_array_equal(column, getattr(second, name))
        assert column.dtype == getattr(second, name).dtype
