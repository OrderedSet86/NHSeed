"use strict";

const POLL_MILLISECONDS = 1000;
const ESTIMATE_DELAY_MILLISECONDS = 80;
const TOKEN = new URLSearchParams(location.search).get("token") ?? "";
const WIDE = matchMedia("(min-width: 1240px)");
const STACKED = matchMedia("(max-width: 900px)");

const ui = {
  view: "loading", setup: null, instance: null, worldType: null, listedTypes: {}, freeRamGb: 0,
  condition: { title: "", filters: [], rankByLoot: false }, settings: { seeds: 20000, servers: 1, reserveGb: 10, keepAwake: true },
  runs: [], viewedId: null, viewed: null, limits: null, earlierSeeds: new Set(), isStopping: false,
  query: "", selectedSeed: null, sort: { index: null, descending: false }, onlyStarred: false, openFilter: null, openPanels: new Set(),
  dialog: null, editedFilter: null, listErrors: [], disconnected: false, error: "", routemap: null, routemaps: [], routemapSeconds: 0, routemapSeed: null, seedText: "", viewAfterInstance: "setup",
};

/// requests

/** Return the answer. When the app has an error message for the player, the message is on the page, and the answer is null. */
async function request(path, body) {
  let response;
  try {
    response = await fetch(`/api/${path}`, { method: body ? "POST" : "GET", headers: { "X-Token": TOKEN }, body: body && JSON.stringify(body) });
  } catch {
    ui.disconnected = true;
    render();
    return null;
  }
  ui.disconnected = false;
  if (response.status === 403) ui.error = "This address is from an earlier start of the app. Click Play in Prism again";
  else if (!response.ok) ui.error = (await response.json()).error;
  render();
  return response.ok ? response.json() : null;
}

async function loadSetup() {
  const setup = await request("setup");
  if (!setup) return;
  const isFirst = ui.setup === null;
  ui.setup = setup;
  if (isFirst) {
    const { totalCores, coresPerServer, reserveGb } = setup.computer;
    Object.assign(ui.settings, { reserveGb, servers: Math.max(1, Math.min(3, Math.floor((totalCores * 0.6) / coresPerServer))) }, readStored("settings", {}));
  }
  const chosen = ui.instance?.name ?? readStored("instance", {}).name;
  ui.instance = setup.instances.find(({ name, packVersion }) => name === chosen && packVersion) ?? null;
  ui.worldType ??= readStored("instance", {}).worldType;
  if (ui.instance && !ui.instance.worldTypes.includes(ui.worldType)) [ui.worldType] = ui.instance.worldTypes;
  if (!ui.instance) ui.view = "instances";
  else if (isFirst) ui.view = "setup";
  render();
}

async function poll() {
  const state = await request(`state?run=${encodeURIComponent(ui.viewedId ?? "")}`);
  if (state) {
    const wasRunning = findActive(ui) !== null;
    const wasMakingRoutemap = isMakingRoutemap(ui);
    Object.assign(ui, { freeRamGb: state.freeRamGb, runs: state.runs, routemap: state.routemap, routemaps: state.routemaps, routemapSeconds: state.routemapSeconds });
    if (wasMakingRoutemap && ui.routemap && !isMakingRoutemap(ui)) showToast(`Routemap ${ui.routemap.status === "failed" ? "failed" : "ready"}`, null, 10000);
    if (state.viewed && state.viewed.id === ui.viewedId) showRun(state.viewed);
    // a finished search measured a new speed
    if (wasRunning && !findActive(ui)) estimates.clear();
    if (!findActive(ui)) ui.isStopping = false;
  }
  render();
}

function showRun(run) {
  const seeds = run.matches.map(({ seed }) => seed);
  if (ui.viewed?.id !== run.id) {
    ui.limits = structuredClone(run.condition);
    ui.earlierSeeds = new Set(readStored(`seeds-${run.id}`, seeds));
  }
  ui.viewed = run;
  localStorage.setItem(`seeds-${run.id}`, JSON.stringify(seeds));
}

function readStored(key, fallback) {
  return JSON.parse(localStorage.getItem(key) ?? "null") ?? fallback;
}

