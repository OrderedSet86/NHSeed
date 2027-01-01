"""Types that the modules of the seed search share."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import NewType


Seed = NewType('Seed', int)
ByteCount = NewType('ByteCount', int)
# `<registry name>:<damage>`, such as `gregtech:gt.metaitem.01:11305`
ItemKey = NewType('ItemKey', str)


class LimitKind(Enum):
    AT_MOST = 'at_most'
    AT_LEAST = 'at_least'


@dataclass(frozen=True)
class Limit:
    """A seed with a value from `value` to `near_miss_value` is a near miss. The two are equal for a hard limit."""

    kind: LimitKind
    value: int
    near_miss_value: int


@dataclass(frozen=True)
class VillagePieceFilter:
    """Distance to the nearest village piece of one of the classes."""

    label: str
    limit: Limit
    pieces: tuple[str, ...]


@dataclass(frozen=True)
class EnchantingTableFilter:
    """Distance to the nearest enchanting table of a Roguelike dungeon."""

    label: str
    limit: Limit


@dataclass(frozen=True)
class CovenCircleFilter:
    """Distance to the nearest Witchery coven circle."""

    label: str
    limit: Limit
    # a circle in a biome with rain doesn't count
    dry_biome: bool


@dataclass(frozen=True)
class WaterFilter:
    """Count of water columns around the spawn chunk."""

    label: str
    limit: Limit
    radius_chunks: int


@dataclass(frozen=True)
class BiomePairFilter:
    """Distance to the farther of a no-rain square and a humid square. Each square has 5 x 5 chunks."""

    label: str
    limit: Limit
    # chunks between the two squares. Touching squares have the gap 0
    max_gap_chunks: int


@dataclass(frozen=True)
class StructureChestFilter:
    """Count of the items in the chests of villages and Roguelike dungeons around the spawn chunk."""

    label: str
    limit: Limit
    items: tuple[ItemKey, ...]
    radius_chunks: int
    # when true, the count is from the chest with the most of these items
    one_chest: bool


@dataclass(frozen=True)
class WantedItem:
    name: str
    items: tuple[ItemKey, ...]
    minimum: int


@dataclass(frozen=True)
class StructureListFilter:
    """Count of the wanted items that the chests of villages and Roguelike dungeons have in the minimum number."""

    label: str
    limit: Limit
    wanted_items: tuple[WantedItem, ...]
    radius_chunks: int


@dataclass(frozen=True)
class ClayFilter:
    """Count of clay blocks around the spawn chunk."""

    label: str
    limit: Limit
    radius_chunks: int


@dataclass(frozen=True)
class OreVeinFilter:
    """Distance to the centre of the nearest vein of one of the GregTech ore mixes."""

    label: str
    limit: Limit
    mixes: tuple[str, ...]


@dataclass(frozen=True)
class ChestItemFilter:
    """Count of the items in all chests around the spawn chunk."""

    label: str
    limit: Limit
    items: tuple[ItemKey, ...]
    radius_chunks: int


@dataclass(frozen=True)
class LootTable:
    """An item counts at most `item_caps` times. Both mappings have display names, such as `Steel Ingot`."""

    item_values: Mapping[str, float]
    item_caps: Mapping[str, int]


@dataclass(frozen=True)
class LootValueFilter:
    """Value of all chests around the spawn chunk."""

    label: str
    limit: Limit
    table: LootTable
    radius_chunks: int


@dataclass(frozen=True)
class LootRanking:
    """Sort by the value of the chests of villages and Roguelike dungeons around the spawn chunk."""

    table: LootTable
    radius_chunks: int


# the values of these filters are in the rows of the site stage
PrefilterFilter = VillagePieceFilter | EnchantingTableFilter | CovenCircleFilter | WaterFilter | BiomePairFilter
# the values of these filters are in the rows of the chest stage
ChestStageFilter = StructureChestFilter | StructureListFilter
# the values of these filters are in the full generation reports
ReportFilter = ClayFilter | OreVeinFilter | ChestItemFilter | LootValueFilter


@dataclass(frozen=True)
class Condition:
    name: str
    prefilter_filters: tuple[PrefilterFilter, ...]
    report_filters: tuple[ReportFilter, ...]
    chest_filters: tuple[ChestStageFilter, ...] = ()
    loot_ranking: LootRanking | None = None
    # number of filters that a match can fail
    allowed_misses: int = 0


@dataclass(frozen=True)
class Position:
    x: int
    z: int
    # height of the block at the position. Null when the height isn't known
    y: int | None = None


@dataclass(frozen=True)
class ItemCount:
    name: str
    count: int


@dataclass(frozen=True)
class Place:
    position: Position
    # items or loot value of a chest, or distance to a biome square in blocks
    value: float
    # the wanted items in the chest
    contents: tuple[ItemCount, ...] = ()


@dataclass(frozen=True)
class Finding:
    # a distance in blocks, a count, or a loot value
    value: float
    # null for a value of more than one place
    position: Position | None
    # the chests of a sum, the chests with the wanted items, or the dry square and the humid square of a pair
    places: tuple[Place, ...] = ()
    # names of the wanted items that the chests don't have in the minimum number
    missing_items: tuple[str, ...] = ()


@dataclass(frozen=True)
class SeedMatch:
    """`findings` has the order of `conditions.listFilters()`, and ends at the last measured filter.

    A finding is null when the scan doesn't have a place for the filter.
    """

    seed: Seed
    spawn: Position
    findings: tuple[Finding | None, ...]
    loot_value: float = 0


class CheckOutcome(Enum):
    PASSED = 'passed'
    MISSED = 'missed'
    # the scan doesn't have such a place
    NOT_FOUND = 'not_found'
    # an earlier filter rejected the seed
    UNCHECKED = 'unchecked'


@dataclass(frozen=True)
class FilterCheck:
    outcome: CheckOutcome
    # null when the row of the seed doesn't have the value
    finding: Finding | None


@dataclass(frozen=True)
class CheckedSeed:
    """`checks` has the order of `conditions.listFilters()`."""

    seed: Seed
    # null when the prefilter killed the seed
    spawn: Position | None
    checks: tuple[FilterCheck, ...]


@dataclass(frozen=True)
class PrismInstance:
    name: str
    minecraft_dir: Path
    pack_version: str | None
    default_world_type: str
    world_types: tuple[str, ...]
    # the record that routemap-bootstrap.py takes as an argument
    bootstrap_record: Mapping[str, object]


@dataclass(frozen=True)
class ProbeJars:
    probe: Path
    # the fix jar of the instance replaces this jar
    fix: Path | None


@dataclass(frozen=True)
class SearchSettings:
    instance_name: str
    world_type: str
    radius_chunks: int
    probe_jar: Path
    fix_jar: Path | None
    # hash of the mods and the jars that the results of the search come from
    server_fingerprint: str


class PrefilterStage(Enum):
    """A seed takes about 10 times as long in `CHESTS`, so `CHESTS` runs for the seeds that pass `SITES`."""

    SITES = 'prefilter'
    CHESTS = 'chests'


@dataclass(frozen=True)
class PrefilterBatch:
    stage: PrefilterStage
    seeds_path: Path
    rows_path: Path
    seeds: tuple[Seed, ...]


@dataclass(frozen=True)
class PrefilterRunTime:
    seeds: int
    seconds: float


@dataclass(frozen=True)
class SeedOutcome:
    seed: Seed
    # null when the probe wrote the report
    error: str | None
    seconds: float


@dataclass(frozen=True)
class SearchSpeed:
    """Server time without the boot. A field is null when the search didn't run the stage."""

    prefilter_seconds_per_seed: float | None
    warm_seconds_per_seed: float | None
    # null in a search of an earlier version of the app
    boot_seconds: float | None = None


