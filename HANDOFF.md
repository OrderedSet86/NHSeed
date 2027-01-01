# Seed search app handoff

## State

- **Date:** 2026-12-31.
- **Repository:** NHseed (`~/Dropbox/OrderedSetCode/cloned-gtnh/NHseed`), pushed to `OrderedSet86/NHSeed` on GitHub. The
  user commits and pushes. Commit `4141496` has phase 0. Make a change in a worktree, and copy the change to the main
  checkout in the same turn. `.gitignore` excludes the logs and the raw reports of `spikes/phase0/results`, so the logs
  and reports are only on this computer.
- **Design:** `~/Dropbox/OrderedSetCode/meta/gtnh-seed-search-design.md` (the user's page, outside the repository).
- **Approved build plan:** [docs/build-plan.md](docs/build-plan.md), seven phases (0 to 6). A copy of the plan file of
  the planning session.
- **Phase 0 (checks):** done. Findings are in [docs/test-results.md](docs/test-results.md). Test scripts and logs are in
  `spikes/phase0/`.
- **Phase 1 (probe changes):** written, tested, and checked against each rule of `nar:gtnh`. Commit `e15361b` of
  gtnh-determinism has the changes. These files are new in `probe-build/src/main/java/com/gtnhspeedrun/worldgenprobe/`:
  `GateValues.java`, `Progress.java`, `ProgressFile.java`, `SaveFolders.java`, and `ConsoleExit.java`. `Prefilter.java`
  and `WorldgenProbe.java` have edits. The results are under "Phase 1 findings" in
  [docs/test-results.md](docs/test-results.md). `verify.py --since HEAD` has 10 findings, all in older comments and
  methods of `WorldgenProbe.java`.
- **Phase 2 (helper core):** written, and tested on Linux. The results are under "Phase 2 findings" in
  [docs/test-results.md](docs/test-results.md).
- **Phase 3 (conditions, results, and estimates):** written, and tested on Linux. The results are under "Phase 3
  findings" in [docs/test-results.md](docs/test-results.md). The full calibration sweeps wait for the public corpus (see
  "Open work").
- **Phases 4 and 5 (search page, launcher, and zips):** written. The user wanted a
  prototype release on 2026-12-30, before a public corpus. The tests are under "Release test" in
  [docs/test-results.md](docs/test-results.md). `~/.cache/nhseed-phase3/dist/` has the zips. The flatpak
  Prism of the user has the app as `GTNH-Seed-Search-0.1.0-linux`, and the pack as `GT_New_Horizons_2.9.3_Java_17-26`.
- **Phase 6 (routemaps):** written, and tested on Linux and Windows. `vendor/gtnh-seedlib` is
  shallow, at commit `0d125c1`. The checkout on this computer is sparse, with the files of
  `VENDOR_FILES` in `tools/build_release.py`. The user asked for a routemap that a player can open without Prism, so
  `routemap_page.py` puts the viewer and the routemap into one HTML file. The **Routemap** tab takes a seed that doesn't
  come from a search, and has a list of the finished routemaps. The results are under "Phase 6 findings" in
  [docs/test-results.md](docs/test-results.md).
- **Search page design:** the user approved the prototype in `design/search-page/` of the worktree
  `.claude/worktrees/search-page-design` (uncommitted). `design-note.md` there has the data of each view, and the parts
  that the page doesn't have yet. These questions are open:
  - a change of the server count during a search
  - Fira Sans in the zip. The page has the font of the system when Fira Sans isn't installed
- **gtnh-determinism:** the submodule is at release 0.18.0 (`c921e4d`). The release has the stable generator order and
  the reset of the Hodgepodge field. The user wants gtnh-determinism work in the session "gtnh-determinism: generator
  order and world leftovers", id `local_6594f115-84c4-4540-b810-97a3cf010e0e`. Send a request with `SendMessage`.