/// odds

const estimates = new Map();
let estimateTimer;

function buildEstimateKey({ filters }) {
  return JSON.stringify([ui.instance?.name, ui.worldType, filters]);
}

/** Return the odds of the condition. Until the answer is here, return the last odds of a condition with these measures. */
function findEstimate(_, condition) {
  const key = buildEstimateKey(condition);
  const measures = condition.filters.map(({ measure }) => measure).join();
  if (!estimates.has(key)) {
    estimates.set(key, null);
    wantedEstimates.set(key, condition);
    clearTimeout(estimateTimer);
    estimateTimer = setTimeout(loadEstimates, ESTIMATE_DELAY_MILLISECONDS);
  }
  const estimate = estimates.get(key) ?? lastEstimates.get(measures) ?? null;
  if (estimate) lastEstimates.set(measures, estimate);
  return estimate;
}

const wantedEstimates = new Map();
const lastEstimates = new Map();

async function loadEstimates() {
  const wanted = [...wantedEstimates];
  wantedEstimates.clear();
  if (!ui.instance || !wanted.length) return;
  const conditions = wanted.map(([, { filters }]) => labelFilters({ title: "", filters }));
  const answers = await request("estimate", { conditions, instance: ui.instance.name, worldType: ui.worldType });
  wanted.forEach(([key], index) => estimates.set(key, answers?.[index] ?? { kind: "no_corpus" }));
  render();
}

/** The command line prints the label of a filter. */
function labelFilters({ title, filters, rankByLoot }) {
  return { title, rankByLoot, filters: filters.map((filter) => ({ ...filter, label: nameFilter(filter) })) };
}

/// rendering

const drawnHtml = new Map();

/** Change only the parts of the element that differ. A replaced element would lose the focus, a drag, or a transition. */
function draw(id, html) {
  if (drawnHtml.get(id) === html) return;
  drawnHtml.set(id, html);
  const element = document.getElementById(id);
  const template = document.createElement("template");
  template.innerHTML = html;
  updateChildren(element, template.content);
  element.hidden = html === "";
}

function updateChildren(element, wanted) {
  const wantedNodes = [...wanted.childNodes];
  wantedNodes.forEach((node, position) => {
    const sameId = node.id && [...element.children].find((child) => child.id === node.id);
    const current = sameId || element.childNodes[position];
    if (sameId && sameId !== element.childNodes[position]) element.insertBefore(sameId, element.childNodes[position]);
    if (!current) element.append(node);
    else if (current.nodeName !== node.nodeName || (current.id ?? "") !== (node.id ?? "")) element.insertBefore(node, current);
    else updateNode(current, node);
  });
  while (element.childNodes.length > wantedNodes.length) element.lastChild.remove();
}

function updateNode(current, node) {
  if (current.nodeType !== Node.ELEMENT_NODE) {
    if (current.nodeValue !== node.nodeValue) current.nodeValue = node.nodeValue;
    return;
  }
  for (const { name } of [...current.attributes]) {
    if (!node.hasAttribute(name)) current.removeAttribute(name);
  }
  for (const { name, value } of node.attributes) {
    if (current.getAttribute(name) !== value) current.setAttribute(name, value);
  }
  updateChildren(current, node);
  if (current instanceof HTMLInputElement) {
    current.checked = node.hasAttribute("checked");
    if (current !== document.activeElement) current.value = node.getAttribute("value") ?? "";
  }
  if (current instanceof HTMLSelectElement && current !== document.activeElement) current.value = node.value;
}

function render() {
  const inRuns = ui.view === "runs";
  ui.isWide = WIDE.matches;
  ui.isStacked = STACKED.matches;
  document.body.dataset.view = ui.view;
  draw("banner", renderBanner(ui));
  if (!ui.setup) return;
  draw("header", renderHeader(ui));
  draw("side", inRuns ? renderRunsSide(ui) : ui.view === "setup" ? renderSetupSide(ui) : "");
  draw("main", { setup: renderSetup, runs: renderSearch, routemaps: renderRoutemaps, instances: renderInstances }[ui.view](ui));
  draw("bottom-bar", renderBottomBar(ui));
  renderDialog();
  document.title = describeTab();
}

