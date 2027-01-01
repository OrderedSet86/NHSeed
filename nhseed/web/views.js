"use strict";

/* Each function returns the HTML of one part of the page. Text from the player, a file, or the pack goes through
   escapeHtml(). */

const USUAL_BOOT_SECONDS = 90;

/// text

function escapeHtml(text) {
  return String(text).replace(/[&<>"']/g, (letter) => `&#${letter.charCodeAt(0)};`);
}

function formatCount(count) {
  return Math.round(count).toLocaleString("en-US");
}

function formatOneIn(share) {
  // 10 in 10 would be a promise
  if (share > 0.4) return `${Math.min(9, Math.round(share * 10))} in 10`;
  const seeds = 1 / share;
  const unit = seeds < 20 ? 1 : 10 ** (Math.floor(Math.log10(seeds)) - 1);
  return `1 in ${formatCount(Math.round(seeds / unit) * unit)}`;
}

function formatDuration(seconds) {
  if (!Number.isFinite(seconds)) return "an unknown time";
  if (seconds < 90) return `${Math.max(1, Math.round(seconds))} s`;
  if (seconds < 5400) return `${Math.round(seconds / 60)} min`;
  return seconds < 172800 ? `${(seconds / 3600).toFixed(1).replace(".0", "")} h` : `${Math.round(seconds / 86400)} days`;
}

function formatRange(shortest, longest) {
  if (!Number.isFinite(longest)) return `${formatDuration(shortest)} or longer`;
  const [from, to] = [formatDuration(shortest), formatDuration(longest)];
  const [fromNumber, fromUnit] = from.split(" ");
  return from === to ? from : `${fromUnit === to.split(" ")[1] ? fromNumber : from} to ${to}`;
}

const PLURALS = { match: "matches", "near miss": "near misses" };

function pluralize(count, noun) {
  return `${formatCount(count)} ${count === 1 ? noun : (PLURALS[noun] ?? `${noun}s`)}`;
}

function describeLimit(filter) {
  const limit = formatCount(readLimit(filter));
  return isDistance(filter) ? `≤ ${limit}` : `${limit}+`;
}

function renderLimitInput(filter, index, role, value, label) {
  const [before, after] = isDistance(filter) ? ["≤", ""] : ["", "+"];
  return `<label class="filter-limit"><span aria-hidden="true">${before}</span><input type="number" min="1" id="${role}-number-${index}" data-limit="${role}" data-index="${index}" value="${value}" aria-label="${escapeHtml(label)}"><span aria-hidden="true">${after}</span></label>`;
}

/** Return the class of a slider or a bar. An amount has a wedge, and a distance starts at the spawn point. */
function readScale(filter) {
  return isDistance(filter) ? "distance" : "quantity";
}

function renderTrack(filter, range, inputs) {
  return `<div class="track ${readScale(filter)}" style="${computeTrackStyle(filter, range)}">${isDistance(filter) ? drawSpawnMark() : ""}${inputs}</div>`;
}

function describeMeasured(filter, rejected = 0) {
  const { measured, hint } = MEASURES[filter.measure];
  const area = filter.radius_chunks === undefined ? "" : ` ${formatArea(filter.radius_chunks)}`;
  const listed = filter.wanted_items ? `of ${filter.wanted_items.length} ` : "";
  return `<p class="measured" title="${hint}">${listed}${filter.one_chest ? "in one chest inside" : measured}${area}${rejected ? ` · rejected ${formatCount(rejected)}` : ""}</p>`;
}

function explainLimit(filter) {
  const { unit } = MEASURES[filter.measure];
  return `${nameFilter(filter)}, ${isDistance(filter) ? "within" : "at least"} ${formatCount(readLimit(filter))} ${unit}`;
}

function drawFilterIcon(filter, size, place) {
  return drawIcon(filter.measure, findNamedChoice(filter)?.icon ?? (filter.measure === "village_piece" ? "smeltery" : undefined), size, place);
}

/// controls

function renderButton(action, text, { value = "", style = "", attributes = "" } = {}) {
  return `<button type="button" id="${action}-${escapeHtml(value)}" class="${style}" data-action="${action}" data-value="${escapeHtml(value)}" ${attributes}>${text}</button>`;
}

function renderDisclosure(panel, text, open) {
  return renderButton("toggle-panel", `${text} ${drawSymbol("chevron")}`, { value: panel, style: "link", attributes: `aria-expanded="${open}"` });
}

function renderNotice(kind, title, buttons = "", detail = "") {
  return `<div class="notice ${kind}">${drawSymbol("warning")}<div><b>${title}</b>${detail ? `<p>${detail}</p>` : ""}</div>${buttons ? `<div class="buttons">${buttons}</div>` : ""}</div>`;
}

/// header

function renderHeader(ui) {
  const brand = `<span class="brand"><img src="icon.png" width="32" height="32" alt=""> Seed Search</span>`;
  if (!ui.instance) return brand;
  const active = findActive(ui);
  const tab = (view, text) => renderButton("open-view", text, { value: view, style: "tab", attributes: ui.view === view ? 'aria-current="page"' : "" });
  const progress = active ? ` <span class="tab-progress">${computePercent(active)}%</span>` : "";
  // a routemap takes long, so the state is in the header of each view
  const routemapState = ui.routemap ? ` <span class="${ui.routemap.status === "failed" ? "missed" : "tab-progress"}">${describeRoutemapState(ui.routemap)}</span>` : "";
  return `${brand}<nav>${tab("setup", "New")}${tab("runs", `Runs${progress}`)}${tab("routemaps", `Routemap${routemapState}`)}</nav>
    ${renderButton("open-view", `${escapeHtml(ui.instance.packVersion ?? "")} ${nameWorldType(ui.worldType)}`, { value: "instances", style: "instance", attributes: `title="${escapeHtml(ui.instance.name)}, ${escapeHtml(ui.worldType)}"` })}`;
}

function describeRoutemapState({ status, share }) {
  return { finished: "ready", failed: "failed" }[status] ?? `${Math.floor(share * 100)}%`;
}

function nameWorldType(worldType) {
  return escapeHtml(WORLD_TYPES[worldType] ?? worldType);
}

function findActive(ui) {
  return ui.runs.find((run) => run.status === "running") ?? null;
}

/* A generated world takes many times longer than a fast check, so a share of the seeds isn't a share of the time. */
function estimateShareDone({ status, checked, seeds, elapsedSeconds, secondsLeft }) {
  if (status === "finished") return 1;
  const share = secondsLeft === null ? checked / Math.max(1, seeds) : elapsedSeconds / (elapsedSeconds + secondsLeft);
  return Math.min(share, 0.99);
}

function computePercent(run) {
  return Math.floor(estimateShareDone(run) * 100);
}

function renderBanner(ui) {
  if (ui.disconnected) return renderNotice("bad", "App closed. Click Play in Prism to continue");
  return ui.error ? renderNotice("bad", escapeHtml(ui.error), renderButton("dismiss-error", drawSymbol("close"), { style: "icon-button", attributes: 'aria-label="Dismiss"' })) : "";
}

/// instances

function renderInstances(ui) {
  if (ui.setup.instances.length === 0) {
    return `<div class="page"><h1>No GTNH instance found</h1><p class="lead">Import GTNH in Prism and start it once.</p><div class="buttons">${renderButton("reload-setup", "Look again", { style: "primary" })}</div></div>`;
  }
  return `<div class="page"><h1>Choose your GTNH</h1><ul class="rows">${ui.setup.instances.map((instance, index) => renderInstance(instance, index, ui)).join("")}</ul></div>`;
}

function renderInstance(instance, index, ui) {
  const chosen = ui.instance?.name === instance.name;
  const usable = instance.packVersion !== null;
  const worldType = ui.listedTypes[instance.name] ?? (chosen ? ui.worldType : instance.worldTypes[0]);
  const warnings = [
    usable ? "" : "The name of the instance has no pack version, such as 2.9.2",
    instance.fixMod ? "" : "Needs the gtnhdeterminism mod, or your worlds will differ from the results",
    instance.supportsCoven ? "" : "gtnhdeterminism is too old for coven circles",
    instance.corpora.includes(worldType) ? "" : "No odds",
  ].filter(Boolean);
  const pickStyle = warnings.length ? "primary" : "primary good";
  return `<li class="instance-row"><div><h2>${escapeHtml(instance.name)}</h2>${warnings.map((warning) => `<p class="warning">${drawSymbol("warning")} ${warning}</p>`).join("")}</div>
    ${renderWorldTypes(`world-type-${index}`, instance.worldTypes, worldType)}
    ${renderButton("pick-instance", chosen ? "Keep" : "Use", { value: index, style: usable && !chosen ? pickStyle : "", attributes: usable ? "" : "disabled" })}</li>`;
}

function renderWorldTypes(id, types, chosenType) {
  return `<select id="${id}" aria-label="World type" ${types.length === 1 ? "disabled" : ""}>${types.map((type) => `<option value="${escapeHtml(type)}" title="${escapeHtml(type)}" ${type === chosenType ? "selected" : ""}>${nameWorldType(type)}</option>`).join("")}</select>`;
}

/// condition

function renderSetupSide(ui) {
  const { condition } = ui;
  const loot = `<label class="check" title="The seeds with the most valuable village and dungeon chests are first"><input type="checkbox" id="rank-by-loot" data-rank-by-loot="1" ${condition.rankByLoot ? "checked" : ""}> Sort by loot value</label>`;
  return `<div class="side-head"><input id="condition-title" class="title-input" aria-label="Name of the condition" placeholder="Name" value="${escapeHtml(condition.title)}">${renderButton("open-presets", "Presets")}</div>
    ${condition.filters.length ? `<ul class="filters">${condition.filters.map((filter, index) => renderFilter(filter, index, ui)).join("")}</ul>${loot}` : ""}
    ${renderButton("open-filters", `${drawSymbol("plus")} Filter`, { style: "wide", attributes: 'aria-label="Add a filter"' })}`;
}

/** Return why the sample seeds can't have odds for the filter. */
function renderFilter(filter, index, ui) {
  const open = ui.openFilter === index;
  const outdated = filter.measure === "coven_circle" && !ui.instance.supportsCoven;
  const name = escapeHtml(nameFilter(filter));
  const estimate = findEstimate(ui, { filters: [filter] });
  const odds = outdated ? `<span class="warning" title="Needs a newer gtnhdeterminism mod">${drawSymbol("warning")}</span>`
    : estimate?.kind === "full" ? `<span class="soft" title="Seeds that pass this filter alone">${estimate.rate.share ? formatOneIn(estimate.rate.share) : "Not seen"}</span>` : "";
  return `<li class="filter ${open ? "open" : ""}" data-filter="${index}" id="filter-${index}">
    <div class="filter-head">${renderButton("toggle-filter", `${drawFilterIcon(filter, 32)}<span>${name}</span>`, { value: index, style: "filter-name", attributes: `aria-expanded="${open}" title="${name}"` })}${odds}
      ${renderLimitInput(filter, index, "limit", readLimit(filter), explainLimit(filter))}
      ${renderButton("toggle-filter", drawSymbol("chevron"), { value: `${index}-options`, style: "icon-button", attributes: `aria-expanded="${open}" aria-label="Options of ${name}"` })}</div>
    ${describeMeasured(filter)}${renderLimitSlider(filter, index)}${open ? renderFilterOptions(filter, index) : ""}</li>`;
}

/** The second handle is the edge of the near-miss band. */
function renderLimitSlider(filter, index) {
  const [low, high] = readRange(filter);
  const { step } = MEASURES[filter.measure];
  const slider = (role, value, label) => `<input type="range" class="${role}" min="${low}" max="${high}" step="${step}" value="${value}" data-limit="${role}" data-index="${index}" id="${role}-slider-${index}" aria-label="${label}">`;
  return renderTrack(filter, [low, high], (hasBand(filter) ? slider("band", readBand(filter), "Edge of the near misses") : "") + slider("limit", readLimit(filter), "Limit"));
}

function computeTrackStyle(filter, [low, high]) {
  const place = (value) => `${(Math.min(1, Math.max(0, (value - low) / (high - low))) * 100).toFixed(1)}%`;
  const [limit, band] = [place(readLimit(filter)), place(readBand(filter))];
  return isDistance(filter) ? `--from:0%;--to:${limit};--near-from:${limit};--near-to:${band}` : `--from:${limit};--to:100%;--near-from:${band};--near-to:${limit}`;
}

function renderFilterOptions(filter, index) {
  const fields = MEASURES[filter.measure].options.map((option) => {
    const { field, label, choices, searched } = option;
    if (searched) return renderButton("open-items", `<span>${escapeHtml(nameFilter(filter))}</span>${drawSymbol("search")}`, { value: index, style: "wide picker", attributes: `aria-label="Item: ${escapeHtml(nameFilter(filter))}" title="Search the items"` });
    if (!choices) return `<label class="check"><input type="checkbox" data-flag="${field}" data-index="${index}" id="${field}-${index}" ${filter[field] ? "checked" : ""}> ${label}</label>`;
    const chosen = findChoice(filter, option);
    // a condition from a file can have a value that isn't a choice of the page
    const other = chosen < 0 ? `<option value="-1" selected>${escapeHtml(filter.label ?? String(filter[field]))}</option>` : "";
    return `<select data-choice="${field}" data-index="${index}" id="${field}-${index}" aria-label="${label}">${other}${choices.map(({ title }, position) => `<option value="${position}" ${position === chosen ? "selected" : ""}>${escapeHtml(title)}</option>`).join("")}</select>`;
  }).join("");
  const edge = hasBand(filter) ? renderLimitInput(filter, index, "band", readBand(filter), "Edge of the near misses") : "";
  const list = filter.wanted_items ? renderButton("open-item-list", "Edit list", { value: index, style: "wide", attributes: `title="${escapeHtml(filter.wanted_items.map(({ name, minimum }) => `${minimum} ${name}`).join("\n"))}"` }) : "";
  return `<div class="filter-options">${list}${fields}<div class="band-row"><label class="check"><input type="checkbox" class="near" data-band-toggle="${index}" id="band-toggle-${index}" ${hasBand(filter) ? "checked" : ""}> Near misses</label>${edge}</div>
    ${renderButton("remove-filter", "Remove", { value: index, style: "link remove" })}</div>`;
}

/// setup

function renderSetup(ui) {
  const { condition } = ui;
  if (condition.filters.length === 0) return `<div class="stack"><h1>What should the seed have?</h1>${renderPresetList(ui)}</div>`;
  const estimate = findEstimate(ui, condition);
  const map = condition.filters.some(isDistance) ? `<figure>${drawSeedMap(condition, null)}</figure>` : "";
  return `<div class="setup"><div class="stack"><div>${renderOdds(estimate, condition, ui)}</div>${renderStartPanel(estimate, ui)}</div><div class="stack">${map}</div></div>`;
}

function describeOdds(estimate) {
  if (estimate?.kind !== "full") return "Odds unknown";
  return estimate.rate.share ? `About ${formatOneIn(estimate.rate.share)}` : "No match in the samples";
}

function renderOdds(estimate, condition, ui) {
  if (!estimate || estimate.kind === "no_corpus" || estimate.kind === "none") return `<h1>${describeOdds(estimate)}</h1>`;
  const { rate } = estimate;
  const range = rate.share ? `The real odds are likely between ${formatOneIn(rate.high)} and ${formatOneIn(rate.low)}` : `Likely rarer than ${formatOneIn(rate.high)}`;
  if (estimate.kind === "full") return `<h1 title="${range}">${describeOdds(estimate)}${rate.share ? " seeds" : ""}</h1>`;
  const unknown = condition.filters.filter((filter) => findEstimate(ui, { filters: [filter] })?.kind !== "full");
  const icons = unknown.map((filter) => `<span title="${escapeHtml(nameFilter(filter))}">${drawFilterIcon(filter, 24)}</span>`).join("");
  const others = rate.share ? `about ${formatOneIn(rate.share)} seeds without` : "no match in the samples without";
  return `<h1>${describeOdds(estimate)}</h1><p class="lead unknown" title="${range}">${others} ${icons}</p>`;
}

function countServers({ settings, freeRamGb, setup }) {
  return Math.max(0, Math.min(settings.servers, Math.floor((freeRamGb - settings.reserveGb) / setup.computer.serverRamGb)));
}

/** Return the time per seed on the servers of the settings, or null before a search with these kinds of filters. */
function computeSecondsPerSeed(estimate, ui) {
  if (!estimate?.speed.prefilter) return null;
  const { speed } = estimate;
  return (speed.prefilter + (estimate.generatedShare ?? 0) * (speed.warm ?? 0)) / Math.max(1, countServers(ui));
}

function describeSearchTime(estimate, secondsPerSeed, seeds) {
  const boots = (estimate.speed.boot ?? USUAL_BOOT_SECONDS) * (estimate.generatedShare ? 2 : 1);
  const time = formatDuration(boots + seeds * secondsPerSeed);
  return estimate.kind === "full" ? time : `Over ${time}`;
}

function renderForecast(estimate, ui) {
  const { settings, setup } = ui;
  if (countServers(ui) === 0) return `<p class="warning">${drawSymbol("warning")} A server needs ${setup.computer.serverRamGb} GB on top of the ${settings.reserveGb} GB to keep free</p>`;
  const secondsPerSeed = computeSecondsPerSeed(estimate, ui);
  const facts = [];
  if (secondsPerSeed) facts.push(["Time", describeSearchTime(estimate, secondsPerSeed, settings.seeds)]);
  if (estimate?.kind === "full") {
    const { rate } = estimate;
    const matches = [rate.low, rate.high].map((share) => share * settings.seeds);
    facts.push(rate.share * settings.seeds < 1 ? ["Chance of a match", formatChance(matches)] : ["Estimated matches", formatMatches(matches)]);
    if (secondsPerSeed) facts.push(["Time per match", formatRange(secondsPerSeed / rate.high, rate.low ? secondsPerSeed / rate.low : Infinity)]);
  }
  return facts.length ? renderFacts(facts) : "";
}

function formatMatches(matches) {
  const [low, high] = matches.map((count) => Math.round(Number(count.toPrecision(2))));
  return low === high ? formatCount(low) : `${formatCount(low)} to ${formatCount(high)}`;
}

/** Return the chance of one or more matches. */
function formatChance(matches) {
  const [low, high] = matches.map((count) => Math.round((1 - Math.exp(-count)) * 100));
  return high < 1 ? "Under 1%" : low === high ? `${high}%` : `${low}% to ${high}%`;
}

function renderFacts(facts) {
  return `<dl class="facts">${facts.map(([name, value]) => `<div><dt>${name}</dt><dd>${value}</dd></div>`).join("")}</dl>`;
}

function renderStartPanel(estimate, ui) {
  return `<section class="run" aria-label="Search">
    <label class="run-row"><b>Seeds</b><input inputmode="numeric" id="seeds" class="amount" data-setting="seeds" value="${formatCount(ui.settings.seeds)}" aria-label="Number of seeds"></label>
    ${renderResources(ui)}
    ${renderForecast(estimate, ui)}
    ${renderOutdatedMod(ui)}
    <div class="run-row">${renderStart(ui, "", "primary big")}</div></section>`;
}

function renderOutdatedMod(ui) {
  if (!needsNewerMod(ui)) return "";
  const { fixJar } = ui.setup;
  const { fixMod, modsFolder } = ui.instance;
  const copyPath = (text, path) => renderButton("copy", `${drawSymbol("copy")} ${text}`, { value: path, attributes: `title="${escapeHtml(path)}"` });
  const detail = fixJar ? `Replace ${escapeHtml(fixMod)} in the mods folder with the file of this app.` : "";
  const copies = fixJar ? copyPath("File", fixJar) + copyPath("Mods folder", modsFolder) : "";
  return renderNotice("bad", "Coven circles need a newer gtnhdeterminism", copies + renderButton("reload-setup", "Check again"), detail);
}

function needsNewerMod(ui) {
  return !ui.instance.supportsCoven && ui.condition.filters.some(({ measure }) => measure === "coven_circle");
}

function renderBottomBar(ui) {
  if (ui.view !== "setup" || ui.condition.filters.length === 0) return "";
  return `<b>${describeOdds(findEstimate(ui, ui.condition))}</b>${renderStart(ui, "bar", "primary")}`;
}

function renderStart(ui, value, style) {
  const active = findActive(ui);
  const reason = active ? `Stop ${escapeHtml(nameRun(active, ui))} first` : "";
  return renderButton("start", "Start", { value, style, attributes: `${active || needsNewerMod(ui) || ui.disconnected ? "disabled" : ""} title="${reason}"` });
}

function renderResources(ui) {
  const { settings, freeRamGb } = ui;
  const { totalCores, serverRamGb, coresPerServer } = ui.setup.computer;
  const servers = countServers(ui);
  const slider = (key, label, text, detail, low, high) => `<label class="resource"><span>${label}</span><b>${text}</b><small>${detail}</small><span class="track plain" style="--to:${((settings[key] - low) / (high - low)) * 100}%"><input type="range" id="${key}" data-setting="${key}" min="${low}" max="${high}" step="1" value="${settings[key]}"></span></label>`;
  const usage = servers < settings.servers
    ? `<span class="missed">${servers ? `Only ${servers} fit${servers === 1 ? "s" : ""}` : "None fit"} in the free RAM</span>`
    : `Uses ${servers * serverRamGb} GB RAM and ${servers * coresPerServer} of ${totalCores} CPU cores`;
  return `<div class="resources">${slider("servers", "Parallel search servers", settings.servers, usage, 1, Math.max(2, Math.floor(totalCores / coresPerServer)))}
    ${slider("reserveGb", "RAM to keep free", `${settings.reserveGb} GB`, `${freeRamGb} GB free now`, 2, 32)}
    <label class="check"><input type="checkbox" id="keep-awake" data-setting="keepAwake" ${settings.keepAwake ? "checked" : ""}> Keep computer awake</label></div>`;
}

/// map

const RING_ANGLES = [-50, 25, 155, 230, 75, 105, -10, 190];

/** Draw the limits around the spawn point. `match` is null before a search. North is up. */
function drawSeedMap(condition, match) {
  const SIZE = 380;
  const placed = condition.filters.map((filter, index) => ({ filter, index, finding: match?.findings[index] })).filter(({ filter, finding }) => isDistance(filter) && (!match || finding.position));
  const farthest = placed.map(({ filter, finding }) => Math.max(readLimit(filter), finding ? Math.hypot(finding.position.x - match.spawn.x, finding.position.z - match.spawn.z) : readBand(filter)));
  // before a search, each ring has a label beside the ring
  const reach = Math.max(80, ...farthest) * (match ? 1.14 : 1.3);
  const scale = SIZE / 2 / reach;
  const gridStep = [50, 100, 200, 500, 1000].find((step) => reach / step <= 6);
  const lines = [];
  for (let at = -Math.floor(reach / gridStep) * gridStep; at <= reach; at += gridStep) {
    lines.push(`M${at * scale} ${-SIZE / 2}V${SIZE / 2}M${-SIZE / 2} ${at * scale}H${SIZE / 2}`);
  }
  const rings = placed.map(({ filter, index }, order) => {
    const limit = readLimit(filter);
    const band = hasBand(filter) ? `<circle r="${readBand(filter) * scale}" class="band"/>` : "";
    const angle = (RING_ANGLES[order % RING_ANGLES.length] * Math.PI) / 180;
    const [x, y] = [Math.cos(angle) * limit * scale, Math.sin(angle) * limit * scale];
    const label = match ? "" : `${drawFilterIcon(filter, 28, `x="${x - 14}" y="${y - 14}"`)}<text x="${x + 17}" y="${y + 5}">${limit}</text>`;
    return `<g data-filter="${index}">${band}<circle r="${limit * scale}" class="limit"/>${label}</g>`;
  });
  const barWidth = gridStep * scale;
  return `<svg class="map" viewBox="${-SIZE / 2} ${-SIZE / 2} ${SIZE} ${SIZE}" role="img" aria-label="${describeMap(placed)}"><path d="${lines.join("")}" class="grid"/>${rings.join("")}
    <path d="M-7 0H7M0 -7V7" class="spawn"/>${match ? drawFinds(placed, match.spawn, scale) : ""}
    <path d="M${SIZE / 2 - 18} ${-SIZE / 2 + 34}v-20m-5 6l5 -6l5 6" class="north"/><text x="${SIZE / 2 - 18}" y="${-SIZE / 2 + 50}" text-anchor="middle">N</text>
    <path d="M${-SIZE / 2 + 14} ${SIZE / 2 - 20}v6h${barWidth}v-6" class="north"/><text x="${-SIZE / 2 + 20 + barWidth}" y="${SIZE / 2 - 12}">${gridStep} blocks</text></svg>`;
}

function describeMap(placed) {
  const parts = placed.map(({ filter, finding }) => (finding ? `${nameFilter(filter)} ${formatCount(finding.value)}` : explainLimit(filter)));
  return escapeHtml(`Map around the spawn point: ${parts.join("; ")}`);
}

/** Put each icon at its find, or beside the find when the icon would cover the spawn point or another icon. */
function drawFinds(distances, spawn, scale) {
  const ICON_GAP = 27;
  const placed = [{ x: 0, y: 0 }];
  return distances.map(({ filter, index, finding }) => {
    const [x, y] = [(finding.position.x - spawn.x) * scale, (finding.position.z - spawn.z) * scale];
    const start = Math.atan2(y, x);
    const spots = [{ x, y }, ...[28, 40].flatMap((away) => [0, 1, -1, 2, -2, 3].map((turn) => ({ x: x + Math.cos(start + turn) * away, y: y + Math.sin(start + turn) * away })))];
    const isFree = (spot) => placed.every((other) => Math.hypot(other.x - spot.x, other.y - spot.y) >= ICON_GAP);
    const spot = spots.find(isFree) ?? spots[1];
    placed.push(spot);
    const leader = spot === spots[0] ? "" : `<path d="M${x} ${y}L${spot.x} ${spot.y}" class="leader"/><circle cx="${x}" cy="${y}" r="3" class="dot"/>`;
    return `<g data-filter="${index}">${leader}${drawFilterIcon(filter, 26, `x="${spot.x - 13}" y="${spot.y - 13}"`)}</g>`;
  }).join("");
}

/// runs

function nameRun(run, ui) {
  const name = run.condition.title || `Run ${ui.runs.length - ui.runs.findIndex(({ id }) => id === run.id)}`;
  return run.condition.allowedMisses ? `${name}, 1 miss` : name;
}

function formatStart(seconds) {
  const date = new Date(seconds * 1000);
  const time = date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  return date.toDateString() === new Date().toDateString() ? time : `${date.toLocaleDateString([], { day: "numeric", month: "short" })} ${time}`;
}

function renderRunsSide(ui) {
  const open = !ui.isStacked || ui.openPanels.has("runs");
  const heading = ui.isStacked && ui.viewed ? renderDisclosure("runs", escapeHtml(nameRun(ui.viewed, ui)), open) : "";
  return `${heading}${open ? `<ul class="runs">${ui.runs.map((run) => renderRunCard(run, ui)).join("")}</ul>` : ""}`;
}

function renderRunCard(run, ui) {
  const { status, condition, startedAt, matchCount } = run;
  const percent = `${computePercent(run)}%`;
  const state = { running: `Running ${percent}`, finished: "Done", stopped: `Stopped ${percent}`, crashed: `Crashed ${percent}`, failed: "Failed" }[status];
  const chips = condition.filters.slice(0, 3).map((filter) => `<span title="${escapeHtml(explainLimit(filter))}">${drawFilterIcon(filter, 20)} ${describeLimit(filter)}</span>`).join("");
  const more = condition.filters.length > 3 ? `<span>+${condition.filters.length - 3}</span>` : "";
  return `<li>${renderButton("select-run", `<span class="run-line"><b>${escapeHtml(nameRun(run, ui))}</b><span><b>${formatCount(matchCount)}</b> ${matchCount === 1 ? "match" : "matches"}</span></span>
    <span class="run-line soft"><span class="run-state ${status}">${state}</span><span>${formatStart(startedAt)}</span></span><span class="chips">${chips}${more}</span>`, { value: run.id, style: "run-card", attributes: run.id === ui.viewedId ? 'aria-current="true"' : "" })}</li>`;
}

function isTightened(ui) {
  return !isSameValue(ui.limits.filters, ui.viewed.condition.filters);
}

function renderTightenRow(filter, searched, index, canTighten, rejected) {
  const [limit, edge] = [readLimit(searched), readBand(searched)];
  const highest = filter.wanted_items?.length ?? limit * 2;
  const range = isDistance(filter) ? [Math.round(limit * 0.25), edge] : [Math.min(edge, highest - 1), highest];
  const slider = renderTrack(filter, range, `<input type="range" class="limit" min="${range[0]}" max="${range[1]}" step="1" value="${readLimit(filter)}" data-narrow="${index}" id="narrow-${index}" aria-label="Limit of ${escapeHtml(nameFilter(filter))}">`);
  return `<li data-filter="${index}"><p>${drawFilterIcon(filter, 24)}<span>${escapeHtml(nameFilter(filter))}</span><b>${describeLimit(filter)}</b></p>${describeMeasured(filter, rejected)}${canTighten ? slider : ""}</li>`;
}

function renderRunLimits(ui) {
  const { viewed, limits } = ui;
  return `<section class="limits" aria-label="Limits"><ul>${limits.filters.map((filter, index) => renderTightenRow(filter, viewed.condition.filters[index], index, viewed.matches.length > 0, viewed.rejections[index])).join("")}</ul>
    <div class="buttons">${isTightened(ui) ? renderButton("reset-limits", "Reset") : ""}${renderButton("reuse-condition", "Edit", { attributes: 'title="Edit as a new search"' })}</div></section>`;
}

function renderSearch(ui) {
  if (!ui.runs.length) return "<h1>No runs yet</h1>";
  if (!ui.viewed) return "";
  const results = listShownResults(ui);
  return `<div class="stack">${renderSearchNotices(ui)}${renderSearchHead(ui, results)}${renderRunLimits(ui)}${results.length ? renderResults(ui, results) : renderClosest(ui)}${renderFailures(ui)}</div>`;
}

/** A search without a match has the rejected seeds that are closest to a match. */
function renderClosest(ui) {
  const closest = ui.viewed.closest.map((seed) => ({ ...seed, isNearMiss: true, missedLimits: seed.findings.filter(({ outcome }) => outcome !== "passed").length }));
  return closest.length ? renderResults(ui, closest, true) : "";
}

function listShownResults(ui) {
  const ranked = rankMatches(ui.limits, ui.viewed.matches);
  const { index, descending } = ui.sort;
  if (index === null) return ranked;
  const read = ({ findings }) => findings[index].value ?? Number.MAX_SAFE_INTEGER;
  return ranked.sort((a, b) => a.isNearMiss - b.isNearMiss || (read(a) - read(b)) * (descending ? -1 : 1));
}

const BOOTING_SERVERS = { booting_checks: "Check server", booting_worlds: "World server" };

function describeBoot(servers) {
  const kinds = [...new Set(servers.map(({ activity }) => BOOTING_SERVERS[activity].toLowerCase()))];
  return `Starting ${kinds.length ? kinds.map((kind) => `${kind}s`).join(" and ") : "servers"}`;
}

function renderSearchHead(ui, results) {
  const { viewed, disconnected } = ui;
  const { status, checked, seeds, servers, elapsedSeconds, secondsLeft, matchCount, phase, copiedShare } = viewed;
  const isChoosing = phase === "choosing";
  const isCopying = phase === "preparing" || isChoosing;
  const isStarting = status === "running" && !isCopying && servers.every(({ activity }) => activity in BOOTING_SERVERS);
  const bootShare = Math.max(0, ...servers.map(({ done, total }) => done / total));
  const shareDone = isChoosing ? 0 : isCopying ? copiedShare : isStarting && secondsLeft === null ? bootShare : estimateShareDone(viewed);
  const hasTotal = !isCopying && secondsLeft !== null;
  const matches = results.filter((match) => !match.isNearMiss).length;
  const noMatch = status === "finished" ? `No match in ${pluralize(seeds, "seed")}` : "No match yet";
  const title = matchCount === 0 ? noMatch : isTightened(ui) ? `${matches} of ${pluralize(matchCount, "match")}` : pluralize(matchCount, "match");
  const heading = isChoosing ? "Choosing seeds" : isCopying ? "Preparing" : isStarting ? describeBoot(servers) : title;
  const states = { running: !hasTotal ? "" : `${formatDuration(secondsLeft)} left`, stopped: "Stopped", crashed: "Stopped", failed: "Stopped", finished: formatDuration(elapsedSeconds) };
  const active = findActive(ui);
  const blocked = viewed.blockedReason || disconnected || active ? "disabled" : "";
  const waiting = active && active.id !== viewed.id ? `title="Stop ${escapeHtml(nameRun(active, ui))} first"` : "";
  const button = status === "running" ? renderButton("stop", ui.isStopping ? "Stopping" : "Stop", { attributes: ui.isStopping ? "disabled" : "" })
    : status === "finished" ? viewed.condition.allowedMisses ? "" : renderButton("more-seeds", `${drawSymbol("plus")} ${formatCount(seeds)}`, { attributes: `${blocked} aria-label="Check ${formatCount(seeds)} more seeds" ${waiting || 'title="Check more seeds"'}` })
      : renderButton("resume", "Resume", { value: viewed.id, style: "primary", attributes: `${blocked} ${waiting}` });
  const allowMiss = viewed.canAllowMiss ? renderButton("allow-miss", "Allow 1 miss", { value: viewed.id, style: "primary", attributes: `${blocked} ${waiting || 'title="Run the other checks on the seeds that miss only one filter"'}` }) : "";
  const open = ui.openPanels.has("machinery") || (status === "running" && checked === 0 && servers.length > 0);
  const bootLeft = Math.max(0, ...servers.map(({ done, total }) => total - done));
  const bootText = isStarting && servers.length ? ` · ${formatDuration(bootLeft)} to start` : "";
  const totalText = hasTotal && status !== "finished" ? `<b>Total progress ${computePercent(viewed)}%</b> · ` : "";
  const count = status === "finished" ? `All ${pluralize(checked, "seed")} checked` : viewed.condition.allowedMisses ? `${pluralize(seeds, "seed")} with 1 miss${bootText}` : `${formatCount(checked)} / ${formatCount(seeds)} seeds checked${bootText}`;
  const percent = shareDone * 100;
  return `<header class="search-head"><div class="headline"><h1>${heading}</h1><div class="buttons"><span>${states[status]}</span>${allowMiss}${button}</div></div>
    ${status === "finished" ? "" : `<div class="bar" role="progressbar" aria-label="Progress" title="${hasTotal ? "Time of the whole search: server starts, fast checks, and world generation" : ""}" aria-valuenow="${Math.round(percent)}" aria-valuemin="0" aria-valuemax="100"><i style="width:${percent}%"></i></div>`}
    <div class="progress-line"><span class="soft">${isChoosing ? "Seeds of the last search that miss one filter" : isCopying ? `Copying the pack into a search server, ${Math.round(percent)}%` : totalText + count}</span>${servers.length ? renderDisclosure("machinery", pluralize(servers.length, "server"), open) : ""}</div>${open && servers.length ? renderMachinery(ui) : ""}</header>`;
}

function renderMachinery({ viewed }) {
  const step = (count, label, explanation) => `<li title="${explanation}"><b>${formatCount(count)}</b> ${label}</li>`;
  return `<div class="machinery"><ul class="servers">${viewed.servers.map(describeServer).join("")}</ul>
    <ol class="stages">${step(viewed.passed, "passed", "Seeds that passed the fast check")}${step(viewed.generated, "generated", "Seeds with a full world")}${step(viewed.waiting, "queued", "Seeds that wait for the next check")}</ol></div>`;
}

function describeServer({ number, activity, done, total, seed, ramGb }) {
  const bootingServer = BOOTING_SERVERS[activity];
  const [title, detail] = bootingServer ? [`${bootingServer} ${total - done > 1 ? `starts in ${formatDuration(total - done)}` : "starting"}`, "Minecraft loads the mods"] : {
    prefilter: ["Checking seeds", `${formatCount(done)} of ${formatCount(total)} seeds in this batch`],
    starting_world: ["Starting world", `Seed ${seed}`], generating: ["Generating world", `Seed ${seed}`], idle: ["Idle", "Waits for a seed"],
  }[activity];
  return `<li title="${detail}, ${ramGb.toFixed(1)} GB of RAM"><p><b>${number}</b> ${title}</p><div class="bar thin"><i style="width:${(done / total) * 100}%"></i></div></li>`;
}

function renderSearchNotices(ui) {
  const { viewed, freeRamGb, setup } = ui;
  const { status, phase, message, crashLog, excludedMods, servers, blockedReason, reserveGb } = viewed;
  const { serverRamGb } = setup.computer;
  const copyLog = crashLog ? renderButton("copy", `${drawSymbol("copy")} Log`, { value: crashLog, attributes: `title="${escapeHtml(crashLog)}"` }) : "";
  const notices = [];
  if (blockedReason) notices.push(renderNotice("bad", `Can't resume. ${escapeHtml(blockedReason)}`));
  if (status === "running" && !phase && servers.length === 0 && freeRamGb < reserveGb + serverRamGb) {
    const smaller = Math.floor(freeRamGb - serverRamGb);
    notices.push(renderNotice("wait", `Waiting for RAM, ${freeRamGb} of ${reserveGb + serverRamGb} GB free`, smaller >= 1 ? renderButton("lower-reserve", `Keep only ${smaller} GB free`, { value: smaller }) : ""));
  }
  if (excludedMods.length) {
    const detail = "Mods that only work in the Minecraft client crash a search server. Your instance still has them";
    notices.push(renderNotice("wait", `Left out ${excludedMods.map(escapeHtml).join(", ")}`, "", detail));
  }
  if (crashLog && status === "running") notices.push(renderNotice("wait", "A server crashed and restarted", copyLog));
  if (status === "crashed" || status === "failed") notices.push(renderNotice("bad", escapeHtml(message), copyLog));
  return notices.join("");
}

/// results

function renderResults(ui, results, areClosest = false) {
  const { viewed } = ui;
  const starred = results.filter((match) => viewed.starred.includes(match.seed));
  const onlyStarred = ui.onlyStarred && starred.length > 0;
  const shown = onlyStarred ? starred : results;
  const selected = shown.find((match) => match.seed === ui.selectedSeed) ?? (ui.isWide ? shown[0] : null);
  const tools = [
    ui.sort.index === null ? "" : renderButton("sort", "Best first", { value: "best" }),
    starred.length ? renderButton("only-starred", `${drawSymbol("star", "filled")} ${starred.length}`, { attributes: `aria-pressed="${onlyStarred}" aria-label="Only starred seeds"` }) : "",
  ].join("");
  return `<div class="results"><div class="results-list">${tools ? `<div class="table-tools">${tools}</div>` : ""}${renderTable(ui, shown, selected, areClosest)}</div>${ui.isWide && selected ? `<aside class="detail" aria-label="Selected seed">${renderDetail(selected, ui)}</aside>` : ""}</div>`;
}

function renderLootCell({ loot }) {
  return `<td class="find">${formatCount(loot)}</td>`;
}

function describeColumn(filter) {
  return isDistance(filter) ? "away" : MEASURES[filter.measure].unit;
}

function renderTable(ui, shown, selected, areClosest) {
  const { filters } = ui.limits;
  const rankByLoot = ui.limits.rankByLoot && !areClosest;
  const nearMisses = shown.filter((match) => match.isNearMiss);
  const columns = filters.length + (rankByLoot ? 4 : 3);
  const rows = (matches) => matches.map((match) => renderRow(match, match === selected, ui, columns, areClosest)).join("");
  const head = filters.map((filter, index) => {
    if (areClosest) return `<th scope="col" title="${escapeHtml(explainLimit(filter))}"><span class="column-head">${drawFilterIcon(filter, 28)}<small>${describeColumn(filter)}</small></span></th>`;
    const sorted = ui.sort.index === index ? (ui.sort.descending ? "descending" : "ascending") : "none";
    return `<th scope="col" aria-sort="${sorted}" data-filter="${index}">${renderButton("sort", `${drawFilterIcon(filter, 28)}<small>${describeColumn(filter)}</small>`, { value: index, style: "column-head", attributes: `title="${escapeHtml(explainLimit(filter))}" aria-label="Sort by ${escapeHtml(explainLimit(filter))}"` })}</th>`;
  });
  return `<div class="table-wrap"><table><thead><tr><th scope="col"><span class="hidden">New</span></th><th scope="col"><span class="hidden">Seed</span></th>${rankByLoot ? `<th scope="col" title="Value of the village and dungeon chests"><span class="column-head">${drawIcon("loot_value", undefined, 28)}<small>loot</small></span></th>` : ""}${head.join("")}<th scope="col"><span class="hidden">Star</span></th></tr></thead>
    <tbody>${rows(shown.filter((match) => !match.isNearMiss))}</tbody>
    ${nearMisses.length ? `<tbody><tr class="group" id="near-misses"><th colspan="${columns}" scope="rowgroup"><span class="missed">${areClosest ? "Closest seeds" : pluralize(nearMisses.length, "near miss")}</span></th></tr>${rows(nearMisses)}</tbody>` : ""}</table></div>`;
}

function renderRow(match, isSelected, ui, columns, isClosest) {
  const { limits, earlierSeeds } = ui;
  const cells = limits.filters.map((filter, index) => `<td class="find" data-filter="${index}">${renderFindCell(filter, match.findings[index])}</td>`);
  return `<tr class="match ${isSelected ? "selected" : ""} ${isClosest ? "closest" : ""}" id="row-${match.seed}" data-seed="${match.seed}"><td class="new">${isClosest || earlierSeeds.has(match.seed) ? "" : "new"}</td>
    <td class="seed">${renderButton("select-seed", `${match.seed}`, { value: match.seed, style: "seed-button", attributes: `aria-expanded="${isSelected}"` })}${isClosest ? `<small class="soft">${limits.filters.length - match.missedLimits} of ${pluralize(limits.filters.length, "filter")}</small>` : ""}</td>${limits.rankByLoot && !isClosest ? renderLootCell(match) : ""}${cells.join("")}<td class="star">${isClosest ? "" : renderStar(match.seed, ui, "row")}</td></tr>
    ${isSelected && !ui.isWide ? `<tr class="inline-detail" id="detail-${match.seed}"><td colspan="${columns}"><div class="detail">${renderDetail(match, ui)}</div></td></tr>` : ""}`;
}

// text of a filter without a value
const OUTCOMES = {
  passed: { short: "✓", long: "Inside the limit", style: "" },
  not_found: { short: "none", long: "None near spawn", style: "missed" },
  unchecked: { short: "–", long: "Not checked, because another filter rejected the seed first", style: "soft" },
};

/** The prefilter measures a rejected village from the centre of the village. */
function formatFound(filter, { value, position }) {
  return `${isDistance(filter) && !position ? "~" : ""}${formatCount(value)}`;
}

/** The mark on the bar is the limit. */
function renderFindCell(filter, finding) {
  if (finding.value === null) {
    const { short, long, style } = OUTCOMES[finding.outcome];
    return `<span class="cell-icon">${drawFilterIcon(filter, 20)}</span><span class="${style}" title="${long}">${short}</span>`;
  }
  const isInside = computeRatio(filter, finding.value) <= 1;
  const full = isDistance(filter) ? Math.max(readBand(filter), readLimit(filter) * 1.25) : (filter.wanted_items?.length ?? readLimit(filter) * 2);
  const percent = (value) => `${Math.min(100, (value / full) * 100).toFixed(1)}%`;
  return `<span class="cell-icon">${drawFilterIcon(filter, 20)}</span><span class="${isInside ? "" : "missed"}">${formatFound(filter, finding)}</span><i class="meter ${readScale(filter)} ${isInside ? "" : "missed"}" style="--value:${percent(finding.value)};--limit:${percent(readLimit(filter))}"></i>`;
}

function renderStar(seed, ui, place) {
  const isStarred = ui.viewed.starred.includes(seed);
  return renderButton("star", drawSymbol("star", isStarred ? "filled" : ""), { value: `${seed}|${place}`, style: "icon-button", attributes: `aria-pressed="${isStarred}" aria-label="Star seed ${seed}"` });
}

function renderDetail(match, ui) {
  const { limits } = ui;
  const amounts = limits.filters.map((filter, index) => {
    const finding = match.findings[index];
    if (finding.position) return "";
    if (finding.value === null) return `<li title="${escapeHtml(explainLimit(filter))}">${drawFilterIcon(filter, 32)}<p class="${OUTCOMES[finding.outcome].style}"><b>${escapeHtml(nameFilter(filter))}</b><small>${OUTCOMES[finding.outcome].long}</small></p></li>`;
    const isInside = computeRatio(filter, finding.value) <= 1;
    return `<li data-filter="${index}" title="${escapeHtml(explainLimit(filter))}">${drawFilterIcon(filter, 32)}<p class="${isInside ? "" : "missed"}"><b>${formatFound(filter, finding)}</b> ${filter.wanted_items ? `of ${filter.wanted_items.length} ` : ""}${MEASURES[filter.measure].found}${finding.missingItems?.length ? `<small>Without ${escapeHtml(finding.missingItems.join(", "))}</small>` : ""}${isInside ? "" : `<small>limit ${formatCount(readLimit(filter))}</small>`}</p></li>`;
  }).join("");
  const loot = match.loot !== undefined && limits.rankByLoot ? `<li title="Value of the village and dungeon chests">${drawIcon("loot_value", undefined, 32)}<p><b>${formatCount(match.loot)}</b> points of loot</p></li>` : "";
  return `<div class="detail-body">${match.spawn && limits.filters.some(isDistance) ? `<figure>${drawSeedMap(limits, match)}</figure>` : ""}
    <div class="stack-small">${renderButton("copy-seed", `${drawSymbol("copy")} ${match.seed}`, { value: match.seed, style: "primary wide", attributes: `aria-label="Copy seed ${match.seed}" title="Copy the seed"` })}
    ${loot || amounts ? `<ul class="finds">${loot}${amounts}</ul>` : ""}${match.spawn ? renderTeleports(match, ui) : ""}${renderRoutemap(match.seed, ui)}</div></div>`;
}

const ROUTEMAP_STATES = {
  waiting_for_search: "Waiting for the other search", preparing: "Preparing the server", waiting_for_ram: "Waiting for RAM",
  prefilter: "Structures", overworld: "Overworld", twilight_forest: "Twilight Forest", nether: "Nether", drawing: "Drawing the map",
};

function isMakingRoutemap({ routemap }) {
  return routemap !== null && !["finished", "failed"].includes(routemap.status);
}

function buildRoutemapPath({ folder, seed }) {
  return `${folder}/${seed}.html`;
}

/** Return why the app can't start a routemap. */
function explainRoutemapBlock(ui) {
  if (ui.disconnected) return "The app is closed";
  return isMakingRoutemap(ui) ? "One routemap at a time" : "";
}

function renderRoutemapButtons(routemap, ui) {
  const state = ui.disconnected ? "disabled" : "";
  const value = buildRoutemapPath(routemap);
  return `<div class="buttons">${renderButton("open-routemap", "Open routemap", { value, attributes: state })}${renderButton("save-routemap", "Save", { value, attributes: `title="Save the map as one HTML file, which opens without this app" ${state}` })}</div>`;
}

function renderRoutemapFailure({ status, seed, message, log }) {
  return status === "failed" ? renderNotice("bad", `Routemap of ${seed} failed`, renderButton("copy", `${drawSymbol("copy")} Log path`, { value: log }), escapeHtml(message)) : "";
}

function renderRoutemap(seed, ui) {
  const { viewed } = ui;
  const isThisSeed = (routemap) => routemap.seed === seed && routemap.folder === viewed.routemapFolder;
  const finished = ui.routemaps.find(isThisSeed);
  if (finished) return renderRoutemapButtons(finished, ui);
  const current = ui.routemap && isThisSeed(ui.routemap) ? ui.routemap : null;
  if (current && isMakingRoutemap(ui)) return renderRoutemapProgress(current);
  const blockedReason = viewed.blockedReason || explainRoutemapBlock(ui);
  const failure = current ? renderRoutemapFailure(current) : "";
  return failure + renderButton("ask-routemap", failure ? "Try again" : "Make routemap", { value: seed, style: "wide", attributes: `title="${escapeHtml(blockedReason || `About ${formatDuration(ui.routemapSeconds)}`)}" ${blockedReason ? "disabled" : ""}` });
}

function renderRoutemapProgress({ status, step, share, secondsLeft }) {
  const isRunning = status === "running";
  const timeLeft = secondsLeft < 5 ? "Almost done" : `${formatDuration(secondsLeft)} left`;
  return `<section class="routemap" aria-label="Routemap"><div class="progress-line"><span>${ROUTEMAP_STATES[isRunning ? step : status]}</span><span class="soft">${isRunning ? timeLeft : ""}</span>${renderButton("stop-routemap", "Stop")}</div>
    <div class="bar thin"><i style="width:${(share * 100).toFixed(1)}%"></i></div></section>`;
}

/** A player can enter a seed that doesn't come from a search. */
function renderRoutemaps(ui) {
  const { instance, routemap, routemaps, seedText } = ui;
  const blockedReason = explainRoutemapBlock(ui);
  const warning = instance.fixMod ? "" : `<p class="warning">${drawSymbol("warning")} Needs the gtnhdeterminism mod, or your world will differ from the map</p>`;
  const state = !routemap ? "" : isMakingRoutemap(ui) ? renderRoutemapJob(ui) : renderRoutemapFailure(routemap);
  return `<div class="page"><h1>Map a seed</h1><section class="run" aria-label="New routemap">
    <div class="run-row"><input id="seed-text" class="seed-text" aria-label="Seed" placeholder="Seed" autocomplete="off" spellcheck="false" value="${escapeHtml(seedText)}">${renderWorldTypes("routemap-world-type", instance.worldTypes, ui.worldType)}${renderButton("make-typed-routemap", "Make routemap", { style: "primary", attributes: `title="${blockedReason}" ${blockedReason || !seedText.trim() ? "disabled" : ""}` })}</div>
    ${warning}${renderRoutemapNeeds(ui)}</section>${state}
    ${routemaps.length ? `<ul class="rows">${routemaps.map((finished) => renderRoutemapRow(finished, ui)).join("")}</ul>` : ""}</div>`;
}

function renderRoutemapNeeds({ routemapSeconds, setup }) {
  return renderFacts([["Time", formatDuration(routemapSeconds)], ["RAM", `${setup.computer.serverRamGb} GB`], ["Disk", `${setup.computer.routemapDiskGb} GB`]]);
}

function renderRoutemapJob({ routemap, freeRamGb, setup }) {
  const { serverRamGb } = setup.computer;
  const neededGb = routemap.reserveGb + serverRamGb;
  const smallerGb = Math.floor(freeRamGb - serverRamGb);
  const lowerReserve = smallerGb >= 1 ? renderButton("lower-reserve", `Keep only ${smallerGb} GB free`, { value: smallerGb }) : "";
  const wait = routemap.status === "waiting_for_ram" && freeRamGb < neededGb ? renderNotice("wait", `Waiting for RAM, ${freeRamGb} of ${neededGb} GB free`, lowerReserve) : "";
  return `${wait}<div class="stack-small"><h2>${routemap.seed}</h2>${renderRoutemapProgress(routemap)}</div>`;
}

function renderRoutemapRow(routemap, ui) {
  const { seed, packVersion, worldType, madeAt } = routemap;
  return `<li class="routemap-row"><div><h2>${escapeHtml(seed)}</h2><p class="soft">${escapeHtml(packVersion)} ${nameWorldType(worldType)} · ${formatStart(madeAt)}</p></div>${renderRoutemapButtons(routemap, ui)}</li>`;
}

/** List the spawn point, and then the places of the filters from the nearest to the farthest. */
function listSites(match, { filters }) {
  const { spawn } = match;
  const createSite = (index, title, position, blocks = Math.round(Math.hypot(position.x - spawn.x, position.z - spawn.z))) => ({ index, title, position, blocks });
  const sites = filters.flatMap((filter, index) => {
    const { value, position, places = [] } = match.findings[index];
    if (filter.measure === "biome_pair") return places.map((place, order) => createSite(index, ["Dry biome", "Humid biome"][order], place.position, place.value));
    if (filter.wanted_items) return places.map((place) => createSite(index, place.contents.map(({ name, count }) => `${count} ${name}`).join(", "), place.position));
    if (places.length) return places.map((place) => createSite(index, `Chest with ${formatCount(place.value)} ${filter.measure === "loot_value" ? "points" : nameFilter(filter)}`, place.position));
    if (!position) return [];
    return [isDistance(filter) ? createSite(index, nameFilter(filter), position, value) : createSite(index, `Chest with ${formatCount(value)} ${nameFilter(filter)}`, position)];
  });
  return [createSite(null, "Spawn", { ...spawn, y: null }), ...sites.sort((a, b) => a.blocks - b.blocks)];
}

/** `y` is the height of a block, and the player stands on the block. */
function formatTeleport({ x, y, z }) {
  const SKY_HEIGHT = 200;
  return `/tp ${x} ${Number.isInteger(y) ? y + 1 : SKY_HEIGHT} ${z}`;
}

function describeSiteDistance({ blocks, position }) {
  return `${blocks === 0 ? "0" : pluralize(blocks, "block")}${Number.isInteger(position.y) ? "" : " (fly down)"}`;
}

/** The app sends the chests with the most items or points. */
function describeOmittedChests({ findings }) {
  const omitted = findings.reduce((sum, { morePlaces = 0 }) => sum + morePlaces, 0);
  return omitted ? `+ ${pluralize(omitted, "smaller chest")}` : "";
}

function renderTeleports(match, ui) {
  const { limits } = ui;
  const open = !ui.openPanels.has("teleports-closed");
  const rows = listSites(match, limits).map((site) => {
    const { index, title, position, blocks } = site;
    const filter = limits.filters[index];
    const missed = filter && isDistance(filter) && computeRatio(filter, blocks) > 1;
    const command = formatTeleport(position);
    return `<li ${filter ? `data-filter="${index}"` : ""}>${filter ? drawFilterIcon(filter, 32) : drawSpawnMark()}<p>${escapeHtml(title)}<small class="${missed ? "missed" : ""}">${describeSiteDistance(site)}${missed ? `, limit ${formatCount(readLimit(filter))}` : ""}</small></p>${renderButton("copy", `${command.slice(4)} ${drawSymbol("copy")}`, { value: command, style: "link", attributes: `title="Copy ${command}" aria-label="Copy ${command}, ${escapeHtml(title)}"` })}</li>`;
  });
  const omitted = describeOmittedChests(match);
  return `<section class="teleports" aria-label="Teleports"><header>${renderDisclosure("teleports-closed", "/tp list", open)}${renderButton("copy-teleports", `${drawSymbol("copy")} Copy all`, { value: match.seed })}</header>
    ${open ? `<ul class="finds">${rows.join("")}</ul>${omitted ? `<p class="soft">${omitted}</p>` : ""}` : ""}</section>`;
}

/** Return a text table for a chat message. A monospace font aligns the columns. */
function formatTeleportList(match, { packVersion, worldType, fixModVersion, instanceName }, limits) {
  const rows = [["Site", "/tp", "Distance"], ...listSites(match, limits).map((site) => [site.title, formatTeleport(site.position), describeSiteDistance(site)])];
  const widths = [0, 1, 2].map((column) => Math.max(...rows.map((row) => row[column].length)));
  const [head, ...lines] = rows.map((row) => row.map((cell, column) => cell.padEnd(widths[column])).join("  ").trimEnd());
  const world = `${worldType.split("_")[0]} ${WORLD_TYPES[worldType] ?? ""}`.trim();
  return [
    `${packVersion ? `GTNH ${packVersion}` : instanceName} · ${world} · seed ${match.seed}`,
    // structures can move between two versions of the mod
    ...(fixModVersion ? [`Checked on gtnh-determinism ${fixModVersion}`] : []),
    "", head, widths.map((width) => "-".repeat(width)).join("  "), ...lines, describeOmittedChests(match),
  ].join("\n").trimEnd();
}

function renderFailures(ui) {
  const { failures } = ui.viewed;
  if (failures.length === 0) return "";
  const open = ui.openPanels.has("failures");
  return `<section>${renderDisclosure("failures", `${pluralize(failures.length, "seed")} failed`, open)}${open ? `<ul class="failures">${failures.map(({ seed, reason }) => `<li>${renderButton("copy", `${seed} ${drawSymbol("copy")}`, { value: seed, style: "link" })}<span>${escapeHtml(reason)}</span></li>`).join("")}</ul>` : ""}</section>`;
}

/// dialogs

function renderDialogHead(title) {
  return `<div class="dialog-head"><h2>${title}</h2>${renderButton("close-dialog", drawSymbol("close"), { style: "icon-button", attributes: 'aria-label="Close"' })}</div>`;
}

function namePreset(preset) {
  const names = preset.filters.map(nameFilter).join(" and ").toLowerCase();
  return PRESET_TITLES[preset.title] ?? names[0].toUpperCase() + names.slice(1);
}

function renderPresetList(ui) {
  return `<ul class="choices">${ui.setup.presets.map((preset, index) => {
    const odds = describeOdds(findEstimate(ui, preset));
    return `<li>${renderButton("use-preset", `<span class="icons">${preset.filters.map((filter) => drawFilterIcon(filter, 40)).join("")}</span><span><b>${escapeHtml(namePreset(preset))}</b><small>${odds === "Odds unknown" ? "" : odds}</small></span>`, { value: index, attributes: `title="${escapeHtml(preset.filters.map(explainLimit).join("; "))}"` })}</li>`;
  }).join("")}</ul>`;
}

/** List the filters whose name has the typed text. The buildings, ores, and items are in the list after the player types. */
function listCatalogue(query) {
  const measures = Object.entries(MEASURES);
  const base = measures.map(([measure, { title, start }]) => ({ title: describeVariant(measure, title), filter: { measure, ...start } }));
  if (!query.trim()) return base;
  const variants = measures.flatMap(([measure, { start, options }]) => options.filter(({ names }) => names).flatMap(({ field, choices }) =>
    choices.map(({ title, value }) => ({ title: describeVariant(measure, title), filter: { measure, ...start, [field]: value } }))));
  return [...base, ...variants].filter(({ title }) => matchesQuery(title, query));
}

function describeVariant(measure, title) {
  if (title === MEASURES[measure].title) return measure === "structure_chest_list" ? "Item list from text or CSV" : title;
  return { structure_chest_item: `${title} in village or dungeon chests`, chest_item: `${title} in any chest near spawn` }[measure] ?? title;
}

function listItems(query) {
  return ITEM_CHOICES.filter(({ title }) => matchesQuery(title, query));
}

function renderFilterTile({ title, filter }, index) {
  const { stage, hint } = MEASURES[filter.measure];
  const clock = stage === "generation" ? `<span class="slow" title="Needs a generated world, about 8 s per seed">${drawSymbol("clock")}</span>` : "";
  return renderButton("add-filter", `${drawFilterIcon(filter, 40)}<b>${escapeHtml(title)}</b>${clock}`, { value: index, attributes: `title="${escapeHtml(hint)}"` });
}

/** Show the first tiles. A player finds the other tiles with a longer text. */
function renderSearchDialog(placeholder, entries, renderTile) {
  const MAX_TILES = 40;
  const hidden = entries.length - MAX_TILES;
  return `<div class="dialog-head"><input id="query" placeholder="${placeholder}" aria-label="${placeholder}" autocomplete="off" spellcheck="false">${renderButton("close-dialog", drawSymbol("close"), { style: "icon-button", attributes: 'aria-label="Close"' })}</div>
    ${entries.length ? `<ul class="choices">${entries.slice(0, MAX_TILES).map((entry, index) => `<li>${renderTile(entry, index)}</li>`).join("")}</ul>` : '<p class="soft">Nothing found</p>'}${hidden > 0 ? `<p class="soft">${formatCount(hidden)} more. Type more of the name</p>` : ""}`;
}

const DIALOGS = {
  routemap: (ui) => `${renderDialogHead("Make routemap")}${renderRoutemapNeeds(ui)}
    <div class="buttons">${renderButton("make-routemap", "Make", { value: ui.routemapSeed, style: "primary" })}</div>`,
  presets: (ui) => `${renderDialogHead("Presets")}${renderPresetList(ui)}`,
  items: ({ query }) => renderSearchDialog("Search items", listItems(query), ({ title }, index) => renderButton("pick-item", `<b>${escapeHtml(title)}</b>`, { value: index })),
  "item-list": ({ listErrors }) => `${renderDialogHead("Item list")}
    <textarea id="item-list" rows="10" spellcheck="false" aria-label="Items and amounts" placeholder="Obzinite Large Plate, 2&#10;Diamond, 5"></textarea>
    ${listErrors.length ? `<ul class="list-errors" role="alert">${listErrors.map((error) => `<li class="warning">${drawSymbol("warning")} ${escapeHtml(error)}</li>`).join("")}</ul>` : ""}
    <div class="buttons">${renderButton("use-item-list", "Use list", { style: "primary" })}${renderButton("open-list-file", "Open file")}${renderButton("copy-list-prompt", `${drawSymbol("copy")} Prompt for an AI`, { attributes: 'title="Copy the format and the names of all items for a chat assistant"' })}</div>
    <input type="file" id="list-file" accept=".csv,.tsv,.txt,text/plain,text/csv" hidden>`,
  filters: ({ query }) => renderSearchDialog("Search buildings, ores, and items", listCatalogue(query), renderFilterTile),
};
