"""Test the item list parser of the page in Node.js."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path
from typing import Any

import pytest

import nhseed


WEB_DIR = Path(nhseed.__file__).with_name('web')
PAGE_SCRIPTS = ('items.js', 'catalogue.js', 'limits.js', 'item_list.js')

pytestmark = pytest.mark.skipif(shutil.which('node') is None, reason='Node.js is not installed')


@pytest.mark.parametrize(
    'line',
    [
        'Diamond,5',
        'diamond, 5',
        '"Diamond","5"',
        'Diamond\t5',
        'Diamond;5',
        'Diamond: 5',
        'Diamond x5',
        'diamonds: 5',
        '5 Diamond',
        '5x Diamond',
        '- 5 Diamond',
        'minecraft:diamond:0,5',
    ],
)
def testAmountCanBeOnEachSideOfTheName(line: str) -> None:
    assert parseItemList(line) == {
        'wantedItems': [{'name': 'Diamond', 'items': ['minecraft:diamond:0'], 'minimum': 5}],
        'errors': [],
    }


def testEachItemOfThePageRoundTrips() -> None:
    script = """
        const wanted = ITEM_CHOICES.map(({ title, value }, index) =>
          ({ name: title, items: value, minimum: index + 1 }));
        const parsed = parseItemList(formatItemList(wanted));
        const isSame = ({ name, items, minimum }, index) =>
          name === wanted[index].name && minimum === wanted[index].minimum && isSameValue(items, wanted[index].items);
        [parsed.errors, parsed.wantedItems.length === wanted.length, parsed.wantedItems.every(isSame)]
    """
    assert runPageScript(script) == [[], True, True]


def testLinesWithoutAnItemAreSkipped() -> None:
    parsed = parseItemList('```csv\nitem,amount\n\n# plates\nDiamond\n1x Copper Wire\nDiamond,2\n```')
    amounts = {item['name']: item['minimum'] for item in parsed['wantedItems']}
    assert amounts == {'Diamond': 3, '1x Copper Wire': 1}
    assert parsed['errors'] == []


def testUnknownItemHasASuggestion() -> None:
    parsed = parseItemList('Diamond,1\nLarge Obzinite Plates,2')
    assert len(parsed['errors']) == 1
    assert parsed['errors'][0].startswith('Line 2: no item "Large Obzinite Plates"')
    assert 'Obzinite Large Plate' in parsed['errors'][0]


def testAmountOfZeroIsAnError() -> None:
    assert len(parseItemList('Diamond,0')['errors']) == 1


def parseItemList(text: str) -> dict[str, list[Any]]:
    parsed = runPageScript(f'parseItemList({json.dumps(text)})')
    assert isinstance(parsed, dict)
    return parsed


def runPageScript(expression: str) -> object:
    """Return the value of the last expression of the script."""
    page = '\n'.join((WEB_DIR / name).read_text(encoding='utf-8') for name in PAGE_SCRIPTS)
    script = f'console.log(JSON.stringify(require("vm").runInThisContext({json.dumps(page + expression)})))'
    completed = subprocess.run(['node', '-'], input=script, capture_output=True, text=True, check=True, timeout=60)
    value: object = json.loads(completed.stdout)
    return value
