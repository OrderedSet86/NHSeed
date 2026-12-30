# Seed search app handoff

## State

- **Date:** 2026-12-20.
- **Repository:** NHseed (`~/Dropbox/OrderedSetCode/cloned-gtnh/NHseed`), a new git repository without commits. The
  main checkout is empty and is on the unborn branch `main`. All work is uncommitted in the worktree
  `NHseed/.claude/worktrees/phase0`. The worktree is on the unborn branch `phase0`. The user hasn't asked to move the work into the
  main checkout.
- **Design:** `~/Dropbox/OrderedSetCode/meta/gtnh-seed-search-design.md` (the user's page, outside the repository).
- **Approved build plan:** [docs/build-plan.md](docs/build-plan.md), seven phases (0 to 6). A copy of the plan file of
  the planning session.
- **Phase 0 (checks):** done. Findings are in [README.md](README.md). Test scripts and logs are in `spikes/phase0/`.
- **Running in the background:** nothing. The Windows container `narrative-winvm` stops with the machine.

## Open work, in order

1. **Phase 1: probe changes in gtnh-determinism.** The changes are in the phase 1 table of
   [docs/build-plan.md](docs/build-plan.md): stdin exit, measured value of each prefilter gate, measure mode, progress
   files, and the Windows save-folder fix (item 2). Work in a worktree of gtnh-determinism (`git worktree add`). Follow
   `nar:gtnh` for the Java and `nar:python` for scripts.
   - **Start condition:** the plan starts phase 1 from a commit of the user's uncommitted work in gtnh-determinism
     (HEAD `dffa99e`): the tower gate and `dungeon.fill` in `probe-build/.../Prefilter.java` and `scripts/prefilter.sh`,
     and edits in `ChestFillContext.java`, `multi-criteria.py`, `stargate_rank.py`, and the new
     `seedsearch/prefilter_sites.py`. Ask the user how to handle this work before phase 1 touches `Prefilter.java`.
     Never commit for the user.
   - **Acceptance:** the phase 1 row of the verification table in the plan.
2. **Windows save-folder fix (part of phase 1), then step 0.4 again.** Warm search on Windows stops at
   `teardownAllWorlds()` (`probe-build/.../WorldgenProbe.java`, about line 1122) with `could not delete ...\World`.
   After the JVM exits, `World/` still has `AE2/settings.cfg`, `AE2/compass/0_-1024_-1024.dat`,
   `serverutilities/universe.dat`, and `nicknames.json`. Mods keep these files open, and Windows can't delete an open
   file. Region files aren't the cause. Choose between a new save folder for each seed (with a delete of earlier
   folders after the batch) and a call that closes the files of AE2 and ServerUtilities. Then rerun the Windows warm
   batch (environment below), and compare with `spikes/phase0/warm/compare.py`.
   - **Acceptance:** 10 of 10 seeds with reports on Windows, each chunk the same as Linux.
3. **Unexplained search-data difference.** In seed -1, chunk (-6, 5), the search data counts 847 gravel on Linux and
   819 on Windows. Each difference is at Y 1 to 4. The block hash of the chunk is the same on the two systems. Check whether the search scan of
   `WorldgenProbe` reads a chunk before the population of a neighbour chunk finishes. The full-generation filters of
   phase 3 read the search data.
4. **Phases 2 to 6** follow the plan. Phase 2 can start in parallel with phase 1 and use the probe of release v0.17.

## Decisions already made (don't reopen)

- **NHseed is a separate repository.** gtnh-determinism and gtnh-seedlib are git submodules in `vendor/`. The user
  will later move the seed search and routemap code from gtnh-determinism into NHseed. That move isn't part of the plan.
- **The helper stays in Python.** The user chose Python over a Java helper. In step 0.5, the bundled `pythonw.exe`
  started on Windows without a SmartScreen prompt.
- **Launcher kind:** a Prism instance with a custom component whose `mainClass` is the launcher class. The instance
  doesn't have a `net.minecraft` component (zip A of phase 0). The instance doesn't download files, and Prism doesn't pass an account
  token to the launcher.
