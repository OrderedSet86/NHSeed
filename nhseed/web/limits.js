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
  return isDistance(filter) ? value / readLimit(filter) : readLimit(filter) / Math.max(value, 0.001);
}

/** Return the ranked matches. A seed outside a tightened limit is a near miss. */
function rankMatches({ filters, rankByLoot }, matches) {
  const sum = (numbers) => numbers.reduce((total, number) => total + number, 0);
  return matches
    .map((match) => {
      const ratios = filters.map((filter, index) => computeRatio(filter, match.findings[index].value));
      return {
        ...match,
        missedLimits: ratios.filter((ratio) => ratio > 1).length,
        overshoot: sum(ratios.map((ratio) => Math.max(0, ratio - 1))),
        ratioSum: sum(ratios),
      };
    })
    .sort((a, b) => a.missedLimits - b.missedLimits || (rankByLoot ? b.loot - a.loot : 0) || a.overshoot - b.overshoot || a.ratioSum - b.ratioSum);
}
