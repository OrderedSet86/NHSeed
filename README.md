# GTNH seed search

GTNH speedrunners build seed conditions, run the search on their computer, and pick seeds from the results with this
app. The app is a Prism Launcher instance with a page in the browser.

## Install

Requirements:

- Windows or Linux on a 64-bit Intel or AMD processor
- 8 GB of free RAM for each search server, on top of the RAM that you keep free for other programs. The page has a slider
  for the RAM to keep free. The default is a sixth of the RAM of the computer, from 2 GB to 10 GB
- a GTNH instance in the same Prism Launcher. The odds of a condition exist for packs 2.9.2 and 2.9.3 and the world type
  Continents
- an internet connection for the first search

1. In Prism, click **Add Instance**, then **Import**, and choose `GTNH-Seed-Search-0.1.0-windows.zip` or
   `GTNH-Seed-Search-0.1.0-linux.zip`.
2. Start the instance with the magnifying glass icon. A small window and the search page open.
3. Choose a GTNH instance and a preset on the page, and click **Start**.

Close the small window to stop the app. The searches stay on the computer, and **Resume** on the page continues a
search.

A world has the searched features only when the GTNH instance has the `gtnhdeterminism` mod. Presets with a coven circle
(`Meowgate` and `Stargate`) need `gtnhdeterminism` 0.18.0 or later. The app is checked with 0.18.0. The page has the path of
the file to copy.

A client-only mod that a player added to the pack can crash the search server. Remove the mod from a copy of the
instance, and search with the copy.

## Item list

An item list is one filter for many chest items. The filter counts the items of the list that the chests of villages and
Roguelike dungeons have in the wanted amount.

1. Click **+ Filter**, and then **Item list from text or CSV**.
2. Paste the list, or click **Open file**. Each line has an item and an amount:

   ```csv
   item,amount
   Obzinite Large Plate,2
   minecraft:diamond:0,5
   ```

   Lines such as `Diamond x5` and `5 diamonds` work too. The amount of a line without a number is 1.
3. Click **Use list**, and choose with the slider of the filter how many items of the list to require.

A chat assistant can write the list. Click **Prompt for an AI**, paste the prompt into the chat, and write the items that
you want at the end. The prompt has the format and the names of the 1,135 items.

## Routemap of a seed

A routemap is an interactive map with ore veins, chests, and structures of the Overworld, the Nether, and the Twilight
Forest, up to 60 chunks from the spawn point.

1. Keep 8 GB of RAM and 2 GB of disk space free.
2. Open the **Routemap** tab, enter a seed, and choose the world type of your world. The button at the top right has the
   pack version. For a seed of a search, select the seed in the results instead.
3. Click **Make routemap**. A routemap takes 15 to 20 minutes on a desktop computer, and a search can run at the same
   time.
4. Click **Open routemap** to view the map, or **Save** to download the map. The **Routemap** tab has a list of the
   finished routemaps.

The seed field accepts the same text as the seed field of Minecraft, such as `-42` or `hello`. A world has the chests
and ore veins of the map only when the GTNH instance has the `gtnhdeterminism` mod.

**Save** downloads one HTML file of about 20 MB. A browser opens the file without Prism and without this app, so you can
move the file or send the file to another player.

## Build the zips

```bash
git submodule update --init
```

```bash
uv run python tools/build_release.py --out dist --probe-jar worldgenprobe.jar --fix-jar gtnhdeterminism.jar
```

