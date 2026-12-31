"use strict";

const STONE = "#8f9190";
const PLANKS = "#b08a50";

function box(x0, y0, z0, x1, y1, z1, color) {
  return { x0, y0, z0, x1, y1, z1, color };
}

/** Return a color function that puts `spots` on about one voxel in `spacing`. */
function speckle(base, spots, spacing) {
  return (x, y, z) => ((x * 7 + y * 13 + z * 5 + x * y * 3 + y * z) % spacing === 0 ? spots : base);
}

function brickCourses(brick, joint) {
  return (x, y, z) => (y % 3 === 2 || (x + z + (y % 6 < 3 ? 0 : 2)) % 4 === 0 ? joint : brick);
}

function pitchedRoof(y, color) {
  return [0, 1, 2, 3].map((step) => box(0, y + step, step, 9, y + step + 1, 8 - step, color));
}

function house(wall, roof, front) {
  return [box(1, 0, 1, 8, 5, 7, wall), ...pitchedRoof(5, roof), ...front];
}

const SEARED = brickCourses("#77746f", "#55524e");
const BOOKS = (x, y, z) => (y % 2 === 0 ? PLANKS : ["#a33b32", "#3f7d4a", "#3a5fa0", "#c79a3a"][(x + z + y) % 4]);
const PILLARS = [[4, 0], [7, 1], [8, 4], [7, 7], [4, 8], [1, 7], [0, 4], [1, 1]];

