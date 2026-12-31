"""Check a corpus with the presets.

Modes:
    halves  the pass rate of each preset on one half of the corpus is inside the Wilson interval of the other half
    gates   a prefilter run with the gates of a preset passes the same seeds as the corpus

The rate of the other half has a random error too, so more than 5% of the presets are outside a 95% interval by chance.
The `gates` mode starts servers from the template of the sweep, and writes the rows to `--out`.

Usage:
    $ uv run python spikes/phase3/check_corpus.py halves CORPUS
    $ uv run python spikes/phase3/check_corpus.py gates CORPUS --instance GT_New_Horizons_2.9.2_Java_17-26 \\
          --world-type RWG2_CONTINENTS --sweep SWEEP_FOLDER --out FOLDER --seeds 2000 --servers 3

Exit codes:
    0  each preset passes
    1  a preset fails
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

from nhseed import conditions, corpus, determinism, estimates, measures, search_folder, server_files
from nhseed.corpus import Corpus
from nhseed.vocabulary import Condition, PrefilterBatch, PrefilterStage, Seed, ServerSpec
from nhseed.workers import PrefilterWorker


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('mode', choices=['halves', 'gates'])
    parser.add_argument('corpus', type=Path)
    parser.add_argument('--instance')
    parser.add_argument('--world-type')
    parser.add_argument('--sweep', type=Path)
    parser.add_argument('--out', type=Path)
    parser.add_argument('--seeds', type=int, default=2000)
    parser.add_argument('--servers', type=int, default=1)
    args = parser.parse_args()
    calibration = corpus.readCorpus(args.corpus)
    presets = [conditions.readCondition(path.stem) for path in sorted(conditions.PRESETS_DIR.glob('*.json'))]
    if args.mode == 'halves':
        results = [halvesAgree(calibration, preset) for preset in presets]
    else:
        results = runGates(calibration, presets, args)
    return 0 if all(results) else 1


def halvesAgree(calibration: Corpus, condition: Condition) -> bool:
    inside_limits = corpus.checkPrefilterFilters(calibration, condition).inside_limits
    first, second = np.array_split(inside_limits, 2)
    rate = estimates.estimatePassRate(int(first.sum()), len(first))
    agrees = bool(rate.low <= second.mean() <= rate.high)
    print(
        f'{condition.name:<22} {first.sum()} and {second.sum()} of {len(first)}, '
        f'interval {rate.low:.4f} to {rate.high:.4f}, other half {second.mean():.4f}: {"ok" if agrees else "OUTSIDE"}',
    )
    return agrees


def runGates(calibration: Corpus, presets: list[Condition], args: argparse.Namespace) -> list[bool]:
    java = determinism.findJava(determinism.findInstance(args.instance))
    seeds = tuple(Seed(seed) for seed in calibration.seeds[: args.seeds].tolist())
    args.out.mkdir(parents=True, exist_ok=True)
    waiting = list(presets)
    running: dict[int, tuple[Condition, PrefilterWorker]] = {}
    results = []
    while waiting or running:
        for slot, (condition, worker) in list(running.items()):
            if not worker.server.running():
                results.append(gatesAgree(calibration, condition, worker, args.out))
                del running[slot]
        booted = all(worker.server.progress_path.exists() for _, worker in running.values())
        if waiting and booted and len(running) < args.servers:
            slot = next(slot for slot in range(args.servers) if slot not in running)
            server_dir = args.sweep / 'servers' / f'worker-{slot}'
            server_files.copyTemplate(args.sweep / 'servers', server_dir)
            spec = ServerSpec(java, server_dir, args.world_type, 25700 + slot * 20)
            condition = waiting.pop(0)
            batch = PrefilterBatch(
                PrefilterStage.SITES,
                args.out / f'{condition.name}.txt',
                args.out / f'{condition.name}.jsonl',
                seeds,
            )
            batch.seeds_path.write_text('\n'.join(map(str, seeds)) + '\n', encoding='utf-8')
            properties = measures.buildPrefilterProperties(condition, PrefilterStage.SITES)
            running[slot] = condition, PrefilterWorker(slot, spec, batch, properties, args.out)
        time.sleep(1)
    return results


def gatesAgree(
    calibration: Corpus,
    condition: Condition,
    worker: PrefilterWorker,
    out_dir: Path,
) -> bool:
    inside_bands = corpus.checkPrefilterFilters(calibration, condition).inside_bands
    in_corpus = dict(zip(calibration.seeds.tolist(), inside_bands.tolist(), strict=True))
    dry_biomes = search_folder.parseDryBiomes(out_dir / 'biomes.json')
    rows = {row['seed']: row for row in worker.readNewRows()}
    passed = {seed for seed, row in rows.items() if measures.matchRow(condition, row, dry_biomes) is not None}
    different = [seed for seed in rows if (seed in passed) != in_corpus[seed]]
    print(
        f'{condition.name:<22} {len(rows)} seeds, {len(passed)} pass the gates, {len(different)} differ, '
        f'{worker.readRunTime()}',
        flush=True,
    )
    for seed in different[:10]:
        print(f'    {seed}: gates {seed in passed}, corpus {in_corpus[seed]}, row {str(rows[seed])[:120]}')
    return not worker.unfinished_seeds and not different


if __name__ == '__main__':
    sys.exit(main())
