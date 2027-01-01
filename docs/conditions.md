# Search conditions

`--condition` takes a preset or a condition file. The presets are in [nhseed/presets](../nhseed/presets):

| Preset | Condition |
|---|---|
| `blacksmith-300` | A blacksmith at most 300 blocks from the spawn point |
| `smeltery-200` | A Tinkers' Construct smeltery at most 200 blocks away |
| `smeltery-and-water` | A smeltery at most 300 blocks away, and 256 water columns within 4 chunks |
| `smeltery-and-clay` | A smeltery at most 300 blocks away, and 2,000 clay blocks within 8 chunks |
| `enchanting-table-200` | An enchanting table of a Roguelike dungeon at most 200 blocks away |
| `meowgate` | The conditions below |
| `stargate` | `meowgate` with the enchanting table at most 500 blocks away |

`meowgate` has these conditions:

- a Tinkers' Construct smeltery at most 200 blocks away
- a Witchery coven circle at most 500 blocks away
- an enchanting table of a Roguelike dungeon at most 200 blocks away
- a no-rain square and a humid square of 5 x 5 chunks that touch, both at most 200 blocks away
- a chest with 2 Obzinite Large Plates within 60 chunks. The item name on a server is Alumite Large Plate

The seeds sort by the value of the chests within 60 chunks, from the value table
[nhseed/value_tables/meowgate.json](../nhseed/value_tables/meowgate.json).

## Condition files

A condition file has a list of filters. The file format is at the top of
[nhseed/conditions.py](../nhseed/conditions.py). These measures exist:

| Measure | Value | Stage |
|---|---|---|
| `village_piece` | Distance to the nearest village building of a class | Prefilter |
| `enchanting_table` | Distance to the nearest enchanting table of a Roguelike dungeon | Prefilter |
| `coven_circle` | Distance to the nearest Witchery coven circle | Prefilter |
| `water_columns` | Water columns around the spawn point | Prefilter |
| `biome_pair` | Distance to the farther of a no-rain square and a humid square of 5 x 5 chunks | Prefilter |
| `structure_chest_item` | Count of an item in the chests of villages and Roguelike dungeons, up to 60 chunks away | Chest stage |
| `structure_chest_list` | Count of the items of a list that these chests have in the wanted amount | Chest stage |
| `clay_blocks` | Clay blocks around the spawn point | Full generation |
| `ore_vein` | Distance to the nearest vein of a GregTech ore mix | Full generation |
| `chest_item` | Count of an item in the chests around the spawn point | Full generation |
| `loot_value` | Value of the chests around the spawn point, from a list of item values | Full generation |

A limit can have a near-miss band, such as `limit_blocks` 200 with `near_miss_blocks` 250. A seed inside the band is in
the results, below the seeds inside each limit. Seeds sort by the count of missed limits, then by the loot value when
the condition has `rank_by_loot`, and then by the overshoot. The overshoot is relative to the limit, because blocks and
counts don't have a common unit.

A condition with `allowed_misses` 1 matches a seed that fails one filter. A search of random seeds with `allowed_misses`
is slow, because a
seed isn't skipped at the first miss. The **Allow 1 miss** button of the page takes the seeds
from a finished search, and runs only the checks that these seeds don't have yet.

## Odds

`nhseed estimate` prints the share of random seeds that match a condition, before a search:

```bash
uv run nhseed estimate --instance GT_New_Horizons_2.9.2_Java_17-26 --condition smeltery-and-water
```

The estimate comes from the measured values of earlier runs. The app has data for `RWG2_CONTINENTS` worlds of packs
2.9.2 and 2.9.3.

| File in `nhseed/corpora/continents/` | Seeds | Values |
|---|---|---|
| `random-2.9.2.npz` | 3,000 random seeds | Each site measure except `biome_pair`, and 31 pieces for `village_piece` |
| `random-2.9.3.npz` | 200 random seeds | Each site measure, and the smeltery for `village_piece` |
| `search-2.9.3.npz` | 278 of 36,000 checked seeds. The 278 seeds are inside the gates | Each site measure, and the smeltery for `village_piece` |
| `chests.npz` | 5,000 random seeds | `structure_chest_item` and `structure_chest_list` for each item of the page |
| `worlds.npz` | 471 generated worlds | `clay_blocks`, `ore_vein`, `chest_item`, and `loot_value` |

The gates of the search are a smeltery within 250 blocks, a coven circle within 500 blocks, and an enchanting table
within 500 blocks. The rows are from the stargate search in
[gtnh-seedlib](https://github.com/OrderedSet86/gtnh-seedlib/tree/main/gtnh-2.9.3).

`chests.npz` is from `RWG` worlds of a 2.9.0 daily build. The dungeons of both world types have about the same number of
chests: 160 and 156 chests per seed within 30 chunks. The rate of each item is corrected with 200 random seeds of pack
2.9.3. `worlds.npz` is from searches for a village in pack 2.9.2, and has weights that correct the distances of the
villages. `tools/build_odds_samples.py` builds both files.

The odds follow the distance in each filter. When one limit of `stargate` is a block less than the default, the odds
change by less than 3%. `nhseed/odds.py` has the method.
