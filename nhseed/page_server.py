"""Serve the search page and the API of the page on 127.0.0.1.

JavaScript of any website in the player's browser can call 127.0.0.1 too. `PageServer` therefore rejects an API request
without the token of the page's address, and a request whose `Host` header isn't the address of the page.
"""

from __future__ import annotations

import json
import logging
import secrets
import sys
from collections.abc import Callable, Mapping
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import parse_qs, unquote, urlsplit

from nhseed.search_app import SearchApp
from nhseed.vocabulary import NhseedError


LOG = logging.getLogger(__name__)

_WEB_DIR = Path(__file__).with_name('web')
_CONTENT_TYPES = {
    '.html': 'text/html; charset=utf-8',
    '.css': 'text/css; charset=utf-8',
    '.js': 'text/javascript; charset=utf-8',
    '.png': 'image/png',
}
# bars and sliders of the page have `style` attributes
_PAGE_POLICY = "default-src 'self'; style-src 'self' 'unsafe-inline'"
_ROUTEMAPS_PATH = '/routemaps/'


class PageServer(ThreadingHTTPServer):
    daemon_threads = True
    # on Windows, SO_REUSEADDR allows a second bind of a port in use
    allow_reuse_address = sys.platform != 'win32'

    def __init__(self, app: SearchApp, port: int = 0) -> None:
        super().__init__(('127.0.0.1', port), _RequestHandler)
        self.app = app
        self.token = secrets.token_urlsafe(16)

    @property
    def host(self) -> str:
        return f'127.0.0.1:{self.server_port}'

    @property
    def url(self) -> str:
        return f'http://{self.host}/?token={self.token}'


class _RequestHandler(BaseHTTPRequestHandler):
    server: PageServer

    def do_GET(self) -> None:
        address = urlsplit(self.path)
        if address.path == '/api/setup':
            self._answer(lambda _: self.server.app.describeSetup())
        elif address.path == '/api/state':
            run_id = parse_qs(address.query).get('run', [''])[0]
            self._answer(lambda _: self.server.app.describeState(run_id))
        elif address.path.startswith(_ROUTEMAPS_PATH):
            self._sendRoutemap(address.path)
        else:
            self._sendFile('index.html' if address.path == '/' else address.path.removeprefix('/'))

    def do_POST(self) -> None:
        answer = _POST_ANSWERS.get(urlsplit(self.path).path)
        if answer is None:
            self._send(HTTPStatus.NOT_FOUND, b'', 'text/plain')
            return
        self._answer(lambda request: answer(self.server.app, request))

    def _answer(self, build_answer: Callable[[Mapping[str, Any]], object]) -> None:
        if self.headers.get('Host') != self.server.host or not secrets.compare_digest(
            self.headers.get('X-Token', '').encode(),
            self.server.token.encode(),
        ):
            self._send(HTTPStatus.FORBIDDEN, b'', 'text/plain')
            return
        try:
            request = json.loads(self.rfile.read(int(self.headers.get('Content-Length', 0))) or b'{}')
            self._sendJson(HTTPStatus.OK, build_answer(request))
        except NhseedError as exc:
            self._sendJson(HTTPStatus.CONFLICT, {'error': str(exc)})
        except (KeyError, TypeError, ValueError) as exc:
            LOG.warning('request.malformed', extra={'path': self.path, 'error': repr(exc)})
            self._sendJson(HTTPStatus.BAD_REQUEST, {'error': f'malformed request: {exc!r}'})

    def _sendFile(self, name: str) -> None:
        names = {path.name for path in _WEB_DIR.iterdir()}
        if self.headers.get('Host') != self.server.host:
            self._send(HTTPStatus.FORBIDDEN, b'', 'text/plain')
        elif name not in names:
            self._send(HTTPStatus.NOT_FOUND, b'', 'text/plain')
        else:
            path = _WEB_DIR / name
            self._send(HTTPStatus.OK, path.read_bytes(), _CONTENT_TYPES[path.suffix])

    def _sendRoutemap(self, raw_path: str) -> None:
        """Send the page of an address such as `/routemaps/<token>/69eaeada8872-RWG/42.html`.

        A link can't have the `X-Token` header, so the token is in the path.
        """
        # the scripts and the data are in the page
        ROUTEMAP_POLICY = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:"
        token, _, rest = unquote(raw_path).removeprefix(_ROUTEMAPS_PATH).partition('/')
        if self.headers.get('Host') != self.server.host or not secrets.compare_digest(
            token.encode(),
            self.server.token.encode(),
        ):
            self._send(HTTPStatus.FORBIDDEN, b'', 'text/plain')
            return
        folder_name, _, page_name = rest.partition('/')
        path = self.server.app.findRoutemapPage(folder_name, page_name)
        if path is None:
            self._send(HTTPStatus.NOT_FOUND, b'', 'text/plain')
        else:
            self._send(HTTPStatus.OK, path.read_bytes(), _CONTENT_TYPES['.html'], policy=ROUTEMAP_POLICY)

    def _sendJson(self, status: HTTPStatus, answer: object) -> None:
        self._send(status, json.dumps(answer).encode(), 'application/json')

    def _send(self, status: HTTPStatus, body: bytes, content_type: str, *, policy: str = _PAGE_POLICY) -> None:
        self.send_response(status)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Security-Policy', policy)
        self.send_header('Referrer-Policy', 'no-referrer')
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        LOG.debug('request', extra={'line': format % args})


class PostAnswer(Protocol):
    def __call__(self, app: SearchApp, request: Mapping[str, Any], /) -> object: ...


_POST_ANSWERS: Mapping[str, PostAnswer] = {
    '/api/estimate': lambda app, request: app.estimate(
        request['conditions'],
        request['instance'],
        request['worldType'],
    ),
    '/api/start': lambda app, request: app.start(request['condition'], request),
    '/api/allow-miss': lambda app, request: app.allowMiss(request['id'], request),
    '/api/resume': lambda app, request: app.resume(request['id'], request, int(request.get('moreSeeds', 0))),
    '/api/stop': lambda app, _: app.stop(),
    '/api/reserve': lambda app, request: app.changeReserve(float(request['reserveGb'])),
    '/api/routemap': lambda app, request: app.makeRoutemap(request),
    '/api/stop-routemap': lambda app, _: app.stopRoutemap(),
    '/api/star': lambda app, request: app.star(request['id'], request['seed'], starred=bool(request['starred'])),
}