- **Running in the background:** NHseed doesn't have a running process. Another session can run servers, so check the
  free RAM and the CPU load before a search.

## Code of the helper

`nhseed search`, `nhseed resume`, `nhseed estimate`, and `nhseed page` start in `nhseed/__main__.py`:

| Module | Content |
|---|---|
| `scheduler.py` | The search loop. Start here |
| `server_plan.py` | The choice of the next server, from the waiting work and the free RAM |
| `workers.py` | A prefilter server with a batch, and a warm server with one seed at a time |
| `server_process.py` | One JVM: command line, stall check, and stop |
| `server_files.py` | The template server, and the copy for each worker and for a routemap |
| `search_folder.py` | The files of a search, and the reader of prefilter rows |
| `conditions.py` | The condition file and the presets |
| `measures.py` | The prefilter options of a condition, and the value of each filter for a row or a report |
| `closest.py` | The rejected seeds that are closest to a match, and the rejections of each filter |
| `one_miss.py` | The choice of the seeds for the **Allow 1 miss** button: seeds of a finished search that fail one filter |
| `ranking.py` | The limit check, and the sort key of a match |
| `corpus.py` | The values of a calibration sweep or a search with gates, and the check of the seeds against a condition |
| `odds.py` | The odds of a condition |
| `item_rates.py` | The counts of random seeds with an item in village and dungeon chests. `tools/check_item_lists.py` checks the odds of item lists |
| `world_sample.py` | The clay, veins, and chests of generated worlds, for the odds |
| `time_left.py` | The estimate of the time until the end of a search |
| `routemaps.py` | The routemap job: the wait for RAM, the child process, and the progress |
| `routemap_worker.py` | The child process that runs `make-routemap.py` |
| `routemap_page.py` | The HTML file of a routemap |
| `estimates.py` | Pass rate with interval, and the time per match |
| `result_text.py` | The text of the results and of the estimate |
| `determinism.py` | The calls into the scripts of the submodules |
| `vocabulary.py` | The types that the modules share |
| `search_setup.py` | The start of a search, for the command line and the page |
| `search_app.py` | The runs of the page, and the thread of the running search |
| `page_server.py` | The HTTP server of the page and the API |
| `web/` | The page. `catalogue.js` has an entry for each filter, and `icons.js` a model for each filter |

`launcher/src/nhseed/Launcher.java` is the main class of the app instance, and `tools/build_release.py` builds the zips.

## Open work, in order

1. **Public corpus, then the calibration sweeps.** The user will publish the rows of the sweeps as a public corpus.
   Finish the seed infrastructure before a sweep, and ask the user before the start. These parts are open:
   - `tools/build_corpus.py` deletes the rows of each batch after the batch. Keep the rows for the public corpus.
   - The corpora don't have the structure chests, and only 200 random seeds have the biome squares. In the 2.9.3
     calibration, a prefilter run with both takes about 3.6 s per seed on one server, so 20,000 seeds take about 7 hours on three servers.

   `nhseed/corpora/continents/` has the corpora of `RWG2_CONTINENTS` (see "Odds" in
   [docs/conditions.md](docs/conditions.md)), and `RWG` doesn't have a corpus. A sweep of 20,000 seeds with the measures of
   `random-2.9.2.npz` takes about 2.5 hours on three servers, and one sweep is for
   `RWG2_CONTINENTS` and one for `RWG`. The command continues the sweep after the first 3,000 seeds:

   ```bash
   uv run python tools/build_corpus.py --instance GT_New_Horizons_2.9.2_Java_17-26 --world-type RWG2_CONTINENTS --seeds 20000 --servers 3 --probe-jar ~/.cache/nhseed-phase3/jars/v0.18.0/worldgenprobe-0.18.0.jar --fix-jar ~/.cache/nhseed-phase3/jars/v0.18.0/gtnhdeterminism-0.18.0.jar --data-dir ~/.cache/nhseed-phase3/data
   ```

   Then run both modes of `spikes/phase3/check_corpus.py`, copy the new corpus over `random-2.9.2.npz`, and run
   `spikes/phase3/check_odds.py`.