The first command downloads gtnh-determinism and the last commit of gtnh-seedlib, which has the viewer of the routemaps.
Install [uv](https://docs.astral.sh/uv/) and a JDK 9 or later before the second command. Both jars come from
[release 0.18.0](https://github.com/OrderedSet86/gtnh-determinism/releases/tag/v0.18.0) of gtnh-determinism.

## Release

The **Release** workflow ([release.yml](.github/workflows/release.yml)) tests the app, builds both zips, and creates a
GitHub release with the zips and the checksum file.

1. Release gtnh-determinism, and move the submodule to the tag of the release. The workflow downloads the jars of that
   release.
2. Change `version` in `pyproject.toml`, and push the commit.
3. Open **Actions**, then **Release** on GitHub, and click **Run workflow**.

## Search from the command line

Install a GTNH instance in Prism and [uv](https://docs.astral.sh/uv/). Download the `worldgenprobe` jar from
[release 0.18.0](https://github.com/OrderedSet86/gtnh-determinism/releases/tag/v0.18.0) of gtnh-determinism.

```bash
git submodule update --init
```

```bash
uv run nhseed search --instance GT_New_Horizons_2.9.2_Java_17-26 --condition blacksmith-300 --seeds 2000 --probe-jar worldgenprobe.jar
```

`nhseed` copies the mods of the instance into a server folder below `~/.cache/nhseed`, and doesn't change the instance.
The search has up to three stages:

1. The prefilter server checks each seed without a world.
2. When the condition has a limit on structure chests or a sort by loot, the prefilter server computes the chests of
   villages and Roguelike dungeons for each seed that passes stage 1.
3. A warm server generates the world around the spawn point of each seed that passes the earlier stages, and writes a
   report to `reports/` in the search folder.

`nhseed` prints the path of the search folder at the start. After Ctrl+C or a crash, continue the search with the path:

```bash
uv run nhseed resume ~/.cache/nhseed/searches/2026-12-30-143000-blacksmith-300
```

A server starts only when 10 GiB of RAM stay free. `--ram-reserve` and `--cores` set the limits.

## License

NHseed is under the LGPL 3.0 ([COPYING.LESSER](COPYING.LESSER) and [COPYING](COPYING)). The zips also have these parts:

| Part | License |
|---|---|
| Scripts of gtnh-determinism | LGPL 3.0 |
| `gtnhdeterminism` and `worldgenprobe`, the mods of gtnh-determinism | GPL 3.0 |
| Leaflet, the map library of the routemaps | BSD 2-Clause |
| Python, numpy, pillow, psutil, and certifi | The license files are in `python/` |

## Icon

`launcher/icon.png` and `nhseed/web/icon.png` have a part of *The Oxbow* (Thomas Cole, 1836), a painting in the public
domain. The image comes from
[Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Cole_Thomas_The_Oxbow_%28The_Connecticut_River_near_Northampton_1836%29.jpg).

## Conditions

`--condition` takes a preset or a condition file. The presets are in [nhseed/presets](nhseed/presets):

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
[nhseed/value_tables/meowgate.json](nhseed/value_tables/meowgate.json).

A condition file has a list of filters. The file format is at the top of
[nhseed/conditions.py](nhseed/conditions.py). These measures exist:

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

## Release test

Both zips have the probe jar `worldgenprobe-0.17-redo.jar` and the fix jar of gtnh-determinism commit `1338293`. The test
searched for `smeltery-and-clay` in pack 2.9.2.[^release-runs]

| Check | Linux | Windows 11 container |
|---|---|---|
| Launcher opens the page | Yes, through a stub of `xdg-open` | Yes, in Edge |
| Server assembly | 2 s, with cached downloads | 81 s, with the downloads |
| Prefilter | 400 seeds, 104 passed | 60 seeds, 15 passed |
| Stop | **Stop** on the page: servers exited in 3 s | Closed window: app and server exited in 2 s |
| Resume after a restart of the app | Continued at 34 of 104 worlds | Continued at 4 of 15 worlds |

## Phase 0 findings

- **Launcher kind:** a Prism instance with a custom component whose `mainClass` is the launcher class. The instance
  doesn't have a `net.minecraft` component (zip A).
- **Search backend on Windows:** warm search, with the probe of phase 1. The probe of release v0.17 stops after 2 of 10
  seeds.
- **Bundled Python on Windows:** `javaw.exe` starts the embeddable `pythonw.exe` without a SmartScreen prompt or a
  Defender detection.

### Launcher kind

The flatpak Prism 11.1.0 on Linux ran the test launcher from zip A and zip B under headless gamescope.[^linux-runs]

| Check | Zip A (without Minecraft) | Zip B (Minecraft 1.7.10) |
|---|---|---|
| Prism starts the main class | Yes | Yes |
| Java | The global Java of Prism (Temurin 25 here) | Java 8 (`jre-legacy`), from the Minecraft component |
| Arguments | `--width 854 --height 480` | Minecraft's arguments, with `--accessToken` |
| Downloads of an offline launch | None | Minecraft 1.7.10 and its libraries and assets |
| Child process from the instance folder | Starts | Starts |
| HTTP server on `127.0.0.1`, request from the host | Answers | Answers |
| Swing window | Opens | Opens |

Prism passes the environment variables `INST_DIR`, `INST_MC_DIR`, `INST_JAVA`, and `INST_ID` to the launcher.

The launcher follows these findings:

- Prism passes the global memory settings to the launcher, such as `-Xms6048m -Xmx8192m`. Set `OverrideMemory=true`
  and a small heap in the `instance.cfg` of the app instance.
- An online launch fails with `Null jar is specified in the metadata` on an instance without a main jar. The launcher
  jar is the `mainJar` of the component. An offline launch skips the check.
- An online launch of an instance without `net.minecraft` downloads the `legacy` assets of Minecraft (111 MB) into the
  assets folder of Prism. When the folder has the assets of 1.7.10, Prism downloads 5 MB.
- `Desktop.browse()` isn't supported in the flatpak sandbox on Java 8 or Java 21. In the sandbox, `/usr/bin/xdg-open`
  opens a URL through the desktop portal. The launcher calls `xdg-open` on Linux, and the browser of the
  desktop opens the page. On Windows, `Desktop.browse()` opens Edge.
- Prism starts an instance only when the Prism folder has a Microsoft account. When the folder has only an offline
  account, the launch stops at a "No Accounts" dialog. A player of GTNH has a Microsoft account, so the app isn't
  affected. The Windows container doesn't have a Microsoft account. On Windows, the test imports the zip through Prism,
  and then `win-launch.bat` starts the launcher with `javaw.exe` as Prism starts a game.
- The flatpak Prism reads only the folder `~/.var/app/org.prismlauncher.PrismLauncher/data`. The helper
  runs in the sandbox, and reads the player's GTNH instance from the same Prism folder.
- The MSVC build of portable Prism 12.0.0 doesn't start on a Windows 11 without the Visual C++ runtime
  (`MSVCP140.dll`). The MinGW build starts.

### Warm search on Windows

The Windows container ran a warm batch of 10 seeds at radius 8 on a 2.9.2 server, with the command of the Linux
run.[^warm-runs]

| Probe | Seeds with a report |
|---|---|
| Release v0.17 | 2 of 10 |
| Phase 1, first run | 10 of 10 |
| Phase 1, second run | 10 of 10 |

Applied Energistics 2 (AE2) maps the compass file of a world into memory, and closing the file doesn't free the
mapping. Windows can't delete a mapped file, so v0.17 stops at `could not delete C:\nhseed\server-2.9.2\World`. The
phase 1 probe logs the file and the reason:

```
savefolder.undeleted folder=World files=4 next=World-probe1 first=java.nio.file.FileSystemException: World\AE2\compass\0_-1024_-1024.dat: The process cannot access the file because it is being used by another process
```

The next seed then runs in a new save folder, and `SaveFolders.replace()` deletes the undeleted folder at a later seed.
After a run, the last save folder is still on disk, and sometimes a second folder too.

### Repeatability of warm runs

Two warm runs of the same seeds can differ in a few chunks, on the same system and with the same probe. Each run has
2,890 chunks (10 seeds, 289 chunks each). The table has the count of chunks with different blocks:

| | v0.17 Linux, run 2 | Phase 1 Linux, run 1 | Phase 1 Linux, run 2 | Phase 1 Windows, run 1 | Phase 1 Windows, run 2 |
|---|---:|---:|---:|---:|---:|
| v0.17 Linux, run 1 | 10 | 12 | 11 | 2 | 1 |
| v0.17 Linux, run 2 | | 4 | 1 | 12 | 9 |
| Phase 1 Linux, run 1 | | | 3 | 12 | 13 |
| Phase 1 Linux, run 2 | | | | 13 | 10 |
| Phase 1 Windows, run 1 | | | | | 3 |

The runs fall into two groups. One group has run 1 of v0.17 on Linux and the two Windows runs, and the other group has
the other three Linux runs. Two runs of one group differ in 1 to 4 chunks, and two runs of different groups differ in 9
to 13 chunks. Two causes are known.

**Leftovers of the previous world.** Et Futurum has a static cache of deepslate positions, `deepslateRedoCache`, with
the dimension id as the key. Et Futurum doesn't clear the cache when a world closes. The first chunk population of the
next world then loads the cached chunks, and the early loads change the population order. After seed 1, seed 42 has 5 of
289 chunks with other blocks than a cold boot. When `resetStatics()` clears the cache, seed 42 has the blocks of the
cold boot in a batch of 10 seeds and in the reversed batch, and seed -1 differs in 0 and 1 chunks in place of 4.

**Generator order.** Forge sorts the world generators by weight, and 19 of the 30 generators have weight 0. The order of
those 19 generators comes from identity hash codes, and was different in each of four launches. The fix jar of commit
`1338293` sorts generators of equal weight by class name.[^generator-order] With that jar, the 289 chunks of 5 seeds
have the same blocks in a cold boot, a warm batch, and the reversed warm batch. With the fix jar of v0.17, two cold
boots differ in 0 to 2 chunks per seed.

The search data of seed -1 differs in chunk (-6, 5) for the same reason. The chunk has 847 or 819 gravel, depending on
the generator order. The chunk is outside the 289 chunks of the comparison.

### Bundled Python on Windows

Portable Prism 12.0.0 imported test zip C. Zip C has the embeddable Python 3.12.8 in `python/`.[^windows-runs] Before
the import, the zip had the mark of a browser download (`Zone.Identifier` with `ZoneId=3`). The files that Prism
extracted don't have the mark. Then `javaw.exe` started the test launcher twice:

| Run | Mark on the files of `python/` | `pythonw.exe` | Prompt or detection |
|---|---|---|---|
| 1 | No mark, as Prism extracted the files | Started, exit 0 | None |
| 2 | `ZoneId=3` on each file | Started, exit 0 | None |

`Get-MpThreatDetection` didn't list a detection after the two runs.

## Phase 1 findings

The probe changes are in `probe-build/` of gtnh-determinism, in commit `e15361b`.

| Change | Check | Result |
|---|---|---|
| Value on each kill row | The phase 1 probe and the unmodified probe on 2,260 seeds in 5 gate setups[^gate-runs] | Each row is the same, apart from the new `value` field |
| Value on each kill row | The first 2,000 seeds of the 650,000-seed sweep of 2026-07-26 | The kill gate of each seed is the same |
| Measure mode | The measured values and the limits of the run against the kill decisions of a normal run, on 260 seeds in 4 gate setups | The same decision for each seed |
| Progress file | A warm daemon job, with a read of the file each 0.5 s | A new count about once per second. Each read was valid JSON |
| Exit when stdin closes | Stdin closed in the middle of a warm job | The JVM exited after 0.7 s |

- **Value of `enchant` and `tower` on a kill row:** the nearest of the dungeons that the gate checked. An unchecked
  dungeon beyond the limit can be nearer. Measure mode has the nearest dungeon of the scan.
- **Missing gate in measure mode:** when the stage of a gate fails, `gates` doesn't have the gate. `MeteorPrefilter`
  throws an exception on `RWG2_CONTINENTS`, because the meteor screen is written for the level type `rwg`.
- **Time of measure mode:** 0.5 s per seed with village, Witchery, tower, and water gates, and 2.2 s per seed with
  mineshaft loot, enchanting table, tool loot, and biome region gates.

## Phase 2 findings

`nhseed` searched 2,000 random seeds of pack 2.9.2 for a blacksmith at most 300 blocks from the spawn point.[^search-runs]

| Check | Result |
|---|---|
| Seeds that match | 309 of 2,000 |
| Matches with a full generation report | 309 of 309 |
| Predicted spawn point against the spawn point of the generated world | The same for each of the 309 matches |
| Matches that `village-hunt.py` lists too | 308 of 309 |
| Rejected seeds: 20 with a blacksmith at 300 to 311 blocks, and 20 near the limit of the prefilter gate | `village-hunt.py` lists 7 of the 40. In each of the 7, the centre of the piece is 300 to 305 blocks away, and the nearest block is at most 300 blocks away |
| Helper killed with SIGKILL during the search | The servers exited in 0.8 s |
| Ctrl+C | The servers exited in 3 s |
| Resume after SIGKILL | `nhseed resume` read 1,859 finished rows, and checked the other 141 seeds |

The village of the 309th match starts 22 chunks from the spawn chunk. A report at radius 8 has villages up to 21 chunks
away, so `village-hunt.py` can't list the village.

- **Speed:** a server boots in about 90 s. The prefilter checks about 6 seeds per second, and a warm server generates a
  seed in 8 s. The 289 seeds after the resume took 15 minutes on three servers.
- **RAM:** a warm server uses 7 GB.
- **Blacksmiths of pack 2.9.2:** the piece `House2` of vanilla Minecraft doesn't generate. The VillageNames mod has nine
  weaponsmith pieces, and `nhseed/presets/blacksmith-300.json` lists the nine.
- **Spawn points far from the origin:** the prefilter scans for villages around the origin, and `nhseed` sets the scan
  for spawn points up to 1,000 blocks away. In a sample of 259 seeds, one spawn point was 1,324 blocks away. The search
  can reject a matching seed with such a spawn point.
- **Second world of a game session:** in a client test of seed 42, about 65,000 to 80,000 blocks around the spawn point
  differed between the first and the second world of a session. The cause is the static field
  `ChunkGenScheduler.tickingStarted` of Hodgepodge. Before the first server tick, Hodgepodge populates a neighbour chunk
  at once, and after the first tick, Hodgepodge queues the population. The static field has the value
  of the closed world in the next world. In fix jar 0.18.0, `PopulationDeferral.java` resets the field.
  In a test with a reset, 2,618
  blocks differed. Two first worlds differ in about 1,700 blocks. A player with fix jar v0.17 restarts the game before
  creating the world.
- **Chunks away from the spawn point (unmeasured):** the game generates the 25 x 25 chunks around the spawn point before
  the first server tick, and so does the probe. A player who walks into another new chunk gets the order after the first
  tick, so the blocks of such a chunk can differ from a report or a routemap.

## Odds check

`spikes/phase3/check_odds.py` compares the estimated odds with searches that the estimate didn't use. A typical error of
x1.5 means that the estimate is usually between 1.5 times too low and 1.5 times too high.

| Estimate | Unused search | Typical error |
|---|---|---|
| Random seeds alone | Half of the 2.9.3 search | x1.30 |
| Random seeds and half of the 2.9.3 search | Other half of the 2.9.3 search | x1.33 |
| Each corpus of the app | 2.9.2 search of 19,648 seeds in gtnh-seedlib | x1.49 |

- **Conditions:** the check has 64 combinations of smeltery, coven circle, and enchanting table limits. The errors are
  for the combinations with 8 or more matches in the unused search. The 95% intervals of the estimate and the search
  overlap for each combination.
- **Gates:** in a sample of 402 seeds with a smeltery within 250 blocks, the gate of the search passes each seed. The
  gate is on the start of the village, and the sample is from a 2.9.0 daily build.
- **Chest items:** `chests.npz` predicts 60.8 chests with Obzinite Large Plates in the 200
  random seeds of pack 2.9.3. The seeds have 62.
- **Item lists:** `tools/check_item_lists.py` compares the estimate with the chests of 5,000 random seeds, for 1,102
  random lists of 3, 6, or 12 items within 20, 40, or 60 chunks. The typical error is x1.1 to x1.7. The 5,000 seeds are the
  seeds of `chests.npz`.
- **Clay:** a search of 200 seeds with `smeltery-and-clay` had 7 matches. The estimate is 4.3 matches, and the interval
  is 2.5 to 7.1.
- **Biome pairs (little data):** the share of random seeds comes from 200 seeds. Odds for more than 250 blocks are an
  extrapolation.

## Phase 3 findings

`random-2.9.2.npz` has the values of 3,000 random seeds in `RWG2_CONTINENTS` worlds of pack 2.9.2.[^corpus-runs]

| Check | Result |
|---|---|
| Pass rate of each preset on one half of the corpus, against the 95% interval of the other half | Inside for each of the 7 presets, with the filters that have values in the corpus |
| Prefilter runs of the 5 presets without `biome_pair`, on 2,000 seeds of the corpus | Each run passes the same seeds as the corpus |
| Prefilter runs with a coven circle limit of 500 blocks, on 600 seeds of the corpus | Same seeds as the corpus. 92 seeds pass in a biome without rain, and 346 seeds pass in any biome |
| New filters on the rows of the published 2.9.3 stargate search (gtnh-seedlib) | The loot value is the same for each of the 26 ranked seeds, and the same 8 seeds have 2 plates. The 4 seeds that meet each site criterion pass the site limits of `stargate` |
| Search of 229 seeds with `stargate`, 1 plate, and a biome limit of 300 blocks[^chest-runs] | 5 seeds pass the site stage, and 4 seeds are near misses |
| Predicted chests of those 4 seeds against generated worlds with a radius of 32 chunks | Dungeon chests: 555 of 555 have the predicted items. Village chests: 31 of 31 |
| Search of 200 seeds with `smeltery-and-clay` | 58 seeds pass the prefilter, 7 seeds match, and 5 seeds are near misses. A recount from the raw reports has the same numbers |

- **Rare conditions:** 12 of the 3,000 seeds pass the smeltery, coven circle, and enchanting table limits of `stargate`,
  and 1 seed passes those limits of `meowgate`. The other limits make both conditions rarer.
- **Speed:** a sweep takes 1.3 s per seed on each of three servers. The prefilter takes 0.13 to 0.25 s per seed with the
  gates of a preset.
- **Coven circles and fix jar v0.17:** the prefilter server runs out of memory after about 50 seeds with a coven circle
  scan, because the fix jar has a reference to the world of each checked seed. Release 0.18.0
  doesn't have the problem. `nhseed` stops with an error message when a condition has a `coven_circle` filter and the
  fix jar is too old.
- **Time of the chest stage:** 2 s per seed for chests within 60 chunks, after the boot of the server.
- **Village pieces beside water:** RWG2 doesn't build a village piece with water under the piece, so the chest stage
  skips the chests of such a piece. The water check covers the 35 pieces of `_CHEST_PIECES` in `nhseed/measures.py`.
  A chest in a piece outside the list counts without the check.
- **Ore veins:** a report of pack 2.9.2 doesn't have an ore census. The `ore_vein` filter reads the list of veins that
  the probe writes beside the report.
- **Spawn point at 0, 0:** a prefilter row with `spawn_iters` 0 is valid. In 18 of 18 generated worlds of such rows, the
  spawn point is at 0, 0.

## Phase 6 findings

The app and `make-routemap.py` made a routemap of the same seed (`3694299817356921908`, pack 2.9.3, Continents). The two
routemaps have equal chests, veins, structures, and pixels.

| Step | `make-routemap.py` | App, with a search at the same time |
|---|--:|--:|
| Structures | 72 s | 70 s |
| Overworld | 325 s | 336 s |
| Twilight Forest | 205 s | 228 s |
| Nether | 203 s | 204 s |
| Drawing | 69 s | 70 s |

The search ran during the Twilight Forest and Nether steps. The computer has a Ryzen 7 5800X.

- **Routemap tab:** a routemap of the typed seed has the files and pixels of the `make-routemap.py` routemap too. The app
  took 14.5 minutes without a search at the same time.
- **HTML file:** Chrome and Firefox open the file from the disk. A screenshot of the file in Chrome has the same pixels
  as a screenshot of the viewer of gtnh-seedlib on a web server.
- **Killed app on Linux:** the server of the routemap stops after `kill -9` of the app.
- **Windows 11 container:** the app made a routemap in 17 minutes from the release zip, in pack 2.9.2 on 4 cores.
- **Closed window on Windows:** the app and the server of the routemap exited in 3 s.
- **Stdin on Windows:** a child process hangs at the start when stdin is a pipe that another process is reading.
  `detachStdin()` in `nhseed/routemap_worker.py` replaces stdin before the first child process starts.

[^release-runs]: `spikes/phase5/`. The Linux search ran from the repository, and the launcher ran from the zip in
    the flatpak Prism. A search of 30 seeds in pack 2.9.3 has 1 match. The
    container had 14 GB of RAM and 4 cores.
[^linux-runs]: `spikes/phase0/launcher-test/run-linux.sh`. The results are in `spikes/phase0/results/linux-A` and
    `spikes/phase0/results/linux-B`. Both instances ran in the Prism folder of the user, and were removed after the
    test.
[^generator-order]: The code is in commit `1338293` of gtnh-determinism. The
    runs are in `~/.cache/gtnh-determinism/generator-order/runs`.
[^corpus-runs]: `tools/build_corpus.py` with the fix jar of gtnh-determinism commit `1338293`, and
    `spikes/phase3/check_corpus.py`. The runs are in `~/.cache/nhseed-phase3`.
[^chest-runs]: The seeds are the 29 corpus seeds that pass the smeltery, coven circle, and enchanting table limits, and 200
    other corpus seeds. `spikes/phase3/compare_chests.py` compares the chests. The searches are in
    `~/.cache/nhseed-phase3/data/searches`.
[^gate-runs]: `spikes/phase1/compare_kills.py` compares the runs. The runs are in `~/.cache/nhseed-phase1/runs`.
[^warm-runs]: `spikes/phase0/warm/run-warm.sh` and `spikes/phase0/warm/run-warm.bat`. `spikes/phase0/warm/compare.py`
    compares the reports. Results and logs are in `spikes/phase0/results/warm`. The container had 14 GB of
    RAM and 4 cores, the fix jar of release v0.17, and Temurin 21.0.13. The phase 1 runs are in
    `~/.cache/nhseed-phase1/runs`.
[^windows-runs]: `spikes/phase0/launcher-test/win-import.bat` and `spikes/phase0/launcher-test/win-launch.bat`. The
    output is in `spikes/phase0/results/windows-launch.txt`.
[^search-runs]: The search is in `~/.cache/nhseed-phase2/data/searches`. `spikes/phase2/compare_village_hunt.py` compares
    the matches, and `spikes/phase2/create_rejected_search.py` creates the search of rejected seeds. The probe jar was
    built from commit `e15361b` with the uncommitted `deepslateRedoCache` fix.
