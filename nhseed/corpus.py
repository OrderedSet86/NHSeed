"""Store the measured values of random seeds, and count the seeds that pass a condition.

A calibration sweep is a prefilter run on random seeds without a limit. `Corpus` has the values of one sweep, and the
values come from one pack version and one world type.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from nhseed import conditions, measures
from nhseed.vocabulary import (
    BiomePairFilter,
    Condition,
    CorpusError,
    CovenCircleFilter,
    EnchantingTableFilter,
    Finding,
    Limit,
    LimitKind,
    PrefilterFilter,
    Seed,
    VillagePieceFilter,
    WaterFilter,
)


CORPORA_DIR = Path(__file__).with_name('corpora')

# longest distance from the spawn point to a site in a corpus
REACH_BLOCKS = 500
WATER_RADIUS_CHUNKS = 4

# The village pieces of pack 2.9.2 that players search for. A sweep over all 266 pieces takes about 30% more time.
CORPUS_PIECES = (
    'ComponentSmeltery',
    'ComponentToolWorkshop',
    'ComponentVillageApothecary',
    'ComponentVillageBookShop',
    'ComponentWizardTower',
    'ComponentWorkshop',
    'DesertLibrary1',
    'DesertToolSmith1',
    'DesertWeaponsmith1',
    'JungleLibrary',
    'JungleToolSmithy1',
    'JungleToolSmithy2',
    'JungleWeaponSmithy',
    'PlainsLibrary1',
    'PlainsLibrary2',
    'PlainsToolSmith1',
    'PlainsWeaponsmith1',
    'SavannaLibrary1',
    'SavannaToolSmith1',
    'SavannaWeaponsmith1',
    'SavannaWeaponsmith2',
    'SnowyLibrary1',
    'SnowyToolSmith1',
    'SnowyWeaponSmith1',
    'SwampLibrary',
    'SwampToolSmithy',
    'SwampWeaponSmithy',
    'TaigaLibrary1',
    'TaigaToolSmith1',
    'TaigaWeaponsmith1',
    'TaigaWeaponsmith2',
)

_NO_SITE = np.iinfo(np.uint16).max
_NEAREST = Limit(LimitKind.AT_MOST, REACH_BLOCKS, REACH_BLOCKS)


def buildSweepProperties(pieces: Collection[str]) -> dict[str, str]:
    return {
        'probe.prefilter.measure': 'true',
        **measures.buildVillageScanProperties(REACH_BLOCKS, pieces),
        **measures.buildDungeonScanProperties(REACH_BLOCKS),
        'probe.prefilter.gate.enchant': str(REACH_BLOCKS),
        # the gate builds the dungeons until a farther dungeon can't have a nearer enchanting table
        'probe.prefilter.dungeon.fill': 'false',
        **measures.buildCovenScanProperties(REACH_BLOCKS),
        'probe.prefilter.terrain': str(WATER_RADIUS_CHUNKS),
        'probe.prefilter.chunkcache': '4096',
    }


def buildCorpus(rows: Iterable[Mapping[str, Any]], pieces: Sequence[str], dry_biomes: Collection[int]) -> Corpus:
    seeds = []
    piece_blocks = []
    enchanting_table_blocks = []
    coven_blocks = []
    dry_coven_blocks = []
    water_columns = []
    for row in rows:
        seeds.append(Seed(row['seed']))
        piece_blocks.append(
            [
                _roundUp(measures.measureRow(VillagePieceFilter('', _NEAREST, (piece,)), row, dry_biomes))
                for piece in pieces
            ],
        )
        enchanting_table_blocks.append(
            _roundUp(measures.measureRow(EnchantingTableFilter('', _NEAREST), row, dry_biomes)),
        )
        coven_blocks.append(
            _roundUp(measures.measureRow(CovenCircleFilter('', _NEAREST, dry_biome=False), row, dry_biomes)),
        )
        dry_coven_blocks.append(
            _roundUp(measures.measureRow(CovenCircleFilter('', _NEAREST, dry_biome=True), row, dry_biomes)),
        )
        water_columns.append(
            [measures.countWaterColumns(row, radius_chunks) for radius_chunks in range(WATER_RADIUS_CHUNKS + 1)],
        )
    return Corpus(
        seeds=np.array(seeds, dtype=np.int64),
        pieces=np.array(pieces, dtype=np.str_),
        piece_blocks=np.array(piece_blocks, dtype=np.uint16).reshape(len(seeds), len(pieces)),
        enchanting_table_blocks=np.array(enchanting_table_blocks, dtype=np.uint16),
        coven_blocks=np.array(coven_blocks, dtype=np.uint16),
        dry_coven_blocks=np.array(dry_coven_blocks, dtype=np.uint16),
        water_columns=np.array(water_columns, dtype=np.uint32).reshape(len(seeds), WATER_RADIUS_CHUNKS + 1),
    )


def mergeCorpora(corpora: Sequence[Corpus]) -> Corpus:
    """
    Raises:
        CorpusError: the corpora don't have the same village pieces.
    """
    if any(corpus.pieces.tolist() != corpora[0].pieces.tolist() for corpus in corpora):
        raise CorpusError('the parts of the corpus have different village pieces. Start a new sweep')
    columns = {
        field.name: np.concatenate([getattr(corpus, field.name) for corpus in corpora])
        for field in fields(Corpus)
        if field.name != 'pieces'
    }
    return Corpus(pieces=corpora[0].pieces, **columns)


def storeCorpus(corpus: Corpus, corpus_path: Path) -> None:
    corpus_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = corpus_path.with_suffix('.part.npz')
    np.savez_compressed(part_path, **{field.name: getattr(corpus, field.name) for field in fields(Corpus)})
    part_path.replace(corpus_path)


def readCorpus(corpus_path: Path) -> Corpus:
    """
    Raises:
        CorpusError: the file doesn't exist, or isn't a corpus.
    """
    try:
        with np.load(corpus_path) as columns:
            return Corpus(**{field.name: columns[field.name] for field in fields(Corpus)})
    except (OSError, ValueError, KeyError) as exc:
        raise CorpusError(f'could not read the corpus {corpus_path}: {exc}') from exc


def buildCorpusPath(pack_version: str | None, world_type: str) -> Path:
    return CORPORA_DIR / f'{pack_version}-{world_type}.npz'


def countPasses(corpus: Corpus, condition: Condition) -> PassCounts:
    passes = checkPrefilterFilters(corpus, condition)
    return PassCounts(
        seeds=len(corpus.seeds),
        inside_limits=int(passes.inside_limits.sum()),
        inside_bands=int(passes.inside_bands.sum()),
        labels_without_data=tuple(
            entry.label
            for entry in conditions.listFilters(condition)
            if not (isinstance(entry, PrefilterFilter) and _selectValues(corpus, entry) is not None)
        ),
    )


def checkPrefilterFilters(corpus: Corpus, condition: Condition) -> SeedPasses:
    """Skip a filter when the corpus doesn't have the values of the filter."""
    inside_limits = np.ones(len(corpus.seeds), dtype=np.bool_)
    inside_bands = inside_limits.copy()
    for entry in condition.prefilter_filters:
        values = _selectValues(corpus, entry)
        if values is None:
            continue
        match entry.limit.kind:
            case LimitKind.AT_MOST:
                inside_limits &= values <= entry.limit.value
                inside_bands &= values <= entry.limit.near_miss_value
            case LimitKind.AT_LEAST:
                inside_limits &= values >= entry.limit.value
                inside_bands &= values >= entry.limit.near_miss_value
    return SeedPasses(inside_limits, inside_bands)


