"""Test the checks of the template server."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from nhseed import server_files
from nhseed.vocabulary import ServerSetupError


def testCovenScanNeedsTheResetMethodInTheFixJar(tmp_path: Path) -> None:
    server_files.checkCovenScanSupport(createServers(tmp_path / 'new', b'\x00\x0eresetRootFills'))
    with pytest.raises(ServerSetupError, match=r'gtnhdeterminism-0\.17\.jar'):
        server_files.checkCovenScanSupport(createServers(tmp_path / 'old', b''))


@pytest.mark.parametrize('version', ['v0.18', '0.18'])
def testModVersionComesFromTheJar(tmp_path: Path, version: str) -> None:
    mod_jar = tmp_path / 'renamed.jar'
    with zipfile.ZipFile(mod_jar, 'w') as archive:
        archive.writestr('mcmod.info', json.dumps({'modListVersion': 2, 'modList': [{'version': version}]}))
    assert server_files.readModVersion(mod_jar) == '0.18'


def createServers(servers_dir: Path, class_bytes: bytes) -> Path:
    mods_dir = servers_dir / 'template' / 'mods'
    mods_dir.mkdir(parents=True)
    with zipfile.ZipFile(mods_dir / 'gtnhdeterminism-0.17.jar', 'w') as archive:
        archive.writestr('com/gtnhspeedrun/determinism/worldgen/ChestFillContext.class', class_bytes)
    return servers_dir