@dataclass(frozen=True)
class RemainingWork:
    max_servers: int
    # time until each running prefilter server finishes the batch
    prefilter_seconds: tuple[float, ...]
    # time until each running warm server finishes the current world
    warm_seconds: tuple[float, ...]
    booted_warm_servers: int
    # time of each waiting batch without the boot
    batch_seconds: tuple[float, ...]
    boot_seconds: float
    # worlds that a server hasn't started
    expected_worlds: float
    world_seconds: float


@dataclass(frozen=True)
class SearchSummary:
    # the near misses are after the seeds inside each limit
    matches: tuple[SeedMatch, ...]
    failed_seeds: tuple[Seed, ...]
    speed: SearchSpeed
    # false after a stop request before the last result
    finished: bool


class ServerActivity(Enum):
    BOOTING_CHECKS = 'booting_checks'
    BOOTING_WORLDS = 'booting_worlds'
    CHECKING = 'prefilter'
    STARTING_WORLD = 'starting_world'
    GENERATING = 'generating'
    IDLE = 'idle'


@dataclass(frozen=True)
class ServerStatus:
    number: int
    activity: ServerActivity
    # seconds of the boot, seeds of a batch, or chunks of a world
    done: float
    total: float
    seed: Seed | None
    ram: ByteCount


@dataclass(frozen=True)
class SearchProgress:
    checked_seeds: int
    candidates: int
    waiting_seeds: int
    generated_seeds: int
    # sorted by rank, with the near misses last
    matches: tuple[SeedMatch, ...]
    # rejected seeds, closest first
    closest: tuple[CheckedSeed, ...]
    # count for each filter of `conditions.listFilters()`
    rejections: tuple[int, ...]
    servers: tuple[ServerStatus, ...]
    # null while the time of a check isn't known
    seconds_left: float | None
    # log of the last crashed server
    crash_log: Path | None
    # jars of the instance that only work in the Minecraft client
    excluded_mods: tuple[str, ...]


@dataclass(frozen=True)
class ResourceLimits:
    ram_reserve: ByteCount
    max_servers: int


class ServerKind(Enum):
    PREFILTER = 'prefilter'
    WARM = 'warm'


@dataclass(frozen=True)
class Workload:
    waiting_batches: int
    waiting_survivors: int
    prefilter_servers: int
    warm_servers: int
    booted_warm_servers: int


@dataclass(frozen=True)
class RamForecast:
    available: ByteCount
    # RAM that the running servers haven't taken yet
    unclaimed: ByteCount
    per_server: ByteCount


@dataclass(frozen=True)
class ServerSpec:
    java: Path
    server_dir: Path
    world_type: str
    preferred_port: int


class NhseedError(RuntimeError):
    """`main()` prints the message of the error to the player."""


class ConditionError(NhseedError):
    pass


class CorpusError(NhseedError):
    pass


class ServerSetupError(NhseedError):
    pass


class SearchFolderError(NhseedError):
    pass


class ServerCrashError(NhseedError):
    pass
