"""Build the zips of the seed search instance, which players import into Prism.

    GTNH-Seed-Search-0.1.0-windows.zip
        GTNH-Seed-Search/libraries/launcher-0.1.0.jar
        GTNH-Seed-Search/python/                         Python with numpy, pillow, psutil, and certifi
        GTNH-Seed-Search/app/                            nhseed, scripts of the submodules, jars, and licenses
    GTNH-Seed-Search-0.1.0-linux.zip
    SHA256SUMS.txt

The Linux Python is the build that `uv python install 3.12` downloads. The Windows Python is the embeddable build of
python.org.

Usage:
    $ uv run python tools/build_release.py --out dist --probe-jar worldgenprobe.jar --fix-jar gtnhdeterminism.jar
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import tomllib
import urllib.request
import zipfile
from pathlib import Path


REPOSITORY = Path(__file__).resolve().parent.parent
PYTHON_VERSION = '3.12'
WINDOWS_PYTHON_URL = 'https://www.python.org/ftp/python/3.12.8/python-3.12.8-embed-amd64.zip'
PACKAGES = ('numpy>=2,<2.5', 'pillow>=11', 'psutil>=6', 'certifi')
# the scripts that nhseed/determinism.py loads, and the files that make-routemap.py reads
VENDOR_FILES = (
    'gtnh-determinism/scripts/routemap-bootstrap.py',
    'gtnh-determinism/scripts/make-routemap.py',
    'gtnh-determinism/scripts/searchlib.py',
    'gtnh-determinism/seedsearch/prefilter_sites.py',
    'gtnh-determinism/seedsearch/loot-score.py',
    'gtnh-determinism/seedsearch/vein-csv.py',
    'gtnh-determinism/seedsearch/fullgen-loot-csv.py',
    'gtnh-determinism/results/2026-08-30-chest-loot-radius60/value-table.csv',
    'gtnh-seedlib/tools/build_world_bundle.py',
    'gtnh-seedlib/tools/worldrender.py',
    'gtnh-seedlib/browser/lootscore.py',
    'gtnh-seedlib/routemap/index.html',
    'gtnh-seedlib/routemap/style.css',
    'gtnh-seedlib/routemap/layers.js',
    'gtnh-seedlib/routemap/map.js',
    'gtnh-seedlib/routemap/vendor/leaflet.js',
    'gtnh-seedlib/routemap/vendor/leaflet.css',
    'gtnh-seedlib/routemap/vendor/images/layers.png',
    'gtnh-seedlib/routemap/vendor/images/layers-2x.png',
    'gtnh-seedlib/routemap/vendor/images/marker-icon.png',
)
LICENSE_PATTERNS = ('*/COPYING*', '*/LICENSE*', 'gtnh-seedlib/routemap/vendor/LICENSE*')
INSTANCE_NAME = 'GTNH-Seed-Search'
LAUNCHER_UID = 'nhseed.launcher'


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--probe-jar', type=Path, required=True)
    parser.add_argument('--fix-jar', type=Path, required=True)
    parser.add_argument('--platforms', nargs='+', choices=('windows', 'linux'), default=('windows', 'linux'))
    args = parser.parse_args()
    version = tomllib.loads((REPOSITORY / 'pyproject.toml').read_text(encoding='utf-8'))['project']['version']
    args.out.mkdir(parents=True, exist_ok=True)
    zip_paths = []
    with tempfile.TemporaryDirectory() as temp_name:
        for platform in args.platforms:
            instance_dir = Path(temp_name) / platform / INSTANCE_NAME
            writeInstance(instance_dir, version)
            copyApp(instance_dir / 'app', args.probe_jar.expanduser(), args.fix_jar.expanduser())
            if platform == 'windows':
                createWindowsPython(instance_dir / 'python')
            else:
                createLinuxPython(instance_dir / 'python')
            zip_path = args.out / f'{INSTANCE_NAME}-{version}-{platform}.zip'
            writeZip(instance_dir, zip_path)
            zip_paths.append(zip_path)
            print(f'{zip_path}: {zip_path.stat().st_size / 1e6:.0f} MB')
    checksums = [f'{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n' for path in zip_paths]
    (args.out / 'SHA256SUMS.txt').write_text(''.join(checksums), encoding='utf-8')
    return 0


def writeInstance(instance_dir: Path, version: str) -> None:
    # Prism passes the memory settings of the player to the launcher, and the settings are for the game
    INSTANCE_CONFIG = (
        '[General]\nConfigVersion=1.2\nInstanceType=OneSix\nname=GTNH Seed Search\niconKey=nhseed_icon\n'
        'OverrideMemory=true\nMinMemAlloc=64\nMaxMemAlloc=256\nPermGen=128\n'
    )
    jar_name = f'launcher-{version}.jar'
    patch = {
        'formatVersion': 1,
        'name': 'Seed search launcher',
        'uid': LAUNCHER_UID,
        'version': version,
        'order': 100,
        'mainClass': 'nhseed.Launcher',
        'compatibleJavaMajors': [8, 17, 21, 25],
        # an online launch fails on an instance without a main jar
        'mainJar': {'name': f'nhseed:launcher:{version}', 'MMC-hint': 'local'},
    }
    pack = {
        'formatVersion': 1,
        'components': [{'uid': LAUNCHER_UID, 'cachedName': 'Seed search launcher', 'cachedVersion': version}],
    }
    for name in ('libraries', 'minecraft', 'patches'):
        (instance_dir / name).mkdir(parents=True)
    (instance_dir / 'instance.cfg').write_text(INSTANCE_CONFIG, encoding='utf-8')
    # Prism imports the icon of `iconKey` from the instance folder
    shutil.copy2(REPOSITORY / 'launcher' / 'icon.png', instance_dir / 'nhseed_icon.png')
    (instance_dir / 'mmc-pack.json').write_text(json.dumps(pack, indent=2), encoding='utf-8')
    (instance_dir / 'patches' / f'{LAUNCHER_UID}.json').write_text(json.dumps(patch, indent=2), encoding='utf-8')
    # a zip doesn't have empty folders
    (instance_dir / 'minecraft' / 'README.txt').write_text('Click Play in Prism.\n', encoding='utf-8')
    with tempfile.TemporaryDirectory() as classes_dir:
        source = REPOSITORY / 'launcher' / 'src' / 'nhseed' / 'Launcher.java'
        subprocess.run(['javac', '--release', '8', '-Xlint:-options', '-d', classes_dir, source], check=True)
        jar_path = instance_dir / 'libraries' / jar_name
        subprocess.run(['jar', '--create', '--file', jar_path, '-C', classes_dir, '.'], check=True)


def copyApp(app_dir: Path, probe_jar: Path, fix_jar: Path) -> None:
    START_SCRIPT = (
        'import sys\nfrom pathlib import Path\n\n'
        'sys.path.insert(0, str(Path(__file__).resolve().parent))\n\n'
        'from nhseed.__main__ import main\n\n\nsys.exit(main())\n'
    )
    shutil.copytree(REPOSITORY / 'nhseed', app_dir / 'nhseed', ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('COPYING', 'COPYING.LESSER'):
        shutil.copy2(REPOSITORY / name, app_dir / name)
    vendor_dir = REPOSITORY / 'vendor'
    license_paths = [path for pattern in LICENSE_PATTERNS for path in vendor_dir.glob(pattern)]
    for source in [*license_paths, *(vendor_dir / name for name in VENDOR_FILES)]:
        target = app_dir / source.relative_to(REPOSITORY)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)
    (app_dir / 'jars').mkdir()
    for jar in (probe_jar, fix_jar):
        shutil.copy2(jar, app_dir / 'jars' / jar.name)
    (app_dir / 'start.py').write_text(START_SCRIPT, encoding='utf-8')


def createWindowsPython(python_dir: Path) -> None:
    with urllib.request.urlopen(WINDOWS_PYTHON_URL) as response:
        archive = zipfile.ZipFile(io.BytesIO(response.read()))
    archive.extractall(python_dir)
    # python312._pth has the folder of python.exe as a module folder
    installPackages(python_dir, 'x86_64-pc-windows-msvc')


def createLinuxPython(python_dir: Path) -> None:
    UNUSED = ('test', 'idlelib', 'tkinter', 'turtledemo', 'ensurepip', 'lib2to3', 'config-*', '__pycache__', '*.a')
    found = subprocess.run(
        ['uv', 'python', 'find', '--managed-python', '--no-project', PYTHON_VERSION],
        check=True,
        capture_output=True,
        text=True,
    )
    source_dir = Path(found.stdout.strip()).resolve().parent.parent
    library = f'python{PYTHON_VERSION}'
    # a zip that Prism extracts doesn't have symbolic links
    shutil.copytree(source_dir / 'lib' / library, python_dir / 'lib' / library, ignore=shutil.ignore_patterns(*UNUSED))
    for shared_library in (source_dir / 'lib').glob('libpython*.so.*'):
        shutil.copy2(shared_library, python_dir / 'lib' / shared_library.name)
    for sysconfig_path in (python_dir / 'lib' / library).glob('_sysconfigdata_*.py'):
        sysconfig = sysconfig_path.read_text(encoding='utf-8')
        sysconfig_path.write_text(sysconfig.replace(str(source_dir), '/install'), encoding='utf-8')
    (python_dir / 'bin').mkdir()
    shutil.copy2(source_dir / 'bin' / library, python_dir / 'bin' / 'python3')
    installPackages(python_dir / 'lib' / library / 'site-packages', 'x86_64-manylinux_2_28')


def installPackages(target_dir: Path, platform: str) -> None:
    options = ['--python-platform', platform, '--python-version', PYTHON_VERSION, '--only-binary', ':all:']
    command = ['uv', 'pip', 'install', '--quiet', '--target', str(target_dir), *options, *PACKAGES]
    subprocess.run(command, check=True)
    # the scripts in bin/ start with the path of the Python on this computer
    for unused_dir in [target_dir / 'bin', *target_dir.glob('numpy/**/tests')]:
        shutil.rmtree(unused_dir)


def writeZip(instance_dir: Path, zip_path: Path) -> None:
    """
    Raises:
        PrivatePathError: a file has the path of the home folder.
    """
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(instance_dir.rglob('*')):
            if path.is_file():
                if str(Path.home()).encode() in path.read_bytes():
                    raise PrivatePathError(f'{path.relative_to(instance_dir)} has the path of the home folder')
                archive.write(path, path.relative_to(instance_dir.parent))


class PrivatePathError(RuntimeError):
    pass


if __name__ == '__main__':
    sys.exit(main())