function describeTab() {
  const run = findActive(ui);
  if (run) return `${computePercent(run)}%, ${pluralize(run.matchCount, "match")}`;
  return isMakingRoutemap(ui) ? `${describeRoutemapState(ui.routemap)}, routemap` : "Seed Search";
}

function renderDialog() {
  const dialog = document.getElementById("dialog");
  if (!ui.dialog) {
    if (dialog.open) dialog.close();
    return;
  }
  draw("dialog", DIALOGS[ui.dialog](ui));
  if (!dialog.open) dialog.showModal();
}

let toastTimer;

function showToast(text, undo, milliseconds = undo ? 8000 : 2000) {
  const toast = document.getElementById("toast");
  toast.innerHTML = `<span>${escapeHtml(text)}</span>${undo ? '<button type="button">Undo</button>' : ""}`;
  toast.querySelector("button")?.addEventListener("click", () => {
    undo();
    toast.replaceChildren();
    render();
  });
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.replaceChildren(), milliseconds);
}

/// actions

function viewRun(id) {
  Object.assign(ui, { view: "runs", viewedId: id, selectedSeed: null, sort: { index: null, descending: false }, onlyStarred: false });
  if (ui.viewed?.id !== id) ui.viewed = null;
  return poll();
}

/** Change the condition, and offer to undo the change. */
function changeCondition(message, change) {
  const { condition, openFilter } = ui;
  ui.condition = structuredClone(condition);
  change();
  showToast(message, () => Object.assign(ui, { condition, openFilter, view: "setup" }));
}

/** Return the seed of the world, or null when the app can't start the routemap. */
async function startRoutemap(seed, instance, worldType) {
  const { reserveGb, keepAwake } = ui.settings;
  ui.error = "";
  const startedSeed = await request("routemap", { seed, instance, worldType, reserveGb, keepAwake });
  await poll();
  return startedSeed;
}

function changeWorldType(worldType) {
  ui.worldType = worldType;
  localStorage.setItem("instance", JSON.stringify({ name: ui.instance.name, worldType }));
}

async function resumeRun(moreSeeds) {
  await request("resume", { id: ui.viewedId, moreSeeds, ...ui.settings });
  await poll();
}

