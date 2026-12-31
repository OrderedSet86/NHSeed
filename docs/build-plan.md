# Seed search app build plan

## Context

[gtnh-seed-search-design.md](~/Dropbox/OrderedSetCode/meta/gtnh-seed-search-design.md) has the design of a
seed search app that GTNH speedrunners import into Prism Launcher. A player builds a seed condition on a page in the
browser, and the app runs the search on the player's computer with headless GTNH servers. The player then picks seeds
from a ranked table and makes a routemap. The searches run from Linux shell scripts in gtnh-determinism, so only the
author can run them. This plan builds the app in a new repository in NHseed, and makes the probe changes of the design
in gtnh-determinism.

## Summary

- **Recommendation:** build the app in seven phases. Phase 0 checks the two unverified points of the design. The
  launcher kind and the default search backend on Windows depend on the results of phase 0, so the later phases start
  after phase 0.
- **Status:** plan. Phase 0 runs in the Windows container `narrative-winvm` after a RAM increase (step 0.3).
- **Next step:** phase 0.

## Repositories

| Repository | Changes |
|---|---|
| NHseed (new git repository) | Launcher, Python helper, search page, instance zip, release workflow |
| gtnh-determinism, on a new branch | Probe changes of phase 1. The app uses the probe jar of a tagged release |

NHseed has gtnh-determinism as a git submodule at `vendor/gtnh-determinism`, and the submodule is pinned to a tagged
commit. One module, `nhseed/determinism.py`, loads the scripts with a hyphen in the name (`routemap-bootstrap.py`,
`make-routemap.py`) with `importlib`, so the rest of the helper imports normal names. gtnh-seedlib is a second
submodule at `vendor/gtnh-seedlib`. The helper uses `build_world_bundle.py` and the routemap viewer from gtnh-seedlib.

A later change, outside this plan, moves the seed search and routemap code from gtnh-determinism into NHseed. Then
the helper imports that code directly, and `nhseed/determinism.py` and the submodules go away.

## Working copies and style

- NHseed gets `git init` and the two submodules. Phase work runs in a worktree of NHseed, and probe work in a
  worktree of gtnh-determinism made with `git worktree add`. Code moves to each main checkout as uncommitted changes
  when the user asks.
- Python follows `nar:python` (ruff, pylint, mypy, pytest under uv), the probe changes follow `nar:gtnh`, and the page
  and launcher follow `nar:repo` with the `verify.py` of `nar:core`.

## Phases

| Phase | Result | Starts after |
|---|---|---|
| 0. Checks | Launcher kind, and warm or cold search by default on Windows | Plan approval |
| 1. Probe changes | Probe release with stdin exit, gate values, progress files | Phase 0 |
| 2. Helper core | `nhseed` command that runs a prefilter and warm search from a condition file on Linux and Windows | Phase 1 |
| 3. Conditions and estimates | Condition model, presets, ranking with near misses, corpus estimates | Phase 2 |
| 4. Search page | Page over the helper's HTTP API | Phase 3 |
| 5. Launcher and instance zip | One zip for Windows and one for Linux that Prism imports | Phases 0 and 4 |
| 6. Routemaps | **Make routemap** button on a result row | Phase 4 |

These parts of the design stay out of the seven phases: CRIU restores on Linux, tests on macOS, the meteor screen,
and the paired sweep on two fix-jar versions.

Phase 1 and phase 2 can run in parallel in two sessions after phase 0, because phase 2 starts with the probe of release
v0.17, and the two phases don't share files.

### Phase 0: checks

0.1 **Prism custom main class, on Linux.** Build a test launcher jar: a Java 8 class with `main()` that opens a
Swing window and writes a marker file in the instance folder. Make two test instance zips:

- A: a custom component in `patches/` with `mainClass` and the jar as a local library, and no `net.minecraft`
  component.
- B: `net.minecraft` 1.7.10, and a custom component with `mainClass` set to the launcher class.

