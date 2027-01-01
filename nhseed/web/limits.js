"use strict";

/* Limits of a filter, and the order of the results. The order is the order of nhseed/ranking.py. */

function isDistance(filter) {
  return MEASURES[filter.measure].kind === "at_most";
}

/** Return the lowest and the highest value of the sliders. */
function readRange(filter) {
  return filter.wanted_items ? [0, filter.wanted_items.length] : MEASURES[filter.measure].range;
}

function readLimit(filter) {
  return filter.limit_blocks ?? filter.minimum;
}

function readBand(filter) {
  return filter.near_miss_blocks ?? filter.near_miss_minimum ?? readLimit(filter);
}

function readLimitKeys(filter) {
  return isDistance(filter) ? ["limit_blocks", "near_miss_blocks"] : ["minimum", "near_miss_minimum"];
}

function hasBand(filter) {
  return readBand(filter) !== readLimit(filter);
}

function computeRatio(filter, value) {
  // the scan doesn't have such a place
  if (value === null) return 1000;
  return isDistance(filter) ? value / readLimit(filter) : readLimit(filter) / Math.max(value, 0.001);
}

/** Return the ranked matches. A seed with more misses than `allowedMisses` is a near miss. */
function rankMatches({ filters, rankByLoot, allowedMisses }, matches) {
  const sum = (numbers) => numbers.reduce((total, number) => total + number, 0);
  return matches
    .map((match) => {
      const ratios = filters.map((filter, index) => computeRatio(filter, match.findings[index].value));
      const missedLimits = ratios.filter((ratio) => ratio > 1).length;
      return {
        ...match,
        missedLimits,
        isNearMiss: missedLimits > allowedMisses,
        overshoot: sum(ratios.map((ratio) => Math.max(0, ratio - 1))),
        ratioSum: sum(ratios),
      };
    })
    .sort((a, b) => a.isNearMiss - b.isNearMiss || a.missedLimits - b.missedLimits || (rankByLoot ? b.loot - a.loot : 0) || a.overshoot - b.overshoot || a.ratioSum - b.ratioSum);
}
