"use strict";

const fs = require("fs");
const vm = require("vm");
const path = require("path");

function classList() {
  const values = new Set();
  return {
    add: (...names) => names.forEach((name) => values.add(name)),
    remove: (...names) => names.forEach((name) => values.delete(name)),
    toggle: (name, enabled) => enabled ? values.add(name) : values.delete(name),
    contains: (name) => values.has(name),
  };
}

const cells = "ALPHA".split("").map((letter, x) => ({
  dataset: {x: String(x), y: "0", letter},
  classList: classList(),
  setAttribute() {},
  addEventListener() {},
}));
const wordItem = {dataset: {word: "ALPHA"}, classList: classList()};
const wordList = {querySelectorAll: () => [wordItem]};
const status = {textContent: ""};
const grid = {
  dataset: {
    words: "ALPHA",
    foundWords: "ALPHA",
    confirmedSelections: JSON.stringify(["guess:0,0:4,0"]),
    autoConfirm: "true",
    penaltyMode: "none",
    penaltyScope: "individual",
    attemptLimit: "3",
    initialPenalty: "{}",
  },
  classList: classList(),
  querySelectorAll: () => cells,
  addEventListener() {},
};

global.document = {
  body: {dataset: {}},
  querySelector: (selector) => selector === ".word-grid.interactive" ? grid : null,
  getElementById: (id) => ({
    "word-list": wordList,
    "word-search-status": status,
  })[id] || null,
};
let celebrations = 0;
global.window = {
  PuzzaryCelebrate: {complete: () => { celebrations += 1; }},
  setTimeout,
  fetch: () => Promise.resolve({ok: true}),
};

const source = fs.readFileSync(
  path.join(__dirname, "..", "plugins", "word_search", "static", "word-search.js"),
  "utf8",
);
vm.runInThisContext(source, {filename: "word-search.js"});

if (!cells.every((cell) => cell.classList.contains("found-cell"))) {
  throw new Error("saved confirmed selection was not restored on the grid");
}
if (!wordItem.classList.contains("found")) {
  throw new Error("saved word was not restored in the word list");
}
if (status.textContent !== "All words found.") {
  throw new Error(`completion status was not restored: ${status.textContent}`);
}
if (celebrations !== 0) {
  throw new Error("restoring completed progress replayed the completion celebration");
}

console.log("Word Search restores saved words, grid paths, and completion without replaying completion effects.");
