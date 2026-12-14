const {readFileSync} = require("node:fs");
const {runInNewContext} = require("node:vm");
const {test} = require("node:test");
const assert = require("node:assert/strict");
const script = readFileSync("cardchart/static/reconciliation.js", "utf8");

function preview(kind, basis, inputs, {applyCount = null} = {}) {
  const rows = inputs.map(({checked = true, disabled = false, quantity = 2, current = 5, id = "1", total}) => {
    const proposed = {textContent: ""};
    const currentCell = {textContent: ""};
    const controls = {
      'input[type="checkbox"]': {checked, disabled},
      select: {value: id, selectedOptions: [{dataset: {quantity: String(current)}}]},
      'input[type="number"]': total === undefined ? null : {value: String(total)},
      "[data-current]": currentCell, "[data-proposed]": proposed,
    };
    return {dataset: {quantity: String(quantity), newIdentity: ""}, querySelector: (selector) => controls[selector], proposed, currentCell};
  });
  const listeners = {};
  const form = {
    dataset: {kind, basis},
    querySelectorAll: () => rows,
    querySelector: (selector) => (selector === "[data-apply-count]" ? applyCount : null),
    addEventListener(name, fn) { listeners[name] = fn; },
  };
  runInNewContext(script, {document: {querySelector: () => form, querySelectorAll: () => []}});
  return Object.assign(rows.map((row) => [row.currentCell.textContent, row.proposed.textContent]), {rows, listeners});
}

test("selected transactions for the same printing show their combined deduction", () => {
  assert.deepEqual([...preview("disposal", "unreflected", [{quantity: 2}, {quantity: 1}])], [[5, "3"], [3, "2"]]);
});
test("unselected rows do not change the next transaction's count", () => {
  assert.deepEqual([...preview("disposal", "unreflected", [{checked: false}, {quantity: 1}])], [[5, "Not selected"], [5, "4"]]);
});
test("already reflected transactions preview unchanged stock", () => {
  assert.deepEqual([...preview("disposal", "already_reflected", [{}])], [[5, "5"]]);
});
test("snapshots preview entered absolute totals and overselling is explicit", () => {
  assert.deepEqual([...preview("snapshot", "", [{total: 3}])], [[5, "3"]]);
  assert.deepEqual([...preview("disposal", "unreflected", [{quantity: 6}])], [[5, "Exceeds owned quantity"]]);
});

test("the apply summary counts selected rows and skips disabled duplicates", () => {
  const applyCount = {dataset: {total: "2"}, textContent: ""};
  const result = preview("disposal", "unreflected", [{checked: false}, {checked: true}, {checked: true, disabled: true}], {applyCount});
  assert.equal(applyCount.textContent, "1 of 2 rows selected.");
  result.rows[0].querySelector('input[type="checkbox"]').checked = true;
  result.listeners.change();
  assert.equal(applyCount.textContent, "2 of 2 rows selected.");
});

test("a file picker shows the chosen file name and resets when cleared", () => {
  const name = {textContent: "", dataset: {emptyText: "No file chosen"}};
  const input = {files: [], listeners: {}, addEventListener(event, fn) { this.listeners[event] = fn; }};
  const classes = new Set();
  const picker = {
    querySelector: (selector) => (selector === "[data-file-name]" ? name : input),
    classList: {toggle: (cls, on) => (on ? classes.add(cls) : classes.delete(cls))},
  };
  runInNewContext(script, {document: {querySelector: () => null, querySelectorAll: () => [picker]}});
  assert.equal(name.textContent, "No file chosen");
  input.files = [{name: "collectr-snapshot-2026-12-10-with-a-very-long-name.csv"}];
  input.listeners.change();
  assert.equal(name.textContent, "collectr-snapshot-2026-12-10-with-a-very-long-name.csv");
  assert.ok(classes.has("has-file"));
  input.files = [];
  input.listeners.change();
  assert.equal(name.textContent, "No file chosen");
  assert.ok(!classes.has("has-file"));
});

test("the full printing label shows under its select only when the select cuts it off", () => {
  // 8px per character; a 400px select with 48px of padding shows 44 characters.
  const run = (label, {width = 400, styles = true} = {}) => {
    const full = {textContent: "", hidden: true};
    const controls = {
      'input[type="checkbox"]': {checked: false, disabled: false},
      select: {value: "7", clientWidth: width, selectedOptions: [{textContent: label, dataset: {quantity: "1"}}]},
      'input[type="number"]': null,
      "[data-current]": {textContent: ""}, "[data-proposed]": {textContent: ""}, "[data-printing-full]": full,
    };
    const row = {dataset: {quantity: "1", newIdentity: ""}, querySelector: (selector) => controls[selector]};
    const form = {dataset: {kind: "snapshot", basis: ""}, querySelectorAll: () => [row], querySelector: () => null, addEventListener() {}};
    const canvas = {getContext: () => ({font: "", measureText: (text) => ({width: text.length * 8})})};
    const context = {document: {querySelector: () => form, querySelectorAll: () => [], createElement: () => canvas}};
    if (styles) context.getComputedStyle = () => ({font: "14px sans-serif", paddingLeft: "12px", paddingRight: "36px"});
    runInNewContext(script, context);
    return full;
  };
  const long = "Sheoldred, the Apocalypse · DMU #107 · Non-foil · Qty 1";
  const cut = run(long);
  assert.equal(cut.hidden, false);
  assert.equal(cut.textContent, long);
  const short = run("The One Ring · LTR #246 · Foil · Qty 1");
  assert.equal(short.hidden, true);
  assert.equal(short.textContent, "");
  assert.equal(run(long, {width: 600}).hidden, true, "a wide select shows the whole label");
  assert.equal(run(long, {styles: false}).hidden, true, "nothing extra without layout information");
});
