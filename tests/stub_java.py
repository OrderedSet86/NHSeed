"""Stand in for the JVM of a GTNH server in the tests of the scheduler.

The script takes the command line of a server, and answers with the files of the probe. The behaviour depends on the
seed:

    odd                 the village gate kills the seed. Without the gate, the row has a far village
    1000 to 1998, even  the first server that generates the seed crashes
    2000 to 2998, even  each server that generates the seed crashes
    3000 to 3998, even  the probe reports an error for the seed
    4000 to 4998, even  the first server that checks the seed crashes
    5000 to 5998, even  the report has 40 clay blocks, and a report of another seed has 100
    6000 to 6998, even  the chest stage writes 1 plate in a chest, and 2 plates for another seed
    7000 to 7998, even  the first server of the chest stage that checks the seed crashes
    9001                the prefilter doesn't finish the seed
    other even seeds    the seed passes, and the server writes a report

A server with a jar from `CLIENT_ONLY_MODS` in `mods` writes the error of Forge, and exits before the first seed.

Usage:
    $ python3 stub_java.py -Dprobe.prefilter=@seeds.txt -Dprobe.prefilter.out=rows.jsonl -jar server.jar nogui
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path


CRASH_EXIT_CODE = 3
HANGING_SEED = 9001
CLIENT_ONLY_MODS = ('SimpleWorldTimer-1.7.10-1.1.2.jar', 'custommainmenu-1.14.1.jar')


def main() -> int:
    properties = dict(arg[2:].split('=', 1) for arg in sys.argv if arg.startswith('-D'))
    threading.Thread(target=exitWhenStdinCloses, daemon=True).start()
    for mod_name in CLIENT_ONLY_MODS:
        if (Path('mods') / mod_name).exists():
            print(buildForgeError(mod_name))
            return 0
    if 'probe.prefilter' in properties:
        seeds_path, rows_path = Path(properties['probe.prefilter'][1:]), Path(properties['probe.prefilter.out'])
        checkSeeds(
            seeds_path,
            rows_path,
            with_chests='probe.prefilter.chests' in properties,
            with_gate='probe.prefilter.gate.villagepiece' in properties,
        )
    else:
        generateSeeds(Path(properties['probe.daemon']))
    return 0


def buildForgeError(mod_name: str) -> str:
    """Return the lines of a GTNH 2.9.3 server with Custom Main Menu. The name of the jar is `mod_name`."""
    return f"""\
[18:08:13] [Server thread/WARN] [mixin]: Error loading class: net/minecraft/client/gui/GuiScreen \
(java.lang.RuntimeException: Attempted to load class bdw for invalid side SERVER)
[18:08:00] [Server thread/ERROR] [FML]: Fatal errors were detected during the transition from PREINITIALIZATION
\tUCH\ttasknh{{0.14.6}} [TaskNH] (tasknh-0.14.6.jar)\x20
\tUCE\tcustommainmenu{{1.14.1}} [Custom Main Menu] ({mod_name})\x20
\tUCH\tWR-CBE|Core{{1.7.13}} [WR-CBE Core] (WR-CBE-1.7.13.jar)\x20
[18:08:00] [Server thread/ERROR] [FML]: Caught exception from custommainmenu
java.lang.NoClassDefFoundError: net/minecraft/client/gui/GuiScreen
Caused by: java.lang.RuntimeException: Attempted to load class bdw for invalid side SERVER"""


def exitWhenStdinCloses() -> None:
    sys.stdin.buffer.read()
    os._exit(0)


def checkSeeds(seeds_path: Path, rows_path: Path, *, with_chests: bool, with_gate: bool) -> None:
    crashing_seeds = range(7000, 8000, 2) if with_chests else range(4000, 5000, 2)
    rows_path.with_name('biomes.json').write_text('{"biomes": []}', encoding='utf-8')
    with rows_path.open('w', encoding='utf-8') as rows_file:
        for seed in map(int, seeds_path.read_text(encoding='utf-8').split()):
            if seed == HANGING_SEED:
                time.sleep(60)
            if seed in crashing_seeds and firstAttempt(seed):
                rows_file.write('{"seed": 40')
                rows_file.flush()
                os._exit(CRASH_EXIT_CODE)
            row = buildChestRow(seed) if with_chests else buildRow(seed, with_gate=with_gate)
            rows_file.write(json.dumps(row) + '\n')
    print('[prefilter] done: 100 seeds in 25.0 s (4 seeds/s)', flush=True)


def buildRow(seed: int, *, with_gate: bool) -> dict[str, object]:
    if seed % 2 and with_gate:
        return {'seed': seed, 'kill': 'villagepiece', 'value': None}
    x = 900 if seed % 2 else 100
    village = {'c': [1, 1], 'pieces': f'1 pieces: House2@{x},64,0..{x + 10},70,0', 'water_veto': []}
    return {'seed': seed, 'spawn': [5, 64, 0], 'village_starts': [village]}


def buildChestRow(seed: int) -> dict[str, object]:
    plate = {'id': 'TConstruct:heavyPlate', 'd': 15, 'n': 1 if 6000 <= seed < 7000 else 2, 'name': 'Plate'}
    coal = {'id': 'minecraft:coal', 'd': 0, 'n': seed, 'name': 'Coal'}
    dungeon = {'trigger': [1, 1], 'chests': [{'pos': [20, 20, 20], 'items': [plate, coal]}]}
    return {'seed': seed, 'spawn': [5, 64, 0], 'village_starts': [], 'dungeons': [dungeon]}


def generateSeeds(control_dir: Path) -> None:
    for name in ('done', 'failed'):
        (control_dir / name).mkdir(exist_ok=True)
    (control_dir / 'ready').write_text(str(os.getpid()), encoding='utf-8')
    while True:
        for job_path in sorted((control_dir / 'queue').glob('*.json')):
            runJob(control_dir, job_path)
        time.sleep(0.02)


def runJob(control_dir: Path, job_path: Path) -> None:
    job = json.loads(job_path.read_text(encoding='utf-8'))
    seed = job['seed']
    if 2000 <= seed < 3000 or (1000 <= seed < 2000 and firstAttempt(seed)):
        os._exit(CRASH_EXIT_CODE)
    failed = 3000 <= seed < 4000
    if not failed:
        Path(job['out']).write_text(json.dumps(buildReport(seed)), encoding='utf-8')
        Path(job['out'] + '.veincache.json').write_text('[]', encoding='utf-8')
        (Path(job['out']).parent / 'biomes.json').write_text('{}', encoding='utf-8')
    finished_dir = control_dir / ('failed' if failed else 'done')
    job_path.replace(finished_dir / job_path.name)
    status = {'millis': 20, 'error': 'stub error'} if failed else {'millis': 20}
    (finished_dir / f'{job_path.name}.status').write_text(json.dumps(status) + '\n', encoding='utf-8')


def buildReport(seed: int) -> dict[str, object]:
    clay_blocks = 40 if 5000 <= seed < 6000 else 100
    return {'seed': seed, 'search': {'spawn': [5, 64, 0], 'chunks': {'0,0': {'clay': clay_blocks}}}}


def firstAttempt(seed: int) -> bool:
    marker_path = Path.cwd().parent / f'attempted-{seed}'
    if marker_path.exists():
        return False
    marker_path.touch()
    return True


if __name__ == '__main__':
    sys.exit(main())
