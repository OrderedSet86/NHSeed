"""Collect the rejected seeds that are closest to a match, and count the rejections of each filter."""

from __future__ import annotations

import bisect
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from nhseed import conditions, determinism, measures, ranking
from nhseed.vocabulary import (
    CheckedSeed,
    CheckOutcome,
    Condition,
    CovenCircleFilter,
    EnchantingTableFilter,
    FilterCheck,
    Finding,
    PrefilterFilter,
    Seed,
    SeedMatch,
    VillagePieceFilter,
    WaterFilter,
)


# the `kill` value of a row, in the order of the checks in Prefilter.java
_FILTER_KIND_BY_GATE: Mapping[str, type[PrefilterFilter]] = {
    'villagepiece': VillagePieceFilter,
    'witcherycircle': CovenCircleFilter,
    'enchant': EnchantingTableFilter,
    'water': WaterFilter,
}


def findLastGate(condition: Condition) -> str | None:
    """Return the `kill` value of a seed that passed the other site filters.

    The value is null when a site filter doesn't have a gate.
    """
    kinds = {type(entry) for entry in condition.prefilter_filters}
    if not kinds <= set(_FILTER_KIND_BY_GATE.values()):
        return None
    return next((gate for gate, kind in reversed(list(_FILTER_KIND_BY_GATE.items())) if kind in kinds), None)


class ClosestSeeds:
    def __init__(self, condition: Condition, max_seeds: int = 5) -> None:
        self._condition = condition
        self._max_seeds = max_seeds
        self._filters = conditions.listFilters(condition)
        # sorted, with the closest seed first
        self._ranked: list[CheckedSeed] = []
        # count of rejected seeds for each filter of `listFilters()`
        self.rejections = [0] * len(self._filters)

    def listSeeds(self) -> tuple[CheckedSeed, ...]:
        return tuple(self._ranked)

    def recordSites(self, row: Mapping[str, Any], dry_biomes: Collection[int]) -> None:
        if 'kill' in row:
            self._recordKill(row)
        elif 'spawn' in row:
            findings = [measures.measureRow(entry, row, dry_biomes) for entry in self._condition.prefilter_filters]
            self._recordFindings(SeedMatch(Seed(row['seed']), measures.readSpawn(row), ()), findings)

    def recordChests(self, candidate: SeedMatch, row: Mapping[str, Any]) -> None:
        if 'spawn' in row:
            self._recordFindings(candidate, measures.measureChests(self._condition, candidate.spawn, row))

    def recordReport(self, candidate: SeedMatch, report_path: Path) -> None:
        report = determinism.Report(report_path)
        findings = measures.measureReport(self._condition, candidate.spawn, report)
        self._recordFindings(measures.addHeights(candidate, report), findings)

    def _recordKill(self, row: Mapping[str, Any]) -> None:
        """The row of a killed seed has the value of the last check only."""
        gates = list(_FILTER_KIND_BY_GATE)
        if row['kill'] not in gates:
            return
        *passed_gates, last_gate = gates[: gates.index(row['kill']) + 1]
        checks = [FilterCheck(CheckOutcome.UNCHECKED, None)] * len(self._filters)
        for gate in passed_gates:
            passed_index = self._findGateFilter(gate)
            if passed_index is not None:
                checks[passed_index] = FilterCheck(CheckOutcome.PASSED, None)
        rejecting_index = self._findGateFilter(last_gate)
        if rejecting_index is None:
            return
        value = row.get('value')
        checks[rejecting_index] = self._checkFinding(rejecting_index, None if value is None else Finding(value, None))
        self.rejections[rejecting_index] += 1
        self._insert(CheckedSeed(Seed(row['seed']), None, tuple(checks)))

    def _findGateFilter(self, gate: str) -> int | None:
        """Return the index of the filter whose limit is the limit of the gate."""
        kind = _FILTER_KIND_BY_GATE[gate]
        indexes = [index for index, entry in enumerate(self._filters) if isinstance(entry, kind)]
        return min(indexes, key=lambda index: self._filters[index].limit.near_miss_value, default=None)

    def _recordFindings(self, candidate: SeedMatch, new_findings: list[Finding | None]) -> None:
        findings = [*candidate.findings, *new_findings]
        unchecked = [FilterCheck(CheckOutcome.UNCHECKED, None)] * (len(self._filters) - len(findings))
        checks = [self._checkFinding(index, finding) for index, finding in enumerate(findings)]
        rejecting_index = next(
            index for index in range(len(findings)) if ranking.isRejected(self._condition, findings[: index + 1])
        )
        self.rejections[rejecting_index] += 1
        self._insert(CheckedSeed(candidate.seed, candidate.spawn, (*checks, *unchecked)))

    def _checkFinding(self, index: int, finding: Finding | None) -> FilterCheck:
        if finding is None:
            return FilterCheck(CheckOutcome.NOT_FOUND, None)
        passed = ranking.insideLimit(self._filters[index].limit, finding.value)
        return FilterCheck(CheckOutcome.PASSED if passed else CheckOutcome.MISSED, finding)

    def _insert(self, checked: CheckedSeed) -> None:
        bisect.insort(self._ranked, checked, key=self._buildKey)
        del self._ranked[self._max_seeds :]

    def _buildKey(self, checked: CheckedSeed) -> tuple[int, float, Seed]:
        # The place is outside the scan. The scan ends near the limit, so the distance isn't known.
        NOT_FOUND_OVERSHOOT = 1.0
        failed = [
            (entry.limit, check)
            for entry, check in zip(self._filters, checked.checks, strict=True)
            if check.outcome is not CheckOutcome.PASSED
        ]
        overshoot = sum(
            NOT_FOUND_OVERSHOOT if check.finding is None else ranking.computeRatio(limit, check.finding.value) - 1
            for limit, check in failed
            if check.outcome is not CheckOutcome.UNCHECKED
        )
        return len(failed), overshoot, checked.seed