const ACTIONS = {
  "open-view": (view) => {
    ui.view = view;
    ui.listedTypes = {};
    if (view !== "instances") ui.viewAfterInstance = view === "routemaps" ? view : "setup";
    if (view === "runs" && ui.runs.length) viewRun(ui.viewedId ?? (findActive(ui) ?? ui.runs[0]).id);
  },
  "reload-setup": loadSetup,
  "dismiss-error": () => { ui.error = ""; },
  "pick-instance": (index) => {
    ui.instance = ui.setup.instances[index];
    changeWorldType(document.getElementById(`world-type-${index}`).value);
    ui.view = ui.viewAfterInstance;
  },
  "open-presets": () => { ui.dialog = "presets"; },
  "open-filters": () => openSearchDialog("filters"),
  "open-items": (index) => {
    ui.editedFilter = ui.condition.filters[index];
    openSearchDialog("items");
  },
  "pick-item": (index) => {
    ui.editedFilter.items = listItems(ui.query)[index].value;
    ui.dialog = null;
  },
  "open-item-list": (index) => openItemList(ui.condition.filters[index]),
  "use-item-list": () => {
    const { wantedItems, errors } = parseItemList(document.getElementById("item-list").value);
    ui.listErrors = errors.length || wantedItems.length ? errors : ["The list is empty"];
    if (ui.listErrors.length) return;
    changeWantedItems(ui.editedFilter, wantedItems);
    if (!ui.condition.filters.includes(ui.editedFilter)) addFilter(ui.editedFilter);
    ui.dialog = null;
  },
  "open-list-file": () => document.getElementById("list-file").click(),
  "copy-list-prompt": () => {
    navigator.clipboard.writeText(buildItemListPrompt());
    showToast("Prompt copied. Write the items that you want at the end", null, 5000);
  },
  "close-dialog": () => { ui.dialog = null; },
  "toggle-panel": (panel) => {
    if (!ui.openPanels.delete(panel)) ui.openPanels.add(panel);
  },
  "toggle-filter": (value) => {
    const index = parseInt(value, 10);
    ui.openFilter = ui.openFilter === index ? null : index;
  },
  "use-preset": (index) => {
    const preset = ui.setup.presets[index];
    const change = () => Object.assign(ui, { condition: { ...structuredClone(preset), title: PRESET_TITLES[preset.title] ?? "" }, openFilter: null });
    if (ui.condition.filters.length) changeCondition("Condition replaced", change);
    else change();
    ui.dialog = null;
  },
  "add-filter": (index) => {
    const filter = structuredClone(listCatalogue(ui.query)[index].filter);
    if (filter.wanted_items) {
      openItemList(filter);
      return;
    }
    addFilter(filter);
    ui.dialog = null;
  },
  "remove-filter": (index) => {
    changeCondition(`${nameFilter(ui.condition.filters[index])} removed`, () => ui.condition.filters.splice(index, 1));
    ui.openFilter = null;
    queueMicrotask(() => document.getElementById(ui.condition.filters.length ? "toggle-filter-0" : "open-filters-").focus());
  },
  start: async () => {
    localStorage.setItem("settings", JSON.stringify(ui.settings));
    const id = await request("start", { condition: labelFilters(ui.condition), instance: ui.instance.name, worldType: ui.worldType, ...ui.settings });
    if (id) await viewRun(id);
  },
  stop: async () => {
    ui.isStopping = true;
    await request("stop", {});
  },
  "allow-miss": async (id) => {
    const newId = await request("allow-miss", { id, ...ui.settings });
    if (newId) await viewRun(newId);
  },
  "more-seeds": () => resumeRun(ui.viewed.seeds),
  resume: () => resumeRun(0),
  "select-run": (id) => {
    ui.openPanels.delete("runs");
    viewRun(id);
  },
  "lower-reserve": (reserveGb) => request("reserve", { reserveGb: Number(reserveGb) }),
  "reset-limits": () => { ui.limits = structuredClone(ui.viewed.condition); },
  "reuse-condition": () => {
    const { condition } = ui.viewed;
    changeCondition("Condition replaced", () => Object.assign(ui, { condition: structuredClone(condition), openFilter: null, view: "setup" }));
  },
  "select-seed": (seed) => { ui.selectedSeed = ui.selectedSeed === seed && !ui.isWide ? null : seed; },
  star: (value) => {
    const [seed] = value.split("|");
    const starred = !ui.viewed.starred.includes(seed);
    ui.viewed.starred = starred ? [...ui.viewed.starred, seed] : ui.viewed.starred.filter((entry) => entry !== seed);
    request("star", { id: ui.viewedId, seed, starred });
  },
  "only-starred": () => { ui.onlyStarred = !ui.onlyStarred; },
  sort: (value) => {
    if (value === "best") {
      ui.sort = { index: null, descending: false };
      return;
    }
    const index = Number(value);
    const descending = !isDistance(ui.limits.filters[index]);
    ui.sort = { index, descending: ui.sort.index === index ? !ui.sort.descending : descending };
  },
  "copy-seed": (seed) => {
    navigator.clipboard.writeText(seed);
    showToast(`Copied. Restart the game, then create an ${ui.viewed.worldType} world in ${ui.viewed.packVersion ?? ui.viewed.instanceName}`, null, 5000);
  },
  "copy-teleports": (seed) => {
    const match = [...ui.viewed.matches, ...ui.viewed.closest].find((entry) => entry.seed === seed);
    navigator.clipboard.writeText(formatTeleportList(match, ui.viewed, ui.limits));
    showToast(`${pluralize(listSites(match, ui.limits).length, "teleport")} copied`);
  },
  "ask-routemap": (seed) => Object.assign(ui, { dialog: "routemap", routemapSeed: seed }),
  "make-routemap": (seed) => {
    ui.dialog = null;
    return startRoutemap(seed, ui.viewed.instanceName, ui.viewed.worldType);
  },
  "make-typed-routemap": async () => {
    if (await startRoutemap(ui.seedText, ui.instance.name, ui.worldType) === null) return;
    ui.seedText = "";
    document.getElementById("seed-text").value = "";
    render();
  },
  "stop-routemap": async () => {
    await request("stop-routemap", {});
    await poll();
  },
  "open-routemap": (path) => { window.open(buildRoutemapAddress(path), "_blank", "noopener"); },
  "save-routemap": (path) => {
    const { packVersion, worldType, seed } = ui.routemaps.find((routemap) => buildRoutemapPath(routemap) === path);
    const link = document.createElement("a");
    Object.assign(link, { href: buildRoutemapAddress(path), download: `routemap-${packVersion}-${worldType}-${seed}.html` });
    link.click();
  },
  copy: (text) => {
    navigator.clipboard.writeText(text);
    showToast(`Copied ${text}`);
  },
};

