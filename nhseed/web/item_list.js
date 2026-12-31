"use strict";

/* Item lists as text. A line has one of these forms:

   - `Obzinite Large Plate,2`
   - `minecraft:diamond:0,5`
   - `Diamond x5`
   - `5 Diamond`
   - `Diamond` */

// matches `TConstruct:heavyPlate:15`
const ITEM_ID = /^[^:\s]+:[^:,;\t]+:\d+$/;

function formatItemList(wantedItems) {
  return ["item,amount", ...wantedItems.map(({ name, minimum }) => `${name},${minimum}`)].join("\n");
}

/** Return the wanted items, and an error message for each line without an item. */
function parseItemList(text) {
  const wantedByName = new Map();
  const errors = [];
  for (const [index, rawLine] of text.split(/\r?\n/).entries()) {
    const line = rawLine.replaceAll('"', "").replace(/^\s*[-*•]\s+/, "").trim();
    // a chat answer can have the list in a code block
    if (!line || /^(#|```)/.test(line) || /^(items?|names?)\s*([,;\t].*)?$/i.test(line)) continue;
    const readings = readItemLine(line);
    const found = readings.map(({ name, minimum }) => ({ ...findItem(name), minimum })).find(({ items }) => items);
    if (!found) errors.push(`Line ${index + 1}: no item "${readings.at(-1).name}". ${suggestItems(readings.at(-1).name)}`);
    else if (found.minimum < 1) errors.push(`Line ${index + 1}: the amount is 0`);
    else wantedByName.set(found.name, { ...found, minimum: found.minimum + (wantedByName.get(found.name)?.minimum ?? 0) });
  }
  return { wantedItems: [...wantedByName.values()], errors };
}

/** Return each way to split the line into a name and an amount. `1x Copper Wire` is the name of an item. */
function readItemLine(line) {
  const readings = [{ name: line, minimum: 1 }];
  const amountLast = /^(.+?)\s*(?:[,;\t:=]|\s[x×])\s*(\d+)$/.exec(line);
  const amountFirst = /^(\d+)\s*(?:[x×,;\t]\s*|\s)(.+)$/.exec(line);
  if (amountFirst) readings.push({ name: amountFirst[2].trim(), minimum: Number(amountFirst[1]) });
  if (amountLast) readings.push({ name: amountLast[1], minimum: Number(amountLast[2]) });
  return readings;
}

function findItem(nameOrId) {
  const name = nameOrId.toLowerCase();
  // an exact name is before a singular, because some names end in an s
  const choice = ITEM_CHOICES.find(({ title, value }) => title.toLowerCase() === name || isSameValue(value, [nameOrId]))
    ?? ITEM_CHOICES.find(({ title }) => `${title.toLowerCase()}s` === name);
  if (choice) return { name: choice.title, items: choice.value };
  return ITEM_ID.test(nameOrId) ? { name: nameOrId, items: [nameOrId] } : {};
}

function suggestItems(name) {
  const MAX_SUGGESTIONS = 3;
  const words = splitWords(name).map((word) => word.replace(/s$/, ""));
  const close = ITEM_CHOICES.map(({ title }) => ({ title, shared: words.filter((word) => title.toLowerCase().includes(word)).length }))
    .filter(({ shared }) => shared).sort((a, b) => b.shared - a.shared || a.title.length - b.title.length).slice(0, MAX_SUGGESTIONS);
  return close.length ? `Similar: ${close.map(({ title }) => title).join(", ")}` : "Use a name of the item search, or an id such as minecraft:diamond:0";
}

function splitWords(text) {
  return text.toLowerCase().split(/\s+/).filter(Boolean);
}

/** Check that the title has each word of the query. */
function matchesQuery(title, query) {
  const lowerTitle = title.toLowerCase();
  return splitWords(query).every((word) => lowerTitle.includes(word));
}

/** Return a prompt for a chat assistant. The player writes the wanted items at the end. */
function buildItemListPrompt() {
  return `Write a list of items for a GT New Horizons seed search. The search counts the items in the chests of villages and dungeons around spawn.

Answer with only a code block of CSV lines. "amount" is the lowest number that the chests should have together:

${formatItemList([{ name: "Obzinite Large Plate", minimum: 2 }, { name: "Diamond", minimum: 5 }])}

Use the names of this list. For an item that isn't in the list, use the id, such as minecraft:diamond:0.

${ITEM_CHOICES.map(({ title }) => title).join("\n")}

The items that I want: `;
}