Import each zip into the flatpak Prism 11.1.0 (`flatpak run org.prismlauncher.PrismLauncher --import <zip>`), and
start each with `--launch <instance>` under headless gamescope. Pass: the marker file exists, and the window opens in a
screenshot. In the same test, check three steps from inside the flatpak sandbox: a child process from the instance
folder starts, a request from the host to a server on `127.0.0.1` gets a reply, and `Desktop.browse()` opens a URL.

0.2 **Prism custom main class, on Windows.** Repeat 0.1 in the Windows container with portable Prism for Windows. The
container doesn't have a Microsoft account, so the test uses an offline account entry in the portable Prism's
`accounts.json`.

0.3 **Windows container RAM.** `narrative-winvm` has `RAM_SIZE=8G` and `CPU_CORES=4`. A warm server uses a 6 GB
heap, and Windows 11 uses about 3 GB. Recreate the container with `RAM_SIZE=14G` and the same three bind mounts. The
host has 60 GB of RAM, and 47 GB was available when I checked.

0.4 **Warm search on Windows.** Assemble a 2.9.2 server on Linux with `routemap-bootstrap.py assemble`, copy the
server and a Windows Temurin 21 JRE to `C:\` in the container through the shared folder, and run a warm batch of 10
seeds at radius 8 with the probe of release v0.17 (`-Dprobe.seeds`, `-Dprobe.search=true`). Run the same 10
seeds warm on Linux. Pass:

- each seed has a report, and `teardownAllWorlds()` deletes the save folder after each seed without an exception
- the chunk hashes of each report match the Linux report of the same seed

`teardownAllWorlds()` already closes region files: `WorldServer.flush()` calls `AnvilSaveHandler.flush()`, and
`AnvilSaveHandler.flush()` calls `RegionFileCache.clearRegionFileReferences()`. If the batch fails, add an explicit
call in phase 1, and run the check again. If the batch still fails, the helper runs cold search by default on
Windows.

0.5 **SmartScreen and the bundled Python.** In the Windows container, download a test instance zip with Edge, so the
zip gets the mark of a browser download. Import the zip into Prism, and click Play. The test launcher starts the
embeddable `pythonw.exe` from the instance folder with `ProcessBuilder`, and `pythonw.exe` writes a marker file.
Pass: the marker file exists, and a screenshot of the desktop (through the container's viewer on port 8006) doesn't
have a SmartScreen or Defender prompt. If the check fails, the helper becomes a Java program, and the plan gets a phase
for the port.

The container's host script runs a `run.bat` from the shared folder (`Z:`) every 10 seconds. The server runs from
`C:\`, because `Z:` is a network share.

Phase 0 ends with a short findings section in the NHseed README: the launcher kind (A, B, or a bare Forge
instance), the default search backend on Windows, and the result of the SmartScreen check.

### Phase 1: probe changes (gtnh-determinism)

| Change | Place | Detail |
|---|---|---|
| Exit when stdin closes | Mixin on the console thread of `DedicatedServer` | Opt-in with `-Dprobe.exitOnStdinEof=true`. The scripts start the server with `< /dev/null`, so the scripts don't change. Vanilla's console thread already reads stdin to end of input. A second reader would compete with the console thread |
| Measured value of each gate | `Prefilter.evaluate()` | A `value` field on each kill row. The `mineshafttrig`, `village`, `villagepiece`, `enchant`, and `tower` loops stop at the first hit, and need to keep the nearest hit |
| Measure mode | `Prefilter.evaluate()` | `-Dprobe.prefilter.measure=true` runs each gate of the run, writes the value of each gate on the row, and doesn't kill a seed. Phase 3 builds the corpus from measure-mode sweeps |
| Prefilter progress and flush | `Prefilter.run()` | Flush the JSONL writer every 500 seeds, so the rows of finished seeds stay on disk after a crash. Write the count of checked seeds to `-Dprobe.progress=<file>` about once per second |
| Warm chunk progress | Chunk walk in `WorldgenProbe` | A timer thread writes the count of generated chunks to the progress file about once per second. The daemon takes a `progress` job key |
| Save folder on Windows | `teardownAllWorlds()` | AE2 maps the compass file of `World/`, so Windows can't delete the folder. When a delete fails, set a new save folder on the server, and delete the undeleted folder at a later seed. Then run step 0.4 again |

`prefilter-sweep.sh` stays unchanged. Each shard is a child process, so an exported `PREFILTER_GATE_*` variable reaches
the shard without an explicit line. Phase 1 starts from a
copy of the user's uncommitted changes (the tower gate and `dungeon.fill`) in a separate worktree.

### Phase 2: helper core

The helper is a Python 3.12 package `nhseed` in NHseed, run with uv in development. Phase 2 has a command-line
interface, so the scheduler can be tested before the page exists:

```bash
uv run nhseed search --instance "GT_New_Horizons_2.9.2_Java_17-26" --condition conditions/blacksmith-300.json --seeds 2000
```

- **Server assembly:** the helper calls `routemap-bootstrap.assemble()` and `find_jre()` through
  `nhseed/determinism.py`. The helper copies the probe jar and fix jar into the assembled server with
  `make-routemap.deploy_jars()`.
- **Workers:** a prefilter worker starts one server for each batch of seeds (`-Dprobe.prefilter=@batch.txt`). A warm
  worker starts one server in daemon mode (`-Dprobe.daemon=<control folder>`), and the helper writes jobs to
  `queue/` and reads `done/` and `failed/`, as `probe-queue.sh` does. Each server starts with stdin from a pipe and
  `-Dprobe.exitOnStdinEof=true`.
- **Scheduler:** the scheduler has the RAM gate of `criu-pool.sh` (start a server when available RAM is above the
  reserve plus the server's measured RSS) and the CPU-core limit. The scheduler reads RAM and CPU with `psutil` on
  all three OSes. Servers run at low priority. Sleep is
  blocked with `SetThreadExecutionState`, `caffeinate`, or `systemd-inhibit`.
- **Job folder and resume:** each search has a job folder under the data folder of the app. The job folder has the
  condition, the seed list, the prefilter JSONL of each batch, and the warm report of each seed. A restart reads the
  folder and continues with the seeds that don't have a result.

### Phase 3: conditions, results, and estimates

gtnh-determinism doesn't have a shared condition model. `multi-criteria.py`, `stargate_rank.py`, and
`village-hunt.py` each hard-code their criteria, and `searchlib.py filter` runs `eval` on a Python expression.
The model goes in `nhseed/conditions.py`, and calls the parsing code of the scripts:

- **Condition:** a frozen dataclass with a list of filters. Each filter has a stage (prefilter or full generation),
  a measure (such as the distance from spawn to the nearest village with a blacksmith), a limit, and a mode (hard, or
  soft with a band). A condition is saved as JSON in the job folder, and a preset is a condition file in
  `nhseed/presets/`.
- **Prefilter filters:** each maps to a `-Dprobe.prefilter.gate.*` property. For a soft limit, the helper sets the gate
  at the outer edge of the band, so near misses survive the prefilter. The helper measures the value of a surviving row
  from the row's fields with `findNearestBuiltPiece()` and `listBuiltCovenCells()` of `seedsearch/prefilter_sites.py`,
  and reads the value of a killed row from the phase 1 `value` field.
- **Chest filters:** a second prefilter run with `-Dprobe.prefilter.chests=true` predicts the chests of villages and
  Roguelike dungeons up to 60 chunks from the spawn chunk. The run is about 10 times slower per seed than the first run,
  so only seeds that pass the first run get a second run.
- **Full-generation filters:** each is a predicate over the warm report. The helper reads clay and chests with
  `searchlib.SeedReport`. Loot value uses `score_seed()` of `loot-score.py`. The reports of pack 2.9.2 don't have an ore
  census, so the ore vein filter reads the vein list `seed-<seed>.json.veincache.json` beside the report.
- **Ranking:** by the count of missed limits, then by the loot value when the condition has `rank_by_loot`, then by the
  sum of overshoots, then by the sum of the ratios to the limits. An overshoot is relative to the limit, because blocks
  and counts don't have a common unit. Each near miss has the value and the limit, such as "237 blocks (limit 200)".

**Corpus.** In the 650,000-seed sweep, 613,272 killed rows have the gate name and don't have a measured value. A pass
rate from the sweep exists only for a condition with the sweep's gates at the sweep's limits or stricter. I recommend a
calibration sweep in place of the existing sweeps:

- Phase 1 adds `-Dprobe.prefilter.measure=true`. The prefilter runs each gate of the run, writes the value of each
  gate, and doesn't kill a seed.
- A calibration sweep of 20,000 random seeds runs for each pack version and level type: 2.9.2 `rwg`, and 2.9.2
  `RWG2_CONTINENTS`. gtnh-seedlib doesn't have a tarball for 2.9.2, so an estimate has the text "not enough data" for a
  full-generation filter.
- `tools/build_corpus.py` runs the sweep, and stores the values in one `.npz` file with a column for each measure. numpy
  ships in the zip for the routemap renderer.

`nhseed/estimates.py` computes the pass rate with a 95% Wilson interval, the rule of three for zero passes, and
the expected time per match from the formula of the design. Each search stores the prefilter and warm time per seed in
`speed.json`, and the estimate reads the times of the latest search.

### Phase 4: search page

A page in plain JavaScript in `nhseed/web/`, without a build step. The helper serves the files and a JSON API with
`ThreadingHTTPServer`, and `app.js` requests the state of the search once per second. The server listens on
`127.0.0.1` at port 48620, or at a random port when another program has the port. The server takes a random token in the
URL, and rejects a request with a `Host` header other than `127.0.0.1:<port>`.

The page has these views, in the order of the design's user flow:

1. instance picker
2. condition builder, with the estimate beside each filter
3. search settings (seed count, RAM reserve, servers, keep awake)
4. progress bars and the ranked results table, with near misses below the seeds inside each limit
5. Resume button for a search in the job folder

These parts come after the prototype release: a time budget, a queue of runs, the removal of a run, shopping lists, and
filters for meteors, cliffs, and AND/OR.

### Phase 5: launcher and instance zip

- **Launcher:** a Java class compiled with `--release 8`, because Prism runs a 1.7.10 instance on Java 8. The launcher
  opens the status window, starts the bundled Python with the helper, reads the page URL from the helper's stdout, and
  opens the browser. Closing the window closes the helper's stdin, and the helper stops the servers.
- **Python:** python.org's embeddable build for Windows (the Python of the routemap zip of `build-routemap-zip.py`), and
  a python-build-standalone build for Linux. Each zip has the Python of one OS.
- **Release:** `tools/build_release.py` builds the launcher, both zips, and a SHA-256 checksum file. A GitHub Actions
  workflow can run the script later.

### Phase 6: routemaps

When the player clicks **Make routemap**, the helper adds a routemap job to the scheduler's queue. The job runs
`make-routemap.py` with the assembled server. The job starts when available RAM is above the reserve and the free-disk
check of `routemap.py` (`NEED_RAM_GB`, `NEED_DISK_GB`) passes. When the job finishes, the page has a link to the routemap.
The routemap is one HTML file, so a player can open the routemap without the app.

## Search run under the app

```mermaid
flowchart LR
    page["Search page"] -->|"condition and settings"| helper["Python helper"]
    helper -->|"seed batch file"| pre["Prefilter server"]
    pre -->|"JSONL row per seed"| helper
    helper -->|"job file in queue/ for each surviving seed"| warm["Warm server (daemon mode)"]
    warm -->|"report in done/"| helper
    pre -.->|"progress file"| helper
    warm -.->|"progress file"| helper
    helper -->|"progress and results"| page
