"""Test which mods of a crashed server count as client-only."""

from __future__ import annotations

import pytest
from stub_java import buildForgeError

from nhseed import client_mods


CLIENT_ERROR = buildForgeError('Custom (1).jar')


def testErroredModIsFoundByItsJarName() -> None:
    assert client_mods.findClientOnlyMod(CLIENT_ERROR) == 'Custom (1).jar'


@pytest.mark.parametrize(
    'server_log',
    [
        '',
        # the log of a server that boots has warnings about client classes too
        CLIENT_ERROR.partition('Caught exception from')[0],
        CLIENT_ERROR.partition('Caught exception from')[0] + 'Caught exception from x\njava.lang.NullPointerException',
        CLIENT_ERROR.replace('\tUCE\t', '\tUCH\t'),
    ],
)
def testOtherLogsDontHaveAClientOnlyMod(server_log: str) -> None:
    assert client_mods.findClientOnlyMod(server_log) is None
