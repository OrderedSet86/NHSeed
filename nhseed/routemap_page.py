"""Build one HTML file from the viewer of gtnh-seedlib and the files of a routemap.

A browser can open the HTML file from the disk. The viewer reads the files of a routemap with `fetch()` and
`L.imageOverlay()`, and a browser blocks `fetch()` in a page from the disk. The HTML file therefore has the files of the
routemap in `script` elements, and a replacement for each of the two functions:

    <script type="application/json" data-file="dim0/veins.json">{"veins": [...]}</script>
    <script type="text/plain" data-file="dim0/base-blocks.png">data:image/png;base64,iVBORw0...</script>
"""

from __future__ import annotations

import base64
import re
from pathlib import Path


_EMBEDDED_FILES_SCRIPT = """
const readEmbedded = (url) => document.querySelector(`script[data-file="${url.split("/").slice(3).join("/")}"]`);
window.fetch = async (url) => {
  const file = readEmbedded(url);
  return { ok: file !== null, status: file ? 200 : 404, json: async () => JSON.parse(file.textContent) };
};
const createOverlay = L.imageOverlay;
L.imageOverlay = (url, ...rest) => createOverlay(readEmbedded(url).textContent, ...rest);
"""


def buildRoutemapPage(viewer_dir: Path, world_dir: Path) -> str:
    html = (viewer_dir / 'index.html').read_text(encoding='utf-8')
    # the link preview is about the published page of the viewer
    html = re.sub(r'<!--.*?-->|<meta (?:property="og:|name="twitter:)[^>]*>', '', html, flags=re.DOTALL)
    html = re.sub(
        r'<link rel="stylesheet" href="([^"?]+)[^>]*>',
        lambda link: f'<style>{_readStyle(viewer_dir / link[1])}</style>',
        html,
    )
    html = re.sub(
        r'<script src="([^"?]+)[^>]*></script>',
        lambda script: _readScript(viewer_dir / script[1]),
        html,
    )
    embedded = [_embedFile(path, world_dir) for path in sorted(world_dir.rglob('*')) if path.is_file()]
    return html.replace('<div id="map">', '\n'.join([*embedded, '<div id="map">']), 1)


def _readStyle(path: Path) -> str:
    # matches:
    # `url(images/layers.png)`
    # rejects:
    # `url(#default#VML)`
    return re.sub(
        r'url\(([\w/-]+\.png)\)',
        lambda image: f'url({_encodeImage(path.parent / image[1])})',
        path.read_text(encoding='utf-8'),
    )


def _readScript(path: Path) -> str:
    script = f'<script>{path.read_text(encoding="utf-8")}</script>'
    return f'{script}\n<script>{_EMBEDDED_FILES_SCRIPT}</script>' if path.name == 'leaflet.js' else script


def _embedFile(path: Path, world_dir: Path) -> str:
    name = path.relative_to(world_dir).as_posix()
    if path.suffix == '.png':
        return f'<script type="text/plain" data-file="{name}">{_encodeImage(path)}</script>'
    # `</script>` in a text of the JSON would end the element
    json_text = path.read_text(encoding='utf-8').replace('<', '\\u003c')
    return f'<script type="application/json" data-file="{name}">{json_text}</script>'


def _encodeImage(path: Path) -> str:
    return f'data:image/png;base64,{base64.b64encode(path.read_bytes()).decode()}'