2. **Check of chunks away from the spawn point.** The question is under "Chunks away from the spawn point" in
   [docs/test-results.md](docs/test-results.md). The report filters read at most 11 chunks around the spawn chunk, so
   the order doesn't change their values. `structure_chest_item` and the loot value read up to 60 chunks. A routemap has
   chunks farther away. Walk or teleport a client in a searched seed, and compare the chunks with the report. Ask the
   gtnh-determinism session, because the session has the client test tools.
3. **Mod lists of new packs.** `routemap-bootstrap.py` reads the mod lists on the master branch of DreamAssemblerXXL. When
   the format changes again, the script takes the lists of a pinned commit, and the first search of a newer pack stops
   with "no release manifest". A gtnh-determinism release with the new format, and a move of the submodule, fix this.
4. **First release.** The user pushes the commit with the submodule at release 0.18.0, and runs
   `.github/workflows/release.yml`. GitHub hasn't run the workflow yet.
5. **Village scan around the spawn point.** `Prefilter.java` scans for villages around the origin. When the scan is
   around the predicted spawn point, a smaller radius is enough, also for a spawn point far from the origin.
   `Prefilter.java` reads the villages before the first chunk generation, so the change isn't a move of the code.
6. **Client-only mods in gtnh-determinism.** `drop_client_only_mod()` of `make-routemap.py` doesn't match the error of
   Forge, `Caught exception from custommainmenu`, and `run_java()` skips the function because the crashed server exits
   with code 0. `nhseed/client_mods.py` covers the app. `routemap.py` of gtnh-determinism still fails with such a mod.
7. **Second world of a game session.** Until the player has fix jar 0.18.0, tell the player on the page
   to restart the game before the player creates the world. Notes:
   `~/.cache/nhseed-phase2/generator-order-notes.md`. Test tools: `~/.cache/gtnh-determinism/generator-order`.
8. **Tower filter.** Add the entrance of the dungeon to the `dungeons` entries of `Prefilter.java` first. The entries
   have the trigger chunk only.
9. **`stargate_rank.py` in gtnh-determinism skips valid seeds.** The script skips a row with `spawn_iters` 0. In the
   phase 2 search, 18 of 18 generated worlds of such rows have the spawn point at 0, 0.
10. **Licenses.** The user chose the LGPL 3.0 on 2026-12-31, because GT5-Unofficial, GTNHLib, and Hodgepodge have the LGPL
    3.0 and the user wants to upstream gtnh-determinism. NHseed has the license files. This part is open:
    - The license files of gtnh-seedlib and `routemap/vendor/LICENSE-leaflet.txt` are uncommitted in the main checkout of
      gtnh-seedlib.
11. **Heights in the `/tp` list outside the generated chunks.** `measures.addHeights()` takes the height of a village
    building, a village chest, or a biome square from the report. The reports of searches with the default radius have a
    height for each of 64 smelteries within 200 blocks of the spawn point, and for 27 of 53 smelteries at 200 to 250
    blocks. A place without a height has the height 200 and the text `(fly down)`.
12. **Keep awake in the flatpak:** the sandbox of the flatpak Prism doesn't have `systemd-inhibit`, so
    `host.keepingAwake()` logs `sleep.allowed` and the computer can sleep during a search. The sandbox can call the
    `org.freedesktop.portal.Inhibit` portal over D-Bus. The lock ends when the D-Bus connection closes.
13. **Parts after the prototype release** in [docs/build-plan.md](docs/build-plan.md).

## Decisions already made (don't reopen)

- **NHseed is a separate repository.** gtnh-determinism and gtnh-seedlib are git submodules in `vendor/`. The user
  will later move the seed search and routemap code from gtnh-determinism into NHseed. That move isn't part of the plan.
