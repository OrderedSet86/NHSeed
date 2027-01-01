# GTNH Seed Search

![Stargate preset with the odds of a match and the search time](docs/images/new-search.png)

![Matching seeds of a search with a map of the selected seed](docs/images/results.png)

## Install

You need Windows or Linux, [Prism Launcher](https://prismlauncher.org/) with a GTNH instance, and 8 GB of free RAM for
each search server. The first search downloads the server files.

1. Add
   [gtnhdeterminism-0.18.0.jar](https://github.com/OrderedSet86/gtnh-determinism/releases/download/v0.18.0/gtnhdeterminism-0.18.0.jar)
   to the mods of your GTNH instance. When the mod is missing, your worlds differ from the search results.
2. Download the zip for your system from [Releases](https://github.com/OrderedSet86/NHSeed/releases).
3. In Prism, click **Add Instance**, then **Import**, and choose the zip.
4. Launch the instance with the magnifying glass icon. The search page opens in your browser.<br>
   <img src="launcher/icon.png" alt="Magnifying glass icon of the Seed Search instance" width="80">
5. Pick your GTNH instance and a preset, and click **Start**.

To stop the app, close the small Seed Search window. **Resume** on the page continues an unfinished search.

## Features

- **Odds:** see how rare your conditions are before you search. The app has odds for Continents worlds of packs 2.9.2
  and 2.9.3.
- **Closest seeds:** when a search doesn't have a match, you still get the seeds that came closest.
- **Item lists:** paste the items that you want from village and dungeon chests, such as `Diamond,20`. **Prompt for an
  AI** copies a prompt, so a chat assistant can write the list for you.
- **Teleports:** copy a `/tp` command for each place in a result.

The app also makes routemaps. A routemap is an interactive map of the ores, chests, and structures of a seed:

![Routemap of a seed with ore veins, chests, and structures](docs/images/routemap.jpg)

## Problems

- **The search server crashes:** a mod that you added to the pack can cause this. The app leaves out most mods that only
  work in the Minecraft client. For another mod, copy the instance, remove the mod from the copy, and search with the
  copy.
- **The search waits for RAM:** close other programs, or lower **RAM to keep free** on the page.

## More

- [Presets and conditions](docs/conditions.md)
- [Command line, builds, and releases](docs/development.md)
- [Test results](docs/test-results.md)

NHseed is under the [LGPL 3.0](COPYING.LESSER). The zips have parts under
[other licenses](docs/development.md#licenses-of-the-zips).
