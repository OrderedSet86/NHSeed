"""Build the phase 0 test launcher jar and the test instance zips for Prism.

Usage:
    $ python3 build.py --out DIR
    $ python3 build.py --out DIR --python-zip python-embed.zip

Writes to DIR:
- `launcher-test-0.1.jar`
- `phase0-A.zip`: a custom component with `mainClass`, without `net.minecraft`
- `phase0-B.zip`: `net.minecraft` 1.7.10 and a custom component with `mainClass`
- `phase0-C.zip` when `--python-zip` names python.org's embeddable build: zip B with the build in `python/`
"""

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path


HERE = Path(__file__).resolve().parent
UID = 'nhseed.phase0.launcher'
LIBRARY = 'nhseed:launcher-test:0.1'
JAR_NAME = 'launcher-test-0.1.jar'
EXIT_SUCCESS = 0
EXIT_FAILURE = 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--python-zip', type=Path)
    args = parser.parse_args()
    if shutil.which('javac') is None:
        print("javac isn't on PATH. Install a JDK 9 or later, which can compile for Java 8.", file=sys.stderr)
        return EXIT_FAILURE

    args.out.mkdir(parents=True, exist_ok=True)
    jar = buildJar(args.out)
    writeInstanceZip(args.out / 'phase0-A.zip', 'phase0-A', jar, with_minecraft=False)
    writeInstanceZip(args.out / 'phase0-B.zip', 'phase0-B', jar, with_minecraft=True)
    if args.python_zip:
        writeInstanceZip(args.out / 'phase0-C.zip', 'phase0-C', jar, with_minecraft=True, python_zip=args.python_zip)
    return EXIT_SUCCESS


def buildJar(out: Path) -> Path:
    with tempfile.TemporaryDirectory() as classes:
        sources = [str(p) for p in (HERE / 'src').rglob('*.java')]
        subprocess.run(['javac', '--release', '8', '-nowarn', '-d', classes, *sources], check=True)
        jar = out / JAR_NAME
        subprocess.run(['jar', '--create', '--file', str(jar), '-C', classes, '.'], check=True)
    return jar


def writeInstanceZip(
    dest: Path,
    name: str,
    jar: Path,
    *,
    with_minecraft: bool,
    python_zip: Path | None = None,
) -> None:
    components = []
    if with_minecraft:
        components.append({'uid': 'net.minecraft', 'version': '1.7.10', 'important': True})
    components.append({'uid': UID, 'cachedName': 'Seed search launcher', 'cachedVersion': '0.1'})
    patch = {
        'formatVersion': 1,
        'name': 'Seed search launcher',
        'uid': UID,
        'version': '0.1',
        'order': 100,
        'mainClass': 'nhseed.phase0.Main',
        'libraries': [{'name': LIBRARY, 'MMC-hint': 'local'}],
    }
    instance_cfg_text = f'[General]\nConfigVersion=1.2\nInstanceType=OneSix\nname={name}\niconKey=default\n'
    with zipfile.ZipFile(dest, 'w', zipfile.ZIP_DEFLATED) as z:
        z.writestr(f'{name}/instance.cfg', instance_cfg_text)
        z.writestr(f'{name}/mmc-pack.json', json.dumps({'formatVersion': 1, 'components': components}, indent=2))
        z.writestr(f'{name}/patches/{UID}.json', json.dumps(patch, indent=2))
        z.write(jar, f'{name}/libraries/{JAR_NAME}')
        z.writestr(f'{name}/minecraft/phase0-seconds.txt', '90\n')
        if python_zip:
            with zipfile.ZipFile(python_zip) as embed:
                for info in embed.infolist():
                    z.writestr(f'{name}/python/{info.filename}', embed.read(info))
    print(f'wrote {dest} ({dest.stat().st_size / 1e3:.0f} kB)')


if __name__ == '__main__':
    sys.exit(main())