function addFilter(filter) {
  ui.condition.filters.push(filter);
  ui.openFilter = ui.condition.filters.length - 1;
}

function openSearchDialog(dialog) {
  Object.assign(ui, { query: "", dialog });
  const query = document.getElementById("query");
  if (query) query.value = "";
}

function openItemList(filter) {
  Object.assign(ui, { editedFilter: filter, listErrors: [], dialog: "item-list" });
  // the text field is on the page after the next render()
  queueMicrotask(() => {
    const field = document.getElementById("item-list");
    field.value = filter.wanted_items.length ? formatItemList(filter.wanted_items) : "";
    field.focus();
  });
}

/** A limit of all items stays a limit of all items. */
function changeWantedItems(filter, wantedItems) {
  const wantsAll = readLimit(filter) >= filter.wanted_items.length;
  filter.wanted_items = wantedItems;
  if (wantsAll || readLimit(filter) > wantedItems.length) filter.minimum = wantedItems.length;
  if (readBand(filter) > filter.minimum) delete filter.near_miss_minimum;
}

function buildRoutemapAddress(path) {
  return `/routemaps/${TOKEN}/${path}`;
}

/** Select the seed above or below, and keep the row in view. */
function moveSelection(step) {
  const rows = [...document.querySelectorAll("tr.match")];
  const position = rows.findIndex((row) => row.classList.contains("selected"));
  const row = rows[Math.min(rows.length - 1, Math.max(0, position + step))];
  ui.selectedSeed = row.dataset.seed;
  render();
  document.getElementById(`select-seed-${row.dataset.seed}`).focus();
}

/// inputs

function setLimit(filter, role, value) {
  const [limitKey, bandKey] = readLimitKeys(filter);
  const [low, high] = readRange(filter);
  const highest = isDistance(filter) || filter.wanted_items ? high : Infinity;
  const clamp = (number) => Math.min(highest, Math.max(Math.max(1, low), number));
  const direction = isDistance(filter) ? 1 : -1;
  const bandWidth = Math.abs(readBand(filter) - readLimit(filter));
  if (role === "limit") {
    filter[limitKey] = clamp(value);
    if (bandWidth) filter[bandKey] = clamp(filter[limitKey] + direction * bandWidth);
    else delete filter[bandKey];
  } else {
    // equal numbers mean a hard limit in the condition file, and the second handle would vanish during the drag
    filter[bandKey] = direction * (value - filter[limitKey]) > 0 ? clamp(value) : Math.max(1, filter[limitKey] + direction);
  }
}

function toggleBand(filter) {
  const [limitKey, bandKey] = readLimitKeys(filter);
  if (hasBand(filter)) delete filter[bandKey];
  else filter[bandKey] = Math.max(1, Math.round(filter[limitKey] * (isDistance(filter) ? 1.25 : 0.75)));
}

function applyInput(input) {
  const { dataset } = input;
  if (input.id === "query") {
    ui.query = input.value;
  } else if (dataset.limit && input.type === "range") {
    setLimit(ui.condition.filters[dataset.index], dataset.limit, input.valueAsNumber);
  } else if (dataset.narrow) {
    const [limitKey, bandKey] = readLimitKeys(ui.limits.filters[dataset.narrow]);
    ui.limits.filters[dataset.narrow][limitKey] = input.valueAsNumber;
    ui.limits.filters[dataset.narrow][bandKey] = readBand(ui.viewed.condition.filters[dataset.narrow]);
  } else if (dataset.setting && input.type === "range") {
    ui.settings[dataset.setting] = input.valueAsNumber;
  } else if (input.id === "condition-title") {
    ui.condition.title = input.value;
  } else if (input.id === "seed-text") {
    ui.seedText = input.value;
  } else {
    return;
  }
  render();
}

