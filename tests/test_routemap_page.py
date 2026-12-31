"""Test the HTML file of a routemap."""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser
from pathlib import Path

from nhseed import determinism, routemap_page


def testPageHasTheRoutemapAndDoesNotLoadFiles(tmp_path: Path) -> None:
    meta = {'seed': 1, 'caveats': ['a </script><script>alert(1)</script> & <!-- text']}
    (tmp_path / 'dim0').mkdir()
    (tmp_path / 'meta.json').write_text(json.dumps(meta))
    (tmp_path / 'dim0' / 'base-blocks.png').write_bytes(b'\x89PNG')
    page = routemap_page.buildRoutemapPage(determinism.VIEWER_DIR, tmp_path)

    parser = _ElementParser()
    parser.feed(page)
    assert json.loads(parser.embedded['meta.json']) == meta
    assert parser.embedded['dim0/base-blocks.png'] == 'data:image/png;base64,iVBORw=='
    assert parser.loaded_files == []
    assert re.findall(r'url\((?!data:|#)', page) == []


class _ElementParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.embedded: dict[str, str] = {}
        self.loaded_files: list[str] = []
        self._name: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        self._name = attributes.get('data-file')
        self.loaded_files += [str(attributes[name]) for name in ('src', 'href') if name in attributes]

    def handle_data(self, data: str) -> None:
        if self._name is not None:
            self.embedded[self._name] = self.embedded.get(self._name, '') + data
            self._name = None
