"use strict";

/* The filters of the page. The format of a filter is the format of nhseed/conditions.py. For a new filter, add an entry to
   MEASURES and a model to icons.js. */

const BUILDINGS = [
  { title: "Smeltery", icon: "smeltery", value: ["ComponentSmeltery"] },
  { title: "Blacksmith", icon: "blacksmith", value: ["DesertWeaponsmith1", "JungleWeaponSmithy", "PlainsWeaponsmith1", "SavannaWeaponsmith1", "SavannaWeaponsmith2", "SnowyWeaponSmith1", "SwampWeaponSmithy", "TaigaWeaponsmith1", "TaigaWeaponsmith2"] },
  { title: "Toolsmith", icon: "toolsmith", value: ["DesertToolSmith1", "JungleToolSmithy1", "JungleToolSmithy2", "PlainsToolSmith1", "SavannaToolSmith1", "SnowyToolSmith1", "SwampToolSmithy", "TaigaToolSmith1"] },
  { title: "Library", icon: "library", value: ["DesertLibrary1", "JungleLibrary", "PlainsLibrary1", "PlainsLibrary2", "SavannaLibrary1", "SnowyLibrary1", "SwampLibrary", "TaigaLibrary1"] },
  { title: "Tool workshop", icon: "tool_workshop", value: ["ComponentToolWorkshop"] },
  { title: "Wizard tower", icon: "wizard_tower", value: ["ComponentWizardTower"] },
  { title: "Railway workshop", icon: "rail_workshop", value: ["ComponentWorkshop"] },
  { title: "Apothecary", icon: "apothecary", value: ["ComponentVillageApothecary"] },
  { title: "Book shop", icon: "book_shop", value: ["ComponentVillageBookShop"] },
];

const ORES = [
  { title: "Apatite vein", icon: "#4f9fd8", value: ["ore.mix.apatite"] },
  { title: "Cassiterite vein", icon: "#e9e4d6", value: ["ore.mix.cassiterite"] },
  { title: "Coal vein", icon: "#2a2a2e", value: ["ore.mix.coal"] },
  { title: "Copper vein", icon: "#e07b39", value: ["ore.mix.copper"] },
  { title: "Copper and tin vein", icon: "#d9a273", value: ["ore.mix.coppertin"] },
  { title: "Diamond vein", icon: "#63e3d3", value: ["ore.mix.diamond"] },
  { title: "Dolomite vein", icon: "#e6cfc4", value: ["ore.mix.dolomite"] },
  { title: "Garnet and tin vein", icon: "#c8453a", value: ["ore.mix.garnettin"] },
  { title: "Gold vein", icon: "#f2c33c", value: ["ore.mix.gold"] },
  { title: "Iron vein", icon: "#c99577", value: ["ore.mix.iron"] },
  { title: "Kaolinite and zeolite vein", icon: "#f0e6dc", value: ["ore.mix.kaolinitezeolite"] },
  { title: "Lapis vein", icon: "#2f56c9", value: ["ore.mix.lapis"] },
  { title: "Lignite vein", icon: "#5a4636", value: ["ore.mix.lignite"] },
  { title: "Magnetite vein", icon: "#3b3b44", value: ["ore.mix.magnetite"] },
  { title: "Manganese vein", icon: "#b9a7b0", value: ["ore.mix.manganese"] },
  { title: "Mica vein", icon: "#b7a77a", value: ["ore.mix.mica"] },
  { title: "Mineral sand vein", icon: "#d8b06a", value: ["ore.mix.mineralsand"] },
  { title: "Oil sand vein", icon: "#4d4232", value: ["ore.mix.oilsand"] },
  { title: "Redstone vein", icon: "#e0392b", value: ["ore.mix.redstone"] },
  { title: "Salts vein", icon: "#f4f4f4", value: ["ore.mix.salts"] },
  { title: "Soapstone vein", icon: "#7ba08a", value: ["ore.mix.soapstone"] },
];

// a server has the name Alumite Large Plate for the item that the client has as Obzinite Large Plate
const ITEM_CHOICES = Object.entries(ITEMS).map(([title, value]) => ({ title, value }));

const GAPS = [
  { title: "Touching", value: 0 },
  ...[2, 4, 8].map((chunks) => ({ title: `Up to ${chunks} chunks apart`, value: chunks })),
];

const listAreas = (radii) => radii.map((radius) => ({ title: formatArea(radius), value: radius }));
const NEAR_AREAS = listAreas([0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]);
const FAR_AREAS = listAreas([5, 10, 20, 30, 40, 50, 60]);

/* `names` is true for the choice that is the name of the filter. The choices of an option with `searched` are in a dialog
   with a search field. */