- **The helper stays in Python.** The user chose Python over a Java helper. In step 0.5, the bundled `pythonw.exe`
  started on Windows without a SmartScreen prompt.
- **Search data:** `~/.cache/nhseed` has the servers and the searches, below `servers/` and `searches/`. `--data-dir`
  sets another folder. The launcher passes `%LOCALAPPDATA%\nhseed` on Windows and `$XDG_DATA_HOME/nhseed` on Linux. The
  searches stay when the player replaces the app instance.
- **`stargate` is `meowgate` with the enchanting table within 500 blocks.** The user gave the conditions, and
  `stargate_rank.py` has only three of the conditions. The Twilight Forest portal within 60 chunks is left out: from
  pack 2.9.1 on, a portal doesn't generate within 3,500 blocks of the origin (results of 2026-12-17 in the
  gtnh-determinism worktree `tf-portal-worldgen-spawn-09237f`).
- **`biome_pair` measures one touching pair.** `multi-criteria.py` has separate limits for the largest squares and for
  the gap of the pair, so a pair farther than the limit can pass `multi-criteria.py`.
- **Filters take a list of village pieces.** Pack 2.9.2 has a blacksmith per biome, and `House2` doesn't generate.
- **Launcher kind:** a Prism instance with a custom component whose `mainClass` is the launcher class. The instance
  doesn't have a `net.minecraft` component (zip A of phase 0). The instance doesn't download files, and Prism doesn't
  pass an account token to the launcher.
- **Calibration corpus:** a new prefilter sweep in measure mode, in place of the existing 650,000-seed sweep, because
  613,272 killed rows of that sweep don't have a measured value.
- **Windows search backend:** warm search. Two runs of the phase 1 probe finished 10 of 10 seeds.
- **`prefilter-sweep.sh`** stays unchanged. Each shard is a child process, so an exported `PREFILTER_GATE_*` variable
  reaches the shard without an explicit line.

## Retracted

