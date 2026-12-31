"""Write the files of a routemap in place of `nhseed/routemap_worker.py`.

The behaviour depends on the seed:

    1            the routemap is finished
    2            the child process stops with an error message
    other seeds  the child process runs until stdin closes

Usage:
    $ python stub_routemap_worker.py WORKING_DIR SEED
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def main() -> int:
    working_dir, seed = Path(sys.argv[1]), int(sys.argv[2])
    (working_dir / 'prefilter.log').touch()
    (working_dir / 'dim0').mkdir()
    (working_dir / 'dim0' / 'probe.log').touch()
    (working_dir / 'dim0' / 'probe.progress.json').write_text(json.dumps({'done': 30, 'total': 40}))
    print('  dim 0 (overworld): generating radius 60', flush=True)
    if seed == 1:
        (working_dir / '1.html').write_text('<title>Route map</title>')
        return 0
    if seed == 2:
        print('error: dim 0 produced no report', flush=True)
        return 2
    sys.stdin.buffer.read()
    return 1


if __name__ == '__main__':
    sys.exit(main())