function applyChange(input) {
  const { dataset } = input;
  const filter = ui.condition.filters[dataset.index];
  if (dataset.limit && input.type === "number") {
    if (input.valueAsNumber > 0) setLimit(filter, dataset.limit, Math.round(input.valueAsNumber));
    const applied = dataset.limit === "limit" ? readLimit(filter) : readBand(filter);
    if (applied < input.valueAsNumber) showToast(`${nameFilter(filter)}: at most ${applied} ${MEASURES[filter.measure].unit}`);
    input.value = applied;
  } else if (dataset.bandToggle) {
    toggleBand(ui.condition.filters[dataset.bandToggle]);
  } else if (dataset.flag) {
    filter[dataset.flag] = input.checked;
  } else if (dataset.choice) {
    const { choices } = MEASURES[filter.measure].options.find(({ field }) => field === dataset.choice);
    if (Number(input.value) >= 0) filter[dataset.choice] = choices[input.value].value;
  } else if (input.id.startsWith("world-type-")) {
    ui.listedTypes[ui.setup.instances[input.id.replace("world-type-", "")].name] = input.value;
  } else if (input.id === "list-file") {
    readListFile(input);
  } else if (input.id === "routemap-world-type") {
    changeWorldType(input.value);
  } else if (dataset.rankByLoot) {
    ui.condition.rankByLoot = input.checked;
  } else if (dataset.setting === "keepAwake") {
    ui.settings.keepAwake = input.checked;
  } else if (dataset.setting === "seeds") {
    const MAX_SEEDS = 1000000;
    ui.settings.seeds = Math.min(MAX_SEEDS, Number(input.value.replace(/\D/g, "")) || ui.settings.seeds);
    input.value = formatCount(ui.settings.seeds);
  }
  render();
}

async function readListFile(input) {
  const [file] = input.files;
  if (!file) return;
  document.getElementById("item-list").value = await file.text();
  // when the field still has the file, a second choice of the file doesn't start a change event
  input.value = "";
}

/// start

function highlightFilter({ target }) {
  const index = target.closest?.("[data-filter]")?.dataset.filter;
  for (const part of document.querySelectorAll("[data-filter]")) part.classList.toggle("active", part.dataset.filter === index);
  for (const map of document.querySelectorAll(".map")) map.classList.toggle("has-active", index !== undefined);
}

document.addEventListener("click", ({ target }) => {
  const button = target.closest("[data-action]");
  const row = target.closest("tr.match");
  if (!button && !row) return;
  const { view, viewedId } = ui;
  if (button) ACTIONS[button.dataset.action](button.dataset.value);
  else ACTIONS["select-seed"](row.dataset.seed);
  render();
  if (ui.view !== view || ui.viewedId !== viewedId) scrollTo(0, 0);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && event.target.id === "seed-text") document.getElementById("make-typed-routemap-").click();
  if (!event.target.closest(".table-wrap") || !["ArrowDown", "ArrowUp"].includes(event.key)) return;
  event.preventDefault();
  moveSelection(event.key === "ArrowDown" ? 1 : -1);
});
document.addEventListener("input", ({ target }) => applyInput(target));
document.addEventListener("change", ({ target }) => applyChange(target));
document.addEventListener("pointerover", highlightFilter);
document.addEventListener("focusin", highlightFilter);
document.getElementById("dialog").addEventListener("close", ({ target }) => {
  // the close event is asynchronous, so the next dialog can be open
  if (!target.open) ui.dialog = null;
});
for (const query of [WIDE, STACKED]) query.addEventListener("change", render);

async function pollForever() {
  await poll();
  setTimeout(pollForever, POLL_MILLISECONDS);
}

loadSetup().then(pollForever);
