# GTNH seed search

GTNH speedrunners build seed conditions, run the search on their computer, and pick seeds from the results with this
app. The app is a Prism Launcher instance. The code isn't written yet. This README has the findings of the phase 0
checks.

## Phase 0 findings

- **Launcher kind:** a Prism instance with a custom component whose `mainClass` is the launcher class. The instance
  doesn't have a `net.minecraft` component (zip A).
- **Search backend on Windows:** warm search fails on Windows with the probe of release v0.17, because mods keep files
  of `World/` open. The teardown changes in phase 1, and the check runs again. Until the check passes, the helper runs cold
  search on Windows.
- **Bundled Python on Windows:** `javaw.exe` starts the embeddable `pythonw.exe` without a SmartScreen prompt or a
  Defender detection.

### Launcher kind

The flatpak Prism 11.1.0 on Linux ran the test launcher from zip A and zip B under headless gamescope.[^linux-runs]

| Check | Zip A (without Minecraft) | Zip B (Minecraft 1.7.10) |
|---|---|---|
| Prism starts the main class | Yes | Yes |
| Java | The global Java of Prism (Temurin 25 here) | Java 8 (`jre-legacy`), from the Minecraft component |
| Arguments | `--width 854 --height 480` | Minecraft's arguments, with `--accessToken` |
| Downloads | None | Minecraft 1.7.10 and its libraries and assets |
| Child process from the instance folder | Starts | Starts |
| HTTP server on `127.0.0.1`, request from the host | Answers | Answers |
| Swing window | Opens | Opens |

Prism passes the environment variables `INST_DIR`, `INST_MC_DIR`, `INST_JAVA`, and `INST_ID` to the launcher.

The launcher of phase 5 changes for these findings:

- Prism passes the global memory settings to the launcher, such as `-Xms6048m -Xmx8192m`. Set `OverrideMemory=true`
  and a small heap in the `instance.cfg` of the app instance.
- `Desktop.browse()` isn't supported in the flatpak sandbox on Java 8 or Java 21. In the sandbox,
  `/usr/bin/xdg-open` opens a URL through the desktop portal. The launcher calls `xdg-open` when `Desktop.browse()` isn't supported.
  The `xdg-open` call is untested, because the test would open a browser on the desktop. On Windows,
  `Desktop.browse()` opens Edge.
- Prism starts an instance only when the Prism folder has a Microsoft account. When the folder has only an offline
  account, the launch stops at a "No Accounts" dialog. A player of GTNH has a Microsoft account, so the app isn't
  affected. The Windows container doesn't have a Microsoft account. On Windows, the test imports the zip through Prism,
  and then `win-launch.bat` starts the launcher with `javaw.exe` as Prism starts a game.
- The flatpak Prism reads only the folder `~/.var/app/org.prismlauncher.PrismLauncher/data`. The helper
  runs in the sandbox, and reads the player's GTNH instance from the same Prism folder.
- The MSVC build of portable Prism 12.0.0 doesn't start on a Windows 11 without the Visual C++ runtime
  (`MSVCP140.dll`). The MinGW build starts.

### Warm search on Windows

The Windows container ran the warm batch of 10 seeds at radius 8 on a 2.9.2 server. The Windows run used the command of
the Linux run.[^warm-runs] The batch stopped after 2 seeds:

| Seed | Chunks with the same blocks and tile entities as Linux | Chunks with the same search data as Linux |
|---|---|---|
| 1 | 289 of 289 | 637 of 637 |
| -1 | 289 of 289 | 643 of 644 |
| 8 others | Not run | Not run |

In chunk (-6, 5) of seed -1, the gravel count of the search data is 847 on Linux and 819 on Windows. Each difference
is at Y 1 to 4. The block hash of the chunk is the same on the two systems, so the search scan probably counted the
chunk at a different time. The cause is unverified.

Before the third seed, `teardownAllWorlds()` stopped with `could not delete C:\nhseed\server-2.9.2\World`. After the
JVM exited, `World/` still had these files:

- `AE2/settings.cfg` and `AE2/compass/0_-1024_-1024.dat` of Applied Energistics 2
- `serverutilities/universe.dat` of ServerUtilities
- `nicknames.json`

Windows can't delete a file that a process has open, and Linux can. A call to close the region files doesn't help,
because `teardownAllWorlds()` already closes the region files. These are the two fixes to weigh in phase 1:

- a new save folder for each seed, and a delete of the folders of earlier seeds after the batch
- a call before the delete that closes the files of AE2 and ServerUtilities

### Bundled Python on Windows

Portable Prism 12.0.0 imported test zip C. Zip C has the embeddable Python 3.12.8 in `python/`.[^windows-runs] Before
the import, the zip had the mark of a browser download (`Zone.Identifier` with `ZoneId=3`). The files that Prism
extracted don't have the mark. Then `javaw.exe` started the test launcher twice:

| Run | Mark on the files of `python/` | `pythonw.exe` | Prompt or detection |
|---|---|---|---|
| 1 | No mark, as Prism extracted the files | Started, exit 0 | None |
| 2 | `ZoneId=3` on each file | Started, exit 0 | None |

`Get-MpThreatDetection` didn't list a detection after the two runs.

[^linux-runs]: `spikes/phase0/launcher-test/run-linux.sh`. The results are in `spikes/phase0/results/linux-A` and
    `spikes/phase0/results/linux-B`. Both instances ran in the Prism folder of the user, and were removed after the
    test.
[^warm-runs]: `spikes/phase0/warm/run-warm.sh` and `spikes/phase0/warm/run-warm.bat`. `spikes/phase0/warm/compare.py`
    compares the reports. Results and logs are in `spikes/phase0/results/warm`. The container had 14 GB of
    RAM and 4 cores, the probe and fix jar of release v0.17, and Temurin 21.0.13.
[^windows-runs]: `spikes/phase0/launcher-test/win-import.bat` and `spikes/phase0/launcher-test/win-launch.bat`. The
    output is in `spikes/phase0/results/windows-launch.txt`.