const MEASURES = {
  village_piece: {
    title: "Building", hint: "Distance from spawn to the nearest smeltery, blacksmith, library, and so on",
    measured: "blocks from spawn", found: "blocks away", stage: "prefilter", kind: "at_most", unit: "blocks", range: [50, 500], step: 10,
    options: [{ field: "pieces", label: "Building", choices: BUILDINGS, names: true }],
    start: { pieces: ["ComponentSmeltery"], limit_blocks: 300, near_miss_blocks: 350 },
  },
  enchanting_table: {
    title: "Enchanting table", hint: "Distance to the nearest enchanting table of a Roguelike dungeon",
    measured: "blocks from spawn", found: "blocks away", stage: "prefilter", kind: "at_most", unit: "blocks", range: [50, 500], step: 10,
    options: [], start: { limit_blocks: 200, near_miss_blocks: 250 },
  },
  coven_circle: {
    title: "Coven circle", hint: "Distance to the nearest Witchery stone circle",
    measured: "blocks from spawn", found: "blocks away", stage: "prefilter", kind: "at_most", unit: "blocks", range: [50, 500], step: 10,
    options: [{ field: "dry_biome", label: "No rain" }], start: { dry_biome: false, limit_blocks: 500 },
  },
  biome_pair: {
    title: "Dry beside humid", hint: "Distance to an area without rain that is beside a humid area. Each area has 5 × 5 chunks",
    measured: "blocks from spawn", found: "blocks away", stage: "prefilter", kind: "at_most", unit: "blocks", range: [50, 500], step: 10,
    options: [{ field: "max_gap_chunks", label: "Gap between the areas", choices: GAPS }],
    start: { max_gap_chunks: 0, limit_blocks: 200, near_miss_blocks: 250 },
  },
  water_columns: {
    title: "Water surface", hint: "Sea-level surface of rivers, lakes, and ocean around spawn",
    measured: "blocks in", found: "blocks of water", stage: "prefilter", kind: "at_least", unit: "blocks", range: [0, 1000], step: 16,
    options: [{ field: "radius_chunks", label: "Area around spawn", choices: NEAR_AREAS }], start: { radius_chunks: 4, minimum: 256 },
  },
  structure_chest_item: {
    title: "Item in village or dungeon chests", hint: "How many of one item are in the chests of villages and Roguelike dungeons",
    measured: "in chests of", found: "in chests", stage: "chests", kind: "at_least", unit: "items", range: [1, 64], step: 1,
    options: [
      { field: "items", label: "Item", choices: ITEM_CHOICES, names: true, searched: true },
      { field: "radius_chunks", label: "Area around spawn", choices: FAR_AREAS },
      { field: "one_chest", label: "In one chest" },
    ],
    start: { items: ["TConstruct:heavyPlate:15"], one_chest: false, radius_chunks: 60, minimum: 1 },
  },
  structure_chest_list: {
    title: "Item list", hint: "How many items of a list are in the chests of villages and Roguelike dungeons. Paste the list as text or CSV",
    measured: "items in chests of", found: "items", stage: "chests", kind: "at_least", unit: "items", range: [0, 1], step: 1,
    options: [{ field: "radius_chunks", label: "Area around spawn", choices: FAR_AREAS }],
    start: { wanted_items: [], radius_chunks: 60, minimum: 1 },
  },
  clay_blocks: {
    title: "Clay", hint: "Clay blocks around spawn",
    measured: "blocks in", found: "blocks of clay", stage: "generation", kind: "at_least", unit: "blocks", range: [0, 6000], step: 100,
    options: [{ field: "radius_chunks", label: "Area around spawn", choices: NEAR_AREAS }],
    start: { radius_chunks: 8, minimum: 2000, near_miss_minimum: 1500 },
  },
  ore_vein: {
    title: "Ore vein", hint: "Distance to the centre of the nearest vein of one ore",
    measured: "blocks from spawn", found: "blocks away", stage: "generation", kind: "at_most", unit: "blocks", range: [16, 176], step: 8,
    options: [{ field: "mixes", label: "Ore", choices: ORES, names: true }],
    start: { mixes: ["ore.mix.redstone"], limit_blocks: 96, near_miss_blocks: 128 },
  },
  chest_item: {
    title: "Item in any chest near spawn", hint: "How many of one item are in all chests around spawn",
    measured: "in chests of", found: "in chests", stage: "generation", kind: "at_least", unit: "items", range: [1, 64], step: 1,
    options: [
      { field: "items", label: "Item", choices: ITEM_CHOICES, names: true, searched: true },
      { field: "radius_chunks", label: "Area around spawn", choices: NEAR_AREAS },
    ],
    start: { items: ITEMS["Steel Ingot"], radius_chunks: 8, minimum: 10 },
  },
  loot_value: {
    title: "Loot value", hint: "Value of all chests around spawn",
    measured: "points in chests of", found: "points", stage: "generation", kind: "at_least", unit: "points", range: [100, 20000], step: 100,
    options: [{ field: "radius_chunks", label: "Area around spawn", choices: NEAR_AREAS }],
    start: { item_values: "meowgate", radius_chunks: 8, minimum: 1000 },
  },
};

const PRESET_TITLES = { meowgate: "Meowgate", stargate: "Stargate" };
const WORLD_TYPES = { RWG2_CONTINENTS: "Continents", RWG: "Realistic" };

function formatArea(radiusChunks) {
  return `${radiusChunks * 2 + 1} × ${radiusChunks * 2 + 1} chunks`;
}

function isSameValue(a, b) {
  return JSON.stringify(a) === JSON.stringify(b);
}

function findChoice(filter, { field, choices }) {
  return choices.findIndex(({ value }) => isSameValue(value, filter[field]));
}

/** Return the choice that is the name of the filter, such as the building, or undefined. */
function findNamedChoice(filter) {
  const option = MEASURES[filter.measure].options.find(({ names }) => names);
  return option?.choices[findChoice(filter, option)];
}

function nameFilter(filter) {
  if (filter.measure === "coven_circle" && filter.dry_biome) return "Dry coven circle";
  const { title, options } = MEASURES[filter.measure];
  return findNamedChoice(filter)?.title ?? (options.some(({ names }) => names) ? filter.label : title);
}
