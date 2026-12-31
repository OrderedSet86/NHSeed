"""Assemble a template server from the Prism instance, and copy the template for each running server.

The `servers` folder has these files:

    servers/template/        assembled from the Prism instance
    servers/template.json    fingerprint of the mods and jars of the template
    servers/template.log     output of the assembly
    servers/worker-0/        server of a search. The jars are hard links to the template
    servers/routemap/        server of a routemap. The jars are hard links to the template
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import zipfile
from pathlib import Path

from nhseed import determinism
from nhseed.vocabulary import PrismInstance, ProbeJars, ServerSetupError


def prepareTemplate(instance: PrismInstance, jars: ProbeJars, servers_dir: Path) -> str:
    """Assemble the template server, unless the template has the mods and jars of this call already.

    Returns:
        The fingerprint of the mods and jars.

    Raises:
        ServerSetupError: a jar is missing, or the assembly failed.
    """
    template_dir = servers_dir / 'template'
    stamp_path = servers_dir / 'template.json'
    given_jars = [jar for jar in (jars.probe, jars.fix) if jar is not None]
    for jar in given_jars:
        if not jar.is_file():
            raise ServerSetupError(f'{jar} is missing')

    fingerprint = computeFingerprint(instance, jars)
    if stamp_path.is_file() and json.loads(stamp_path.read_text(encoding='utf-8')) == fingerprint:
        return fingerprint

    # a stop during the assembly leaves an incomplete template
    stamp_path.unlink(missing_ok=True)
    determinism.assembleServer(instance, template_dir, given_jars)
    if not any((template_dir / 'mods').glob('gtnhdeterminism-*.jar')):
        raise ServerSetupError(
            f'{instance.name} does not have the gtnhdeterminism mod, and a warm server needs the mod. '
            'Pass the jar with --fix-jar',
        )
    stamp_path.write_text(json.dumps(fingerprint), encoding='utf-8')
    return fingerprint


def measureCopiedShare(instance: PrismInstance, servers_dir: Path) -> float:
    copied_size = _measureModSize(servers_dir / 'template')
    return min(1, copied_size / max(1, _measureModSize(instance.minecraft_dir)))


def checkCovenScanSupport(servers_dir: Path) -> None:
    """
    Raises:
        ServerSetupError: a prefilter server with a coven circle filter would run out of memory.
    """
    (fix_jar,) = (servers_dir / 'template' / 'mods').glob('gtnhdeterminism-*.jar')
    if not supportsCovenScan(fix_jar):
        raise ServerSetupError(
            f'a coven_circle filter needs a newer gtnhdeterminism mod than {fix_jar.name}. Update the mod in the '
            'instance',
        )


def supportsCovenScan(fix_jar: Path) -> bool:
    # Witchery fills the chests of a coven circle through this class. The class has a reference to the world of each
    # checked seed until the probe calls the method.
    CLASS_NAME = 'com/gtnhspeedrun/determinism/worldgen/ChestFillContext.class'
    METHOD_NAME = b'resetRootFills'
    with zipfile.ZipFile(fix_jar) as archive:
        return CLASS_NAME in archive.namelist() and METHOD_NAME in archive.read(CLASS_NAME)


def readModVersion(mod_jar: Path) -> str | None:
    with zipfile.ZipFile(mod_jar) as archive:
        if 'mcmod.info' not in archive.namelist():
            return None
        mod_info = json.loads(archive.read('mcmod.info'))
    mods = mod_info['modList'] if isinstance(mod_info, dict) else mod_info
    return str(mods[0]['version']).removeprefix('v')


def findFixJar(instance: PrismInstance) -> Path | None:
    return next((instance.minecraft_dir / 'mods').glob('gtnhdeterminism-*.jar'), None)


def copyTemplate(servers_dir: Path, server_dir: Path) -> None:
    """Replace `server_dir` with a copy of the template.

    Raises:
        ServerSetupError: a file can't be deleted or copied.
    """
    try:
        if server_dir.exists():
            shutil.rmtree(server_dir)
        shutil.copytree(servers_dir / 'template', server_dir, copy_function=_linkJarOrCopy)
    except OSError as exc:
        raise ServerSetupError(f'could not create {server_dir}: {exc}') from exc


def computeFingerprint(instance: PrismInstance, jars: ProbeJars) -> str:
    digest = hashlib.sha256(f'{instance.name}\n{instance.pack_version}\n'.encode())
    for mod in sorted((instance.minecraft_dir / 'mods').iterdir()):
        if mod.is_file():
            digest.update(f'{mod.name} {mod.stat().st_size}\n'.encode())
    for jar in (jars.probe, jars.fix):
        if jar is not None:
            digest.update(jar.read_bytes())
    return digest.hexdigest()


def _measureModSize(game_dir: Path) -> int:
    try:
        return sum(path.stat().st_size for path in (game_dir / 'mods').iterdir())
    except FileNotFoundError:
        # assembleServer() deletes the earlier template during the count
        return 0


def _linkJarOrCopy(source: str, target: str) -> None:
    # Minecraft and the mods rewrite other files, and a write to a hard link changes the template
    if Path(source).suffix.lower() != '.jar':
        shutil.copy2(source, target)
        return
    try:
        os.link(source, target)
    except OSError:
        # FAT and some network folders don't have hard links
        shutil.copy2(source, target)
