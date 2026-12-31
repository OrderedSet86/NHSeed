"""Format the results and the estimate of a search for a terminal.

    7 of 200 seeds match smeltery-and-clay (3.5% of the seeds, 1.71% to 7.05%), and 5 seeds are near misses

                    seed          spawn  smeltery                            clay blocks
    -2685685498927118287     188,  -475  12 blocks at 195, -485              2740
     1873655863560919947     -16,   -10  313 blocks at 53, 295 (limit 300)   3398

                    seed          spawn       loot  smeltery  ...
     -624578189900944776      64,    67    201,481  74 blocks at 82, 139  ...

    smeltery-and-water, from the values of 3000 random seeds
    inside the limits: 7.37% of the seeds, 6.49% to 8.36%
    full generation:   9.13% of the seeds, 8.15% to 10.2%
    time per match:    11 s to 15 s on one server

Two percentages with `to` are the ends of a 95% interval. The `loot` column is in the text when the condition has
`rank_by_loot`.
"""

from __future__ import annotations

import math

from nhseed import conditions, estimates, ranking
from nhseed.corpus import PassCounts
from nhseed.estimates import PassRate
from nhseed.search_folder import SearchFolder
from nhseed.vocabulary import Condition, Finding, Limit, LimitKind, SearchSpeed, SearchSummary


def formatResults(folder: SearchFolder, summary: SearchSummary) -> str:
    CELL_WIDTH = 34
    condition = folder.condition
    filters = conditions.listFilters(condition)
    inside_limits = [match for match in summary.matches if not ranking.buildRankKey(condition, match).missed_limits]
    rate = estimates.estimatePassRate(len(inside_limits), len(folder.seeds))
    lines = [
        f'{len(inside_limits)} of {len(folder.seeds)} seeds match {condition.name} ({_formatRate(rate)}), '
        f'and {len(summary.matches) - len(inside_limits)} seeds are near misses',
    ]
    if summary.matches:
        labels = '  '.join(f'{entry.label:<{CELL_WIDTH}}' for entry in filters)
        loot_label = '' if condition.loot_ranking is None else f'{"loot":>9}  '
        lines += ['', f'{"seed":>20}  {"spawn":>13}  {loot_label}{labels}'.rstrip()]
    for match in summary.matches:
        cells = '  '.join(
            f'{_formatFinding(entry.limit, finding):<{CELL_WIDTH}}'
            for entry, finding in zip(filters, match.findings, strict=True)
        )
        loot = '' if condition.loot_ranking is None else f'{match.loot_value:>9,.0f}  '
        lines.append(f'{match.seed:>20}  {match.spawn.x:>6},{match.spawn.z:>6}  {loot}{cells}'.rstrip())
    if summary.failed_seeds:
        lines += ['', f'full generation failed for {len(summary.failed_seeds)} seeds. See {folder.path}/failures.jsonl']
    return '\n'.join(lines)


def formatEstimate(condition: Condition, counts: PassCounts, speed: SearchSpeed) -> str:
    match_rate = estimates.estimatePassRate(counts.inside_limits, counts.seeds)
    generated_rate = estimates.estimatePassRate(counts.inside_bands, counts.seeds)
    lines = [
        f'{condition.name}, from the values of {counts.seeds} random seeds',
        f'inside the limits: {_formatRate(match_rate)}',
        f'full generation:   {_formatRate(generated_rate)}',
    ]
    if counts.labels_without_data:
        labels = ', '.join(counts.labels_without_data)
        lines.append(f'not enough data for {labels}. The rates are for the other filters')
        return '\n'.join(lines)
    if speed.prefilter_seconds_per_seed is None or speed.warm_seconds_per_seed is None:
        lines.append('time per match:    unknown until the first search finishes on this computer')
        return '\n'.join(lines)

    time = estimates.estimateMatchTime(
        match_rate,
        counts.inside_bands / counts.seeds,
        speed.prefilter_seconds_per_seed,
        speed.warm_seconds_per_seed,
    )
    shortest = _formatDuration(time.shortest_seconds)
    longest = _formatDuration(time.longest_seconds)
    lines.append(f'time per match:    {shortest} to {longest} on one server')
    return '\n'.join(lines)


def _formatFinding(limit: Limit, finding: Finding) -> str:
    match limit.kind:
        case LimitKind.AT_MOST:
            text, limit_text = f'{finding.value:.0f} blocks', f'limit {limit.value}'
        case LimitKind.AT_LEAST:
            text, limit_text = f'{finding.value:.0f}', f'minimum {limit.value}'
    if finding.position is not None:
        text += f' at {finding.position.x}, {finding.position.z}'
    return text if ranking.insideLimit(limit, finding.value) else f'{text} ({limit_text})'


def _formatRate(rate: PassRate) -> str:
    if rate.passes == 0:
        return f'at most {_formatShare(rate.high)} of the seeds'
    return (
        f'{_formatShare(rate.passes / rate.seeds)} of the seeds, {_formatShare(rate.low)} to {_formatShare(rate.high)}'
    )


def _formatShare(share: float) -> str:
    return f'{share * 100:.3g}%'


def _formatDuration(seconds: float) -> str:
    if math.isinf(seconds):
        return 'an unknown time'
    if seconds < 120:
        return f'{seconds:.0f} s'
    return f'{seconds / 60:.0f} min' if seconds < 7200 else f'{seconds / 3600:.1f} h'
