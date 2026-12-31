"""Store the measured values of random seeds, and check the seeds against a condition.

A corpus has the values of one prefilter run, and the run has one pack version and one world type. A calibration sweep
is a run without a limit. The corpus of a search with gates has the values of the seeds inside the gates, and the count
of all checked seeds.
"""

from __future__ import annotations

import math
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray

from nhseed import conditions, measures
from nhseed.vocabulary import (
    BiomePairFilter,
    Condition,
    ConditionError,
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
# The biome scans of the corpora have a radius of 19 chunks around the spawn point, so a corpus has only part of the
# farther biome pairs.
BIOME_REACH_BLOCKS = 250
WATER_RADIUS_CHUNKS = 4

# Of the seeds of 2.9.2 and 2.9.3, 26.8% and 26.5% have a village with a smeltery within 320 blocks. Each count is from
# more than 19,000 seeds.
_CORPUS_FOLDERS = {
    ('2.9.2', 'RWG2_CONTINENTS'): 'continents',
    ('2.9.3', 'RWG2_CONTINENTS'): 'continents',
}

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

NO_SITE = np.iinfo(np.uint16).max
_NO_PAIR = np.iinfo(np.uint8).max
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


def buildCorpus(
    rows: Iterable[Mapping[str, Any]],
    pieces: Sequence[str],
    dry_biomes: Collection[int],
    *,
    has_biome_pairs: bool = False,
) -> Corpus:
    """Build the corpus of a run without a gate. `has_biome_pairs` is for rows from a run with the biome scan."""
    measured_filters: tuple[PrefilterFilter, ...] = (
        *(VillagePieceFilter('', _NEAREST, (piece,)) for piece in pieces),
        EnchantingTableFilter('', _NEAREST),
        CovenCircleFilter('', _NEAREST, dry_biome=False),
        CovenCircleFilter('', _NEAREST, dry_biome=True),
        BiomePairFilter('', _NEAREST, max_gap_chunks=_NO_PAIR),
    )
    seeds = []
    distances = []
    water_columns = []
    biome_gaps = []
    for row in rows:
        seeds.append(Seed(row['seed']))
        distances.append([_roundUp(measures.measureRow(entry, row, dry_biomes)) for entry in measured_filters])
        water_columns.append(
            [measures.countWaterColumns(row, radius_chunks) for radius_chunks in range(WATER_RADIUS_CHUNKS + 1)],
        )
        biome_gaps.append(row.get('biomeregion', {}).get('pg', _NO_PAIR))
    blocks = np.array(distances, dtype=np.uint16).reshape(len(seeds), len(measured_filters))
    return Corpus(
        seeds=np.array(seeds, dtype=np.int64),
        pieces=np.array(pieces, dtype=np.str_),
        piece_blocks=blocks[:, : len(pieces)],
        enchanting_table_blocks=blocks[:, -4],
        coven_blocks=blocks[:, -3],
        dry_coven_blocks=blocks[:, -2],
        water_columns=np.array(water_columns, dtype=np.uint32).reshape(len(seeds), WATER_RADIUS_CHUNKS + 1),
        biome_pair_blocks=blocks[:, -1] if has_biome_pairs else None,
        biome_pair_gaps=np.array(biome_gaps, dtype=np.uint8) if has_biome_pairs else None,
        checked_seeds=len(seeds),
        gates=(),
    )


def selectInsideGates(corpus: Corpus, gates: Sequence[PrefilterFilter], checked_seeds: int) -> Corpus:
    """Build the corpus of a search with gates from the values of the seeds that passed the gates.

    `gates` may be stricter than the gates of the search.
    """
    inside = checkFilters(corpus, gates)
    columns: dict[str, Any] = {
        name: column[inside] for name in SEED_COLUMNS if (column := getattr(corpus, name)) is not None
    }
    return replace(corpus, **columns, checked_seeds=checked_seeds, gates=tuple(gates))


def mergeCorpora(corpora: Sequence[Corpus]) -> Corpus:
    """Merge the parts of a calibration sweep.

    Raises:
        CorpusError: the corpora don't have the same village pieces.
    """
    if any(corpus.pieces.tolist() != corpora[0].pieces.tolist() for corpus in corpora):
        raise CorpusError('the parts of the corpus have different village pieces. Start a new sweep')
    columns: dict[str, Any] = {
        name: np.concatenate([getattr(corpus, name) for corpus in corpora])
        for name in SEED_COLUMNS
        if getattr(corpora[0], name) is not None
    }
    return replace(corpora[0], **columns, checked_seeds=sum(corpus.checked_seeds for corpus in corpora))


def storeCorpus(corpus: Corpus, corpus_path: Path) -> None:
    corpus_path.parent.mkdir(parents=True, exist_ok=True)
    part_path = corpus_path.with_suffix('.part.npz')
    columns = {name: getattr(corpus, name) for name in ('pieces', *SEED_COLUMNS)}
    np.savez_compressed(
        part_path,
        **{name: column for name, column in columns.items() if column is not None},
        checked_seeds=np.array(corpus.checked_seeds),
        gates=np.array(conditions.formatCondition(Condition('gates', corpus.gates, ())) if corpus.gates else ''),
    )
    part_path.replace(corpus_path)


def readCorpus(corpus_path: Path) -> Corpus:
    """
    Raises:
        CorpusError: the file doesn't exist, or isn't a corpus.
    """
    try:
        with np.load(corpus_path) as columns:
            raw_gates = str(columns['gates'])
            seed_columns: dict[str, Any] = {name: columns.get(name) for name in SEED_COLUMNS}
            return Corpus(
                **seed_columns,
                pieces=columns['pieces'],
                checked_seeds=int(columns['checked_seeds']),
                gates=conditions.parseCondition(raw_gates).prefilter_filters if raw_gates else (),
            )
    except (OSError, ValueError, KeyError, ConditionError) as exc:
        raise CorpusError(f'could not read the corpus {corpus_path}: {exc}') from exc


def listCorpusPaths(pack_version: str | None, world_type: str) -> list[Path]:
    """Return an empty list when the app doesn't have a corpus for the pack version and the world type."""
    folder = _CORPUS_FOLDERS.get((pack_version or '', world_type))
    if folder is None:
        return []
    return sorted(path for pattern in ('random-*.npz', 'search-*.npz') for path in (CORPORA_DIR / folder).glob(pattern))


def checkPrefilterFilters(corpus: Corpus, condition: Condition) -> SeedPasses:
    """Skip a filter when the corpus doesn't have the values of the filter."""
    filters = [entry for entry in condition.prefilter_filters if selectValues(corpus, entry) is not None]
    return SeedPasses(
        inside_limits=checkFilters(corpus, filters),
        inside_bands=checkFilters(corpus, conditions.widenLimits(filters)),
    )


def checkFilters(corpus: Corpus, filters: Iterable[PrefilterFilter]) -> NDArray[np.bool_]:
    """Return an element for each seed of the corpus.

    Raises:
        CorpusError: the corpus doesn't have the values of a filter.
    """
    inside = np.ones(len(corpus.seeds), dtype=np.bool_)
    for entry in filters:
        values = selectValues(corpus, entry)
        if values is None:
            raise CorpusError(f'the corpus does not have the values of {entry}')
        match entry.limit.kind:
            case LimitKind.AT_MOST:
                inside &= values <= entry.limit.value
            case LimitKind.AT_LEAST:
                inside &= values >= entry.limit.value
    return inside


def selectValues(corpus: Corpus, entry: PrefilterFilter) -> NDArray[Any] | None:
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
            if corpus.biome_pair_blocks is None or corpus.biome_pair_gaps is None:
                return None
            return np.where(corpus.biome_pair_gaps <= entry.max_gap_chunks, corpus.biome_pair_blocks, NO_SITE)


def _roundUp(finding: Finding | None) -> int:
    # limits are whole numbers, so a distance and the rounded distance pass the same limits
    return NO_SITE if finding is None or finding.value > REACH_BLOCKS else math.ceil(finding.value)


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
    # null when the run didn't have the biome scan
    biome_pair_blocks: NDArray[np.uint16] | None
    # chunks between the two squares
    biome_pair_gaps: NDArray[np.uint8] | None
    # includes the seeds outside the gates
    checked_seeds: int
    # each seed of the corpus is inside the limits
    gates: tuple[PrefilterFilter, ...]


# columns with a row for each seed
SEED_COLUMNS = (
    'seeds',
    'piece_blocks',
    'enchanting_table_blocks',
    'coven_blocks',
    'dry_coven_blocks',
    'water_columns',
    'biome_pair_blocks',
    'biome_pair_gaps',
)


@dataclass(frozen=True)
class SeedPasses:
    """Both arrays have an element for each seed of the corpus."""

    inside_limits: NDArray[np.bool_]
    # includes the seeds inside the limits
    inside_bands: NDArray[np.bool_]
