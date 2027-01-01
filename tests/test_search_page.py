"""Test the API of the search page with real requests, and with `stub_java.py` in place of the GTNH server."""

from __future__ import annotations

import http.client
import json
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from test_scheduler import createStubServer

from nhseed import conditions, determinism, page_server, routemaps, server_files
from nhseed.page_server import PageServer
from nhseed.routemaps import RoutemapRequest
from nhseed.search_app import SearchApp
from nhseed.vocabulary import PrismInstance, ProbeJars


BLACKSMITH = {'measure': 'village_piece', 'label': 'blacksmith', 'pieces': ['House2'], 'limit_blocks': 300}
PLATES = {
    'measure': 'structure_chest_item',
    'label': 'plates',
    'items': ['TConstruct:heavyPlate:15'],
    'one_chest': True,
    'radius_chunks': 60,
}
LIMITS = {'servers': 1, 'reserveGb': -1000, 'keepAwake': False}


@pytest.fixture(name='server')
def servePage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[PageServer]:
    java = createStubServer(tmp_path)
    (tmp_path / 'minecraft' / 'mods').mkdir(parents=True)
    (tmp_path / 'probe.jar').touch()
    instance = PrismInstance('GTNH', tmp_path / 'minecraft', '2.9.2', 'RWG', ('RWG',), {})
    jars = ProbeJars(tmp_path / 'probe.jar', None)
    monkeypatch.setattr(determinism, 'listInstances', lambda _: [instance])
    monkeypatch.setattr(determinism, 'findJava', lambda _: java)
    monkeypatch.setattr(server_files, 'prepareTemplate', lambda *_: server_files.computeFingerprint(instance, jars))
    app = SearchApp(tmp_path, None, jars)
    server = PageServer(app)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    app.stopAndWait()
    server.shutdown()
    server.server_close()


def testRequestNeedsTheTokenAndTheHost(server: PageServer) -> None:
    good_headers = {'X-Token': server.token}
    assert request(server, 'GET', '/api/setup', headers=good_headers)[0] == 200
    assert request(server, 'GET', '/api/setup', headers={})[0] == 403
    assert request(server, 'GET', '/api/setup', headers={'X-Token': 'wrong'})[0] == 403
    assert request(server, 'GET', '/api/setup', headers={**good_headers, 'Host': 'evil.example'})[0] == 403
    assert request(server, 'POST', '/api/stop', headers={})[0] == 403


def testOnlyFilesOfThePageAreServed(server: PageServer) -> None:
    assert request(server, 'GET', '/', headers={})[0] == 200
    assert request(server, 'GET', '/app.js', headers={})[0] == 200
    assert request(server, 'GET', '/icon.png', headers={})[1].startswith(b'\x89PNG')
    for path in ('/../page_server.py', '/%2e%2e/page_server.py', '/missing.js', '//etc/passwd'):
        assert request(server, 'GET', path, headers={})[0] == 404