def _selectValues(corpus: Corpus, entry: PrefilterFilter) -> NDArray[Any] | None:
    """Return null when the corpus doesn't have the values of the filter."""
    if entry.limit.kind is LimitKind.AT_MOST and entry.limit.near_miss_value > REACH_BLOCKS:
        return None
    match entry:
        case VillagePieceFilter():
            if not set(entry.pieces) <= set(corpus.pieces.tolist()):
                return None
            nearest: NDArray[Any] = corpus.piece_blocks[:, np.isin(corpus.pieces, entry.pieces)].min(axis=1)
            return nearest
        case EnchantingTableFilter():
            return corpus.enchanting_table_blocks
        case CovenCircleFilter():
            return corpus.dry_coven_blocks if entry.dry_biome else corpus.coven_blocks
        case WaterFilter():
            return corpus.water_columns[:, entry.radius_chunks] if entry.radius_chunks <= WATER_RADIUS_CHUNKS else None
        case BiomePairFilter():
            return None


def _roundUp(finding: Finding | None) -> int:
    # limits are whole numbers, so a distance and the rounded distance pass the same limits
    return _NO_SITE if finding is None or finding.value > REACH_BLOCKS else math.ceil(finding.value)


### vocabulary #########################################################################################################


@dataclass(frozen=True)
class Corpus:
    """A distance above `REACH_BLOCKS` is the highest number of the column's type."""

    seeds: NDArray[np.int64]
    pieces: NDArray[np.str_]
    # a row for each seed, and a column for each piece
    piece_blocks: NDArray[np.uint16]
    enchanting_table_blocks: NDArray[np.uint16]
    coven_blocks: NDArray[np.uint16]
    dry_coven_blocks: NDArray[np.uint16]
    # a row for each seed, and a column for each radius in chunks from 0 on
    water_columns: NDArray[np.uint32]


@dataclass(frozen=True)
class SeedPasses:
    """Both arrays have an element for each seed of the corpus."""

    inside_limits: NDArray[np.bool_]
    # includes the seeds inside the limits
    inside_bands: NDArray[np.bool_]


@dataclass(frozen=True)
class PassCounts:
    seeds: int
    inside_limits: int
    inside_bands: int
    # the counts are for the other filters
    labels_without_data: tuple[str, ...]