```

Solid arrow: a file or message that starts work. Dashed arrow: a progress file that the helper reads.

## Verification

| Phase | Check |
|---|---|
| 0 | Steps 0.1 to 0.5, with screenshots and the report comparison |
| 1 | A prefilter run of 2,000 seeds from the 650,000-seed sweep matches the kill gate of each seed in the sweep, and has a `value` on each kill row. A warm daemon run writes a progress file. Closing the stdin pipe stops the server |
| 2 | `uv run pytest` for the scheduler, job folder, and condition-to-property mapping. The survivors of a Linux search of 2,000 seeds with a blacksmith-village condition match the output of `seedsearch/village-hunt.py` on the same seeds. Killing the helper stops each server. A restart resumes the search |
| 3 | For 5 presets, the pass rate on one half of the calibration sweep falls inside the Wilson interval from the other half. The measure-mode value of each gate on 2,000 seeds matches the kill decision of a normal prefilter run on the same seeds |
| 4 | The page in the built-in browser: a full search from the instance picker to the results table. A request without the token, and a request with a wrong `Host` header, get 403 |
| 5 | Import the zip into the flatpak Prism and the Windows container's Prism, click Play, and run a 200-seed search. A console window doesn't open on Windows |
| 6 | A routemap from the page for one seed matches `make-routemap.py` run by hand on the same seed |

Each run longer than a few minutes runs with `/scoped-run`. Runs stay under 70% CPU and leave 10 GB of RAM free.

## Weaknesses

| Risk | Evidence |
|---|---|
| The Windows checks run in a VM with 4 cores | The timings of warm search on Windows from the container don't match a player's computer. Phase 0 checks correctness only |
| macOS isn't tested | There isn't a Mac. `available_ram_gb()` in `routemap.py` returns total RAM on macOS, so the helper uses `psutil` in place of `available_ram_gb()` |
| SmartScreen or Defender may block the bundled `pythonw.exe` | Untested. A file from Prism's extraction of a downloaded zip may have the mark of a browser download. The launcher starts `pythonw.exe` with `ProcessBuilder`. The embeddable `python.exe` has the signature of the Python Software Foundation. Step 0.5 checks the start on Windows |
| The app depends on the release of gtnh-determinism | A change to the probe's flags or report format breaks the helper. The submodule pin and the probe version in the zip keep the two in step |
| The helper copies about 550 MB of the pack for each pack version | `routemap-bootstrap.assemble()` copies mods with `shutil.copy2` without hardlinks |
| The calibration sweep's run time is unknown | The prefilter checks about 11 seeds per second with the terrain and dungeon modules. Measure mode runs each gate on each seed, so a sweep of 20,000 seeds takes longer than the 30 minutes at that rate. Phase 1 measures the rate |
| A gate value in measure mode can differ from the value in a normal run | A normal run skips the later gates of a killed seed. A later gate that reads state from an earlier gate gets the same state in both modes only if the earlier gate always runs. The phase 3 check runs both modes on the same seeds |

## Alternatives

| Alternative | Replaces | Gain | Loss |
|---|---|---|---|
| App code inside gtnh-determinism in `app/` | NHseed repository with submodules | One release builds the jars and the zip. The helper imports `seedsearch` directly | The seed search and routemap code moves out of gtnh-determinism into NHseed later, so the app code would move twice. The app's page build and Python runtime add a second release kind to `release.yml` |
| Java helper without Python | Python helper and the bundled Python runtimes | The zip doesn't have a Python runtime, and the probe, launcher, and helper share one language | The helper reuses about 5,300 lines of Python, such as `routemap-bootstrap.py` (831 lines), `build_world_bundle.py` (1,240 lines), and the numpy renderer `worldrender.py` (826 lines). A port splits that code from the Python research scripts that move into NHseed later |
| Corpus from the existing sweeps (the design's corpus) | Calibration sweeps in measure mode | The helper has estimates before a new sweep runs | 613,272 of the 650,000 rows don't have a measured value. A condition with a village limit above the sweep's limit doesn't get an estimate |
| Port the shell scripts to Python in gtnh-determinism first | Workers and scheduler in `nhseed` | The author's sweeps run on the new code too | The app doesn't use the Linux-only parts of the sweeps (cgroups, CRIU, `cp -al`), and phase 2 grows by the code of those parts |