def testNewestInstanceIsFirst(server: PageServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    packs = {
        'GTNH-daily-2026-07-12': None,
        'GTNH-daily-2026-12-03': None,
        'GTNH_2.10.0': '2.10.0',
        'GTNH_2.9.0': '2.9.0',
        'GTNH_2.9.0-beta-10': '2.9.0-beta-10',
        'GTNH_2.9.0-beta-3': '2.9.0-beta-3',
        'GTNH_2.9.0-rc-1': '2.9.0-rc-1',
        'GTNH_2.9.2': '2.9.2',
        'GTNH_2.9.2_newer_fix_mod': '2.9.2',
        'test': None,
    }
    instances = [PrismInstance(name, tmp_path / name, version, 'RWG', ('RWG',), {}) for name, version in packs.items()]
    monkeypatch.setattr(determinism, 'listInstances', lambda _: instances)
    monkeypatch.setattr(server_files, 'findFixJar', lambda instance: tmp_path / f'{instance.name}.jar')
    monkeypatch.setattr(server_files, 'supportsCovenScan', lambda jar: 'newer' in jar.name)
    setup = request(server, 'GET', '/api/setup', headers={'X-Token': server.token})[1]
    assert [entry['name'] for entry in setup['instances']] == [
        'GTNH_2.10.0',
        'GTNH_2.9.2_newer_fix_mod',
        'GTNH_2.9.2',
        'GTNH_2.9.0',
        'GTNH_2.9.0-rc-1',
        'GTNH_2.9.0-beta-10',
        'GTNH_2.9.0-beta-3',
        'GTNH-daily-2026-12-03',
        'GTNH-daily-2026-07-12',
        'test',
    ]


def testSearchRunsStopsAndContinues(server: PageServer) -> None:
    start = {'condition': {'title': 'My <b>run</b>', 'filters': [BLACKSMITH]}, 'instance': 'GTNH', 'worldType': 'RWG'}
    status, run_id = call(server, 'start', {**start, 'seeds': 40, **LIMITS})
    assert status == 200
    assert call(server, 'start', {**start, 'seeds': 40, **LIMITS})[0] == 409
    run = waitForStatus(server, run_id, 'finished')
    assert run['checked'] == run['seeds'] == 40
    assert run['condition']['title'] == 'My <b>run</b>'
    assert run['matchCount'] == len(run['matches'])
    assert all(int(match['seed']) % 2 == 0 for match in run['matches'])

    assert call(server, 'resume', {'id': run_id, 'moreSeeds': 10, **LIMITS})[0] == 200
    run = waitForStatus(server, run_id, 'finished')
    assert run['checked'] == run['seeds'] == 50


def testRunWithoutAMatchContinuesWithOneMiss(server: PageServer) -> None:
    # the chests of the stub have 2 plates
    condition = {'title': 'Plates', 'filters': [BLACKSMITH, {**PLATES, 'minimum': 3}]}
    start = {'condition': condition, 'instance': 'GTNH', 'worldType': 'RWG', 'seeds': 40, **LIMITS}
    run = waitForStatus(server, call(server, 'start', start)[1], 'finished')
    assert (run['matchCount'], run['canAllowMiss']) == (0, True)

    status, loose_id = call(server, 'allow-miss', {'id': run['id'], **LIMITS})
    assert status == 200
    loose_run = waitForStatus(server, loose_id, 'finished')
    assert loose_run['condition'] == {**run['condition'], 'allowedMisses': 1}
    rejected_by_village = run['rejections'][0]
    assert loose_run['checked'] == loose_run['seeds'] == rejected_by_village > 0
    assert not loose_run['canAllowMiss']
    assert call(server, 'allow-miss', {'id': loose_id, **LIMITS})[0] == 409


def testStoredRunIsInTheListOfALaterApp(server: PageServer, tmp_path: Path) -> None:
    start = {'condition': {'title': '', 'filters': [BLACKSMITH]}, 'instance': 'GTNH', 'worldType': 'RWG'}
    _, run_id = call(server, 'start', {**start, 'seeds': 10, **LIMITS})
    run = waitForStatus(server, run_id, 'finished')
    call(server, 'star', {'id': run_id, 'seed': '42', 'starred': True})
    later_app = SearchApp(tmp_path, None, ProbeJars(tmp_path / 'probe.jar', None))
    stored_run = later_app.describeState(run_id)['viewed']
    assert stored_run == {**run, 'starred': ['42']}


def testErrorsAreInTheAnswer(server: PageServer) -> None:
    bad_condition = {'title': '', 'filters': [{'measure': 'moon_phase', 'label': 'moon'}]}
    start = {'instance': 'GTNH', 'worldType': 'RWG', 'seeds': 1, **LIMITS}
    status, answer = call(server, 'start', {'condition': bad_condition, **start})
    assert status == 409
    assert 'moon_phase' in answer['error']
    assert call(server, 'start', {})[0] == 400
    assert call(server, 'resume', {'id': '../../etc', **LIMITS})[0] == 409


def testEstimateOfThePresets(server: PageServer) -> None:
    presets = request(server, 'GET', '/api/setup', headers={'X-Token': server.token})[1]['presets']
    assert {preset['title'] for preset in presets} == {path.stem for path in conditions.PRESETS_DIR.glob('*.json')}
    status, answers = call(
        server,
        'estimate',
        {'conditions': presets, 'instance': 'GTNH', 'worldType': 'RWG2_CONTINENTS'},
    )
    assert status == 200
    kinds = dict(zip((preset['title'] for preset in presets), (answer['kind'] for answer in answers), strict=True))
    assert kinds['smeltery-200'] == 'full'
    assert kinds['meowgate'] == 'full'


def testEachPageFileHasAContentType(server: PageServer) -> None:
    for path in Path(page_server.__file__).with_name('web').iterdir():
        assert request(server, 'GET', f'/{path.name}', headers={})[0] == 200


def testRoutemapIsFinishedStoppedOrFailed(server: PageServer, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routemaps, 'buildWorkerCommand', buildStubCommand)
    world = {'instance': 'GTNH', 'worldType': 'RWG', **LIMITS}

    assert call(server, 'routemap', {**world, 'seed': '0'})[0] == 409
    assert call(server, 'routemap', {**world, 'seed': '1', 'worldType': 'FLAT'})[0] == 409
    assert call(server, 'routemap', {**world, 'seed': ' 1 '}) == (200, '1')
    assert waitForRoutemap(server, 'finished')['seed'] == '1'
    assert call(server, 'routemap', {**world, 'seed': '1'})[0] == 409

    call(server, 'routemap', {**world, 'seed': '2'})
    assert waitForRoutemap(server, 'failed')['message'] == 'dim 0 produced no report'
    [finished] = readState(server, '')['routemaps']
    assert (finished['seed'], finished['packVersion'], finished['worldType']) == ('1', '2.9.2', 'RWG')
    page_path = f'/routemaps/{server.token}/{finished["folder"]}/1.html'
    assert request(server, 'GET', page_path, headers={})[0] == 200

    call(server, 'routemap', {**world, 'seed': '-3'})
    running = waitForRoutemap(server, 'running', 'overworld')
    assert 0 < running['share'] < 1
    assert call(server, 'routemap', {**world, 'seed': '4'})[0] == 409
    call(server, 'stop-routemap', {})
    waitForRoutemap(server, None)
    assert not (tmp_path / 'routemaps' / 'working').exists()


def testRoutemapOfASearchedSeedHasTheFolderOfTheRun(server: PageServer, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(routemaps, 'buildWorkerCommand', buildStubCommand)
    start = {'condition': {'title': '', 'filters': [BLACKSMITH]}, 'instance': 'GTNH', 'worldType': 'RWG'}
    _, run_id = call(server, 'start', {**start, 'seeds': 5, **LIMITS})
    run = waitForStatus(server, run_id, 'finished')
    call(server, 'routemap', {'seed': '1', 'instance': run['instanceName'], 'worldType': run['worldType'], **LIMITS})
    assert waitForRoutemap(server, 'finished')['folder'] == run['routemapFolder']


def testRoutemapPageNeedsTheToken(server: PageServer, tmp_path: Path) -> None:
    folder = tmp_path / 'routemaps' / 'abc-RWG'
    folder.mkdir(parents=True)
    (folder / '-1.html').write_text('<title>Route map</title>')
    (folder / '-1.log').touch()
    base = f'/routemaps/{server.token}/abc-RWG'
    assert request(server, 'GET', f'{base}/-1.html', headers={}) == (200, b'<title>Route map</title>')
    assert request(server, 'GET', '/routemaps/wrong/abc-RWG/-1.html', headers={})[0] == 403
    for path in ('-1.log', '2.html', '%2e%2e/abc-RWG/-1.html', '../abc-RWG/-1.html'):
        assert request(server, 'GET', f'{base}/{path}', headers={})[0] == 404


def buildStubCommand(
    routemap_request: RoutemapRequest,
    _prism_dir: Path | None,
    _server_dir: Path,
    working_dir: Path,
) -> list[str]:
    stub = Path(__file__).with_name('stub_routemap_worker.py')
    return [sys.executable, str(stub), str(working_dir), str(routemap_request.seed)]


def waitForRoutemap(server: PageServer, status: str | None, step: str | None = None) -> dict[str, Any]:
    WAIT_SECONDS = 20
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        routemap: dict[str, Any] = readState(server, '')['routemap'] or {'status': None, 'step': None}
        if routemap['status'] == status and step in (None, routemap['step']):
            return routemap
        time.sleep(0.1)
    raise AssertionError(f'the routemap is still {routemap}')


def readState(server: PageServer, run_id: str) -> dict[str, Any]:
    state: dict[str, Any] = request(server, 'GET', f'/api/state?run={run_id}', headers={'X-Token': server.token})[1]
    return state


def waitForStatus(server: PageServer, run_id: str, status: str) -> dict[str, Any]:
    WAIT_SECONDS = 20
    deadline = time.monotonic() + WAIT_SECONDS
    while time.monotonic() < deadline:
        run: dict[str, Any] = readState(server, run_id)['viewed']
        if run['status'] == status:
            return run
        time.sleep(0.1)
    raise AssertionError(f'the run is still {run["status"]}: {run["message"]}')


def call(server: PageServer, name: str, body: dict[str, Any]) -> tuple[int, Any]:
    return request(server, 'POST', f'/api/{name}', headers={'X-Token': server.token}, body=body)


def request(
    server: PageServer,
    method: str,
    path: str,
    *,
    headers: dict[str, str],
    body: dict[str, Any] | None = None,
) -> tuple[int, Any]:
    connection = http.client.HTTPConnection('127.0.0.1', server.server_port, timeout=10)
    connection.request(method, path, None if body is None else json.dumps(body), headers)
    response = connection.getresponse()
    content = response.read()
    connection.close()
    is_json = response.headers['Content-Type'] == 'application/json'
    return response.status, json.loads(content) if is_json else content