- **Calibration corpus:** a new prefilter sweep in measure mode, in place of the existing 650,000-seed sweep, because
  613,272 killed rows of that sweep don't have a measured value.
- **Windows search backend:** cold search, until the Windows warm check passes.

## Retracted

- **"Close the region files after each seed" as the Windows fix** (the design's fallback). `teardownAllWorlds()`
  already closes region files through `WorldServer.flush()`. The files that block the delete belong to AE2 and
  ServerUtilities (step 0.4, one run of 10 seeds on 2.9.2, which stopped after 2 seeds).
- **Offline account for Prism launch tests.** Prism 11.1.0 and 12.0.0 launch an instance only when the Prism folder
  has a Microsoft account. When the folder has only an offline account, the launch stops at a "No Accounts"
  dialog.

## Lessons that cost time

- **A Prism launch test runs in the user's Prism folder.** The flatpak Prism reads only
  `~/.var/app/org.prismlauncher.PrismLauncher/data`. The user allowed the phase 0 test to copy test instances into
  `.../data/PrismLauncher/instances`, launch the instances with `--launch <id>` under headless gamescope, and remove
  the instances.
  `spikes/phase0/launcher-test/run-linux.sh` does the launch and the screenshots.
- **In headless gamescope, the root window stays empty.** Capture a window by id: `DISPLAY=:N import -window <id> out.png`,
  with the id from `xwininfo -root -tree`.
- **The Windows container rewrites its Samba config at each start.** Run `spikes/phase0/winvm-smb-fix.sh` after each
  start. When the leases are on, Windows caches the listing of `Z:` under an SMB lease and doesn't see a new `run.bat`.
- **The command loop of the Windows container.** A loop in the VM runs `Z:\run.bat` every 10 seconds and writes
  `Z:\run.log` and then `Z:\run.done`. The startup loop (`C:\OEM\loop.bat`) starts at logon. Run exactly one loop:
  two loops both run a `run.bat`. After a start of the container:
  1. Run `spikes/phase0/winvm-smb-fix.sh`.
  2. Open `Z:` in File Explorer in the viewer at `http://127.0.0.1:8006/`, so Windows reconnects the drive.
  3. Put a test `run.bat` in `~/.local/share/narrative/winvm/shared/`. When `run.done` doesn't appear in 30 seconds,
     double-click `Z:\nhloop.bat` in File Explorer, and click Run in the security warning. `nhloop.bat` runs each
     script with stdin from `nul`.
- **A GUI program started from `run.bat` keeps `Z:\run.log` open.** Prism started with `start ""` inherited the output
  handle, and each later `run.bat` failed to open the log, so cmd skipped the script. Start a GUI program with its
  output redirected (`start "" prog > nul 2>&1`), or close the program before the next script.
- **The noVNC viewer passes letters, Enter, and mouse clicks.** The viewer drops typed punctuation and shifted keys. Drive
  the VM with scripts in the shared folder and with mouse clicks.
- **The MSVC build of portable Prism doesn't start without the Visual C++ runtime.** The container doesn't have
  the runtime. Use
  `PrismLauncher-Windows-MinGW-w64-Portable-12.0.0.zip`.
- **Defender quarantined `gtnhextlib-1.0.4.jar`** as `Trojan:Win32/Egairtigado!rfn` in an earlier routemap check in
  this VM (`~/.cache/gtnh-routemap/windows-verification/threats.txt`). Defender didn't detect a file of the 2.9.2 server of phase 0.

## Environment

- **Python checks:** `python3 ~/.claude/plugins/cache/narrative/nar/44823726765c/skills/python/verify.py README.md
  spikes --cache-dir <scratch dir>` from the worktree root. `pyproject.toml` is the Narrative snippet.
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
- **Downloads kept for phase 1:** `~/.cache/nhseed-phase0/` (896 MB) has the v0.17 jars, the Windows Temurin 21 JRE,
  portable Prism 12.0.0, the embeddable Python from `GTNH-Routemap-windows.zip`, and the test zips.