const MODELS = {
  smeltery: () => [
    box(0, 0, 0, 9, 5, 9, SEARED),
    box(1, 5, 1, 8, 6, 8, speckle("#ff8a1f", "#ffd24a", 4)),
    box(0, 5, 0, 9, 7, 1, SEARED), box(0, 5, 0, 1, 7, 9, SEARED),
    box(8, 5, 0, 9, 6, 9, SEARED), box(0, 5, 8, 9, 6, 9, SEARED),
    box(8, 2, 3, 9, 4, 6, "#ffb02e"),
  ],
  blacksmith: () => [
    box(0, 0, 0, 9, 1, 9, STONE),
    box(0, 1, 0, 9, 6, 4, speckle("#8f9190", "#6f7271", 3)),
    box(0, 6, 0, 9, 7, 9, "#8a6235"),
    box(0, 1, 8, 1, 6, 9, "#6b4a28"), box(8, 1, 8, 9, 6, 9, "#6b4a28"),
    box(1, 1, 5, 4, 2, 8, speckle("#ff7a1a", "#ffd24a", 3)),
    box(6, 1, 6, 8, 3, 8, "#4c4f52"),
  ],
  toolsmith: () => house(PLANKS, "#7a5630", [box(8, 0, 3, 9, 3, 5, "#5d3f1e"), box(2, 1, 7, 4, 3, 8, "#c9ced1"), box(5, 1, 7, 7, 3, 8, "#8a6235")]),
  library: () => house(PLANKS, "#8a3f35", [box(1, 0, 6, 8, 5, 7, BOOKS), box(7, 0, 1, 8, 5, 7, BOOKS)]),
  tool_workshop: () => house("#c3a068", "#5f6163", [box(1, 0, 7, 4, 3, 9, "#6b4a28"), box(1, 3, 7, 4, 4, 9, "#e0c48b"), box(8, 0, 2, 9, 4, 5, "#5d3f1e")]),
  wizard_tower: () => [
    box(2, 0, 2, 7, 10, 7, speckle("#8f9190", "#6f7271", 4)),
    box(1, 10, 1, 8, 11, 8, "#7a4fc0"), box(2, 11, 2, 7, 12, 7, "#8d62d3"), box(3, 12, 3, 6, 14, 6, "#7a4fc0"), box(4, 14, 4, 5, 16, 5, "#c7a7ff"),
    box(6, 5, 4, 7, 7, 5, "#ffd766"), box(3, 1, 6, 5, 4, 7, "#6b4a28"),
  ],
  rail_workshop: () => house(brickCourses("#a5533f", "#7f3d2e"), "#5f6163", [box(8, 0, 2, 9, 4, 6, "#3f4244"), box(0, 0, 7, 9, 1, 9, (x) => (x % 2 ? "#6b4a28" : "#b9bec2"))]),
  apothecary: () => house("#6d5a3a", "#3f6b45", [box(8, 0, 3, 9, 3, 5, "#3b2b18"), box(2, 0, 7, 5, 2, 9, "#4c4f52"), box(3, 2, 7, 4, 3, 9, "#7bd65a")]),
  book_shop: () => house(PLANKS, "#4b5d8c", [box(1, 0, 6, 8, 4, 7, BOOKS), box(8, 0, 3, 9, 3, 5, "#5d3f1e")]),
  enchanting_table: () => [
    box(0, 0, 0, 9, 5, 9, speckle("#40366a", "#5a4b91", 4)),
    box(0, 5, 0, 9, 6, 9, "#b3282d"),
    ...[[0, 0], [7, 0], [0, 7], [7, 7]].map(([x, z]) => box(x, 4, z, x + 2, 6, z + 2, "#63e3d3")),
    box(2, 9, 2, 7, 10, 7, "#7a4a24"), box(2, 10, 3, 7, 11, 6, (x) => (x === 4 ? "#cbbd97" : "#f4ecd4")),
  ],
  coven_circle: () => [
    box(0, 0, 0, 9, 1, 9, speckle("#4f7f45", "#5f9352", 3)),
    ...PILLARS.map(([x, z]) => box(x, 1, z, x + 1, 5, z + 1, "#a3a5a4")),
    box(3, 1, 3, 6, 2, 6, "#777a79"), box(4, 1, 4, 5, 3, 5, "#c2478f"),
  ],
  water_columns: () => [
    box(0, 0, 0, 10, 4, 10, (x, y) => (y === 3 ? "#5f9352" : "#7d5b3c")),
    ...[[2, 1, 8, 9], [1, 3, 9, 7]].map(([x0, z0, x1, z1]) => box(x0, 3, z0, x1, 4, z1, (x, y, z) => ((x + z) % 5 < 2 ? "#6fb0ff" : "#3f7fe0"))),
  ],
  clay_blocks: () => [box(0, 0, 0, 8, 8, 8, speckle("#a4adbf", "#bcc4d3", 3))],
  ore_vein: (ore) => [box(0, 0, 0, 8, 8, 8, speckle("#8b8d8c", ore ?? "#e0392b", 4))],
  chest_item: () => [
    box(0, 0, 0, 9, 5, 9, (x, y) => (y === 0 || y === 4 ? "#6b4a24" : "#b57d36")),
    box(0, 5, 0, 9, 8, 9, (x, y) => (y === 7 ? "#c48d42" : "#a8702c")),
    box(8, 3, 4, 10, 6, 5, "#dfe3e4"),
  ],
  dry_biome: () => [
    box(0, 0, 0, 10, 3, 10, speckle("#dccb8a", "#cbb873", 4)), box(5, 3, 4, 7, 8, 6, "#4f8a3c"), box(3, 5, 4, 5, 6, 6, "#4f8a3c"), box(3, 6, 4, 4, 7, 6, "#4f8a3c"),
  ],
  humid_biome: () => [
    box(0, 0, 0, 10, 3, 10, speckle("#3f8f3a", "#4fa548", 3)), box(4, 3, 4, 6, 7, 6, "#6b4a2b"), box(2, 6, 2, 8, 9, 8, speckle("#2f7a32", "#3c9140", 3)),
  ],
  portal: () => [
    box(0, 0, 0, 10, 3, 10, (x, y) => (y === 2 ? "#5f9352" : "#7d5b3c")), box(3, 2, 3, 7, 3, 7, speckle("#8d5be0", "#b48cff", 3)),
    ...[[2, 2], [7, 2], [2, 7], [7, 7], [4, 2], [4, 7]].map(([x, z], index) => box(x, 3, z, x + 1, 4, z + 1, index % 2 ? "#f2d34b" : "#d9534a")),
  ],
  structure_chest_item: () => [
    box(0, 0, 0, 11, 1, 11, speckle(STONE, "#6f7271", 3)),
    box(1, 1, 1, 10, 6, 10, (x, y) => (y === 1 || y === 5 ? "#6b4a24" : "#b57d36")),
    box(1, 6, 1, 10, 9, 10, (x, y) => (y === 8 ? "#c48d42" : "#a8702c")),
    box(9, 4, 5, 11, 7, 6, "#c7a7ff"),
  ],
  structure_chest_list: () => [
    ...MODELS.structure_chest_item(), box(2, 9, 2, 5, 11, 5, "#63e3d3"), box(6, 9, 3, 9, 11, 6, "#f2c33c"), box(3, 9, 6, 6, 11, 9, "#e0392b"),
  ],
  biome_pair: () => [
    box(0, 0, 0, 5, 3, 10, speckle("#e3cf8e", "#d2ba72", 4)), box(5, 0, 0, 10, 3, 10, speckle("#3f7d4a", "#5f9352", 3)),
    box(2, 3, 3, 3, 7, 4, "#4f8a3c"), box(7, 3, 4, 8, 6, 5, "#6b4a28"), box(6, 6, 3, 9, 9, 6, "#2f6b3a"),
  ],
  loot_value: () => [
    box(0, 0, 0, 4, 2, 9, "#e8b52f"), box(5, 0, 0, 9, 2, 9, "#e8b52f"), box(2, 2, 1, 7, 4, 8, "#f7d558"), box(3, 4, 2, 6, 6, 7, "#ffe68a"),
  ],
};

const iconBounds = new Map();

