"""Test the files of a search."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from nhseed.search_folder import RowReader


@given(
    seeds=st.lists(st.integers(min_value=-(2**63), max_value=2**63 - 1), max_size=20),
    cuts=st.lists(st.integers(min_value=0, max_value=1000), max_size=5),
)
def testRowsArriveOnceAndInOrderForAnyFlushPoints(seeds: list[int], cuts: list[int]) -> None:
    rows_bytes = ''.join(json.dumps({'seed': seed}) + '\n' for seed in seeds).encode()
    with tempfile.TemporaryDirectory() as raw_dir:
        rows_path = Path(raw_dir) / 'rows.jsonl'
        reader = RowReader(rows_path)
        read_seeds = []
        for cut in [0, *sorted(cuts), len(rows_bytes)]:
            rows_path.write_bytes(rows_bytes[: max(cut, rows_path.stat().st_size if rows_path.exists() else 0)])
            read_seeds += [row['seed'] for row in reader.readNewRows()]
    assert read_seeds == seeds
