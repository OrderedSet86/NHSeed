# Development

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

The **Release** workflow ([release.yml](../.github/workflows/release.yml)) tests the app, builds both zips, and creates a
GitHub release with the zips and the checksum file.

1. Release gtnh-determinism, and move the submodule to the tag of the release. The workflow downloads the jars of that
   release.
2. Change `version` in `pyproject.toml`, and push the commit.
3. Open **Actions**, then **Release** on GitHub, and click **Run workflow**.

## Licenses of the zips

NHseed is under the LGPL 3.0 ([COPYING.LESSER](../COPYING.LESSER) and [COPYING](../COPYING)). The zips also have these parts:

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