/** `variant` is the building of a village filter, or the color of an ore. `place` has the position inside a map. */
function drawIcon(measure, variant, size = 32, place = "") {
  const id = `icon-${measure}-${String(variant).replace("#", "")}`;
  if (!iconBounds.has(id)) {
    const { bounds, faces } = drawModel(measure === "village_piece" ? MODELS[variant]() : MODELS[measure](variant));
    iconBounds.set(id, bounds);
    document.getElementById("icon-shapes").insertAdjacentHTML("beforeend", `<g id="${id}">${faces}</g>`);
  }
  return `<svg class="icon" ${place} width="${size}" height="${size}" viewBox="${iconBounds.get(id)}" aria-hidden="true"><use href="#${id}"/></svg>`;
}

const SYMBOLS = {
  chevron: '<path d="M4 6l4 4 4-4"/>',
  close: '<path d="M4 4l8 8M12 4l-8 8"/>',
  copy: '<rect x="5.5" y="5.5" width="8" height="8" rx="1.5"/><path d="M10.5 5.5V4a1.5 1.5 0 0 0-1.5-1.5H4A1.5 1.5 0 0 0 2.5 4v5A1.5 1.5 0 0 0 4 10.5h1.5"/>',
  star: '<path d="M8 1.8l1.9 3.9 4.3.6-3.1 3 .7 4.3L8 11.6l-3.8 2 .7-4.3-3.1-3 4.3-.6z"/>',
  warning: '<path d="M8 2.2L14.5 13.5h-13zM8 6.5v3.2M8 11.6v.1"/>',
  clock: '<circle cx="8" cy="8" r="5.5"/><path d="M8 5v3.2l2.2 1.3"/>',
  plus: '<path d="M8 3v10M3 8h10"/>',
  search: '<circle cx="7" cy="7" r="4.5"/><path d="M10.4 10.4L14 14"/>',
};

/** An even size with an odd arm width would have arms of two lengths, because the browser rounds to whole pixels. */
function drawSpawnMark() {
  return '<svg class="spawn-mark" width="15" height="15" viewBox="0 0 15 15" aria-hidden="true"><path d="M7.5 1.5v12M1.5 7.5h12"/></svg>';
}

function drawSymbol(name, style = "") {
  return `<svg class="symbol ${style}" width="16" height="16" viewBox="0 0 16 16" aria-hidden="true">${SYMBOLS[name]}</svg>`;
}

/** Draw the three visible sides of each voxel. A later box replaces the voxels of an earlier box. */
function drawModel(boxes) {
  const voxels = new Map();
  for (const { x0, y0, z0, x1, y1, z1, color } of boxes) {
    for (let x = x0; x < x1; x++) {
      for (let y = y0; y < y1; y++) {
        for (let z = z0; z < z1; z++) {
          voxels.set(`${x},${y},${z}`, { x, y, z, color: typeof color === "function" ? color(x, y, z) : color });
        }
      }
    }
  }
  const project = (x, y, z) => [x - z, (x + z) / 2 - y * 1.15];
  const corners = [];
  const drawFace = (points, color, light) => {
    const projected = points.map((point) => project(...point));
    corners.push(...projected);
    const fill = shadeColor(color, light);
    return `<path d="M${projected.map((corner) => corner.map((at) => +at.toFixed(2)).join(" ")).join("L")}Z" fill="${fill}" stroke="${fill}" stroke-width=".12"/>`;
  };
  const faces = [...voxels.values()]
    .sort((a, b) => a.x + a.y + a.z - (b.x + b.y + b.z))
    .map(({ x, y, z, color }) => {
      const covered = (dx, dy, dz) => voxels.has(`${x + dx},${y + dy},${z + dz}`);
      return [
        covered(0, 1, 0) ? "" : drawFace([[x, y + 1, z], [x + 1, y + 1, z], [x + 1, y + 1, z + 1], [x, y + 1, z + 1]], color, 1.12),
        covered(0, 0, 1) ? "" : drawFace([[x, y, z + 1], [x + 1, y, z + 1], [x + 1, y + 1, z + 1], [x, y + 1, z + 1]], color, 0.88),
        covered(1, 0, 0) ? "" : drawFace([[x + 1, y, z], [x + 1, y, z + 1], [x + 1, y + 1, z + 1], [x + 1, y + 1, z]], color, 0.68),
      ].join("");
    })
    .join("");
  const left = Math.min(...corners.map(([x]) => x));
  const right = Math.max(...corners.map(([x]) => x));
  const top = Math.min(...corners.map(([, y]) => y));
  const bottom = Math.max(...corners.map(([, y]) => y));
  return { bounds: `${left} ${top} ${right - left} ${bottom - top}`, faces };
}

function shadeColor(color, light) {
  const channels = [1, 3, 5].map((start) => Math.min(255, Math.round(parseInt(color.slice(start, start + 2), 16) * light)));
  return `rgb(${channels.join(" ")})`;
}