- **"Close the region files after each seed" as the Windows fix** (the design's fallback). `teardownAllWorlds()`
  already closes region files through `WorldServer.flush()`. The file that blocks the delete is the compass file that
  AE2 maps into memory (`World/AE2/compass/*.dat`).
- **Offline account for Prism launch tests.** Prism 11.1.0 and 12.0.0 launch an instance only when the Prism folder
  has a Microsoft account. When the folder has only an offline account, the launch stops at a "No Accounts"
  dialog.

## Lessons that cost time

- **A Prism launch test runs in the user's Prism folder.** The flatpak Prism reads only
  `~/.var/app/org.prismlauncher.PrismLauncher/data`. The user allowed the phase 0 test to copy test instances into
  `.../data/PrismLauncher/instances`, launch the instances with `--launch <id>` under headless gamescope, and remove
  the instances.
  `spikes/phase0/launcher-test/run-linux.sh` does the launch and the screenshots.
- **In headless gamescope, the root window stays empty.** Capture a window by id: `DISPLAY=:N import -window <id>
  out.png`, with the id from `xwininfo -root -tree`.
- **The Windows container rewrites its Samba config at each start.** Run `spikes/phase0/winvm-smb-fix.sh` after each
  start. When the leases are on, Windows caches the listing of `Z:` under an SMB lease and doesn't see a new `run.bat`.
- **The command loop of the Windows container.** A loop in the VM runs `Z:\run.bat` every 10 seconds and writes
  `Z:\run.log` and then `Z:\run.done`. The startup loop (`C:\OEM\loop.bat`) starts at logon. Run exactly one loop:
  two loops both run a `run.bat`. After a start of the container:
  1. Run `spikes/phase0/winvm-smb-fix.sh`.
  2. Open the viewer at `http://127.0.0.1:8006/`, and close the command window of the startup loop when the window is
     empty. The startup loop hangs when `Z:` isn't mapped.
  3. Open the `Shared` folder on the desktop, and double-click `nhloop.bat`. `nhloop.bat` maps `Z:` and runs each script
     with stdin from `nul`.
  4. Put a `run.bat` in `~/.local/share/narrative/winvm/shared/`. The loop writes `run.done` at the end of the script.
- **A GUI program started from `run.bat` keeps `Z:\run.log` open.** Prism started with `start ""` inherited the output
  handle, and each later `run.bat` failed to open the log, so cmd skipped the script. Start a GUI program with its
  output redirected (`start "" prog > nul 2>&1`), or close the program before the next script.
- **The noVNC viewer passes letters, Enter, and mouse clicks.** The viewer drops typed punctuation and shifted keys.
  Drive the VM with scripts in the shared folder and with mouse clicks.
- **The MSVC build of portable Prism doesn't start without the Visual C++ runtime.** The container doesn't have
  the runtime. Use
  `PrismLauncher-Windows-MinGW-w64-Portable-12.0.0.zip`.
- **Defender quarantined `gtnhextlib-1.0.4.jar`** as `Trojan:Win32/Egairtigado!rfn` in an earlier routemap check in this
  VM (`~/.cache/gtnh-routemap/windows-verification/threats.txt`). Defender didn't detect a file of the 2.9.2 server of
  phase 0.

- **Opening a `SearchFolder` is safe during a search.** Only `Scheduler` calls `deleteUnfinishedReports()`.
- **A docstring with only indented lines gets flattened.** `ruff format` strips the indent, and the re-wrap of
  `verify.py` joins the lines of a table. Keep one line of the docstring body at column 0.
- **A child process on Windows hangs on a shared stdin pipe.** The start of the child process waits for a pending read of
  the pipe in another process. Give each child process a separate stdin, such as `subprocess.DEVNULL`.
- **Two tools that start at the same time can use the same port.** `free_port()` tests a port long before the server
  binds the port. Start the second tool after the boot of the servers of the first tool.
- **Hooks block a hand run of mypy, and `verify.py` with a pipe or a redirect.** A blocked command doesn't run at all,
  so files that the same command writes don't exist.
- **Worktree setup for `nhseed`:** copy the changed and new files of the main checkout into the worktree, and copy
  these folders too. Then run `uv sync`. Don't run `git submodule add` in the worktree again:
  - `vendor/gtnh-determinism/scripts`, `vendor/gtnh-determinism/seedsearch`, `vendor/gtnh-determinism/LICENSE.md`, and
    `vendor/gtnh-determinism/results/2026-08-30-chest-loot-radius60`
  - `vendor/gtnh-seedlib`
- **Text that the user calls Claudish** goes into the inbox of narrative-python first (global `CLAUDE.md`). The output
  of the gtnh-determinism scripts goes to `servers/template.log`, because the scripts print text about routemaps.

## Environment

- **Page from the repository:** `uv run nhseed page --probe-jar ~/.cache/nhseed-phase3/jars/v0.18.0/worldgenprobe-0.18.0.jar
  --fix-jar ~/.cache/nhseed-phase3/jars/v0.18.0/gtnhdeterminism-0.18.0.jar --prism-dir ~/.cache/nhseed-phase3/prism-test
  --data-dir ~/.cache/nhseed-phase3/page-data` prints the address. `prism-test` has a copy of the 2.9.2 instance with
  the new fix jar.
- **Icon:** `~/.cache/nhseed-phase3/logo/lens.py` renders the magnifying glass around a part of the painting. The user
  doesn't want clip art or vector art, and wants lush detail, nature, and bright colours.
- **Online launch test:** run `spikes/phase5/prism-online-linux.sh ZIP JAVA OUT` on each new Linux zip. The other tests
  start the launcher in offline mode or without Prism.
- **Release tests:** `spikes/phase5/run-launcher-linux.sh`, and the `.ps1` scripts for the Windows container. Copy the
  scripts to `Z:\nhseed\`, and call the scripts from `run.bat`. `setup.ps1` extracts `instance.zip` (the test instance)
  and the Windows zip into portable Prism.
- **Python checks:** `uv run pytest`, and `python3
  ~/.claude/plugins/cache/narrative/nar/44823726765c/skills/python/verify.py nhseed tests tools
  spikes/phase2 spikes/phase3 README.md HANDOFF.md` from the repository root after `uv sync`.
- **Tests of the scheduler:** `tests/stub_java.py` stands in for the JVM of the server. The tests run on Linux and macOS
  only.
- **Phase 2 search:** `~/.cache/nhseed-phase2/` has the probe jar (`worldgenprobe-0.17-redo.jar`), the run logs, and the
  data folder `data/`. Pass `--data-dir ~/.cache/nhseed-phase2/data` to continue a search of that folder.
- **Phase 3 data:** `~/.cache/nhseed-phase3/` has the probe jar and the new fix jar (`jars/`), the sweep
  (`data/sweeps/`), the gate runs (`gates/`), the searches (`data/searches/`), and the rows of the published 2.9.3
  search (`published-293/`). `data/servers/template` has the new fix jar in place of the jar of the instance.
- **Phase 0 test launcher:** `python3 spikes/phase0/launcher-test/build.py --out DIR [--python-zip
  python-embed.zip]` builds the jar and test zips A, B, and C with `javac` 9 or later.
- **Assembled 2.9.2 server (Linux):** `~/.cache/nhseed-phase0/server-2.9.2`, built with
  `gtnh-determinism/scripts/routemap-bootstrap.py assemble GT_New_Horizons_2.9.2_Java_17-26 --dest ...`, with
  `worldgenprobe-0.17.jar` added to `mods/`. Level type `RWG2_CONTINENTS`.
- **Linux warm batch:** `spikes/phase0/warm/run-warm.sh <server> <java> <seed file> <out dir>`, with Java
  `~/.var/app/org.prismlauncher.PrismLauncher/data/PrismLauncher/java/eclipse_temurin_jre21.0.11+10/bin/java`. The
  10 seeds are in `spikes/phase0/results/warm/seeds.txt`. A boot takes about 90 s, and the batch about 2.5 min.
- **Windows container:** `narrative-winvm` (dockurr/windows, Windows 11, `RAM_SIZE=14G`, `CPU_CORES=4`). The shared
  folder is `~/.local/share/narrative/winvm/shared` on the host and `Z:` in Windows. `C:\nhseed\` in the VM has the
  JRE (`C:\nhseed\jre\jdk-21.0.13.1+2-jre`), the server copy, portable Prism, and the imported test instance.
  `spikes/phase0/warm/run-warm.bat` runs the Windows warm batch. The script copies the server from
  `Z:\nhseed\server-2.9.2` to `C:\` first, because `Z:` is a network share.
- **Phase 1 tests:** `~/.cache/nhseed-phase1/` has the test servers (`servers/`), the probe jars (`jars/`), the runs
  (`runs/`), the prefilter runner `run-one.sh`, and the daemon test `daemon-test.py`. Don't edit `run-one.sh` during a
  run, because bash reads a script while the script runs. `spikes/phase1/compare_kills.py` compares prefilter runs.
- **Build of the probe:** `scripts/build-jar.sh probe` in gtnh-determinism, about 1 min.
- **Prism logs of phase 0:** `~/.cache/nhseed-phase0/private-logs/`. The logs have the account name and the instance
  list of the user, so never copy the logs into the repository.
- **Downloads kept from phase 0:** `~/.cache/nhseed-phase0/` (896 MB) has the v0.17 jars, the Windows Temurin 21 JRE,
  portable Prism 12.0.0, the embeddable Python from `GTNH-Routemap-windows.zip`, and the test zips.
