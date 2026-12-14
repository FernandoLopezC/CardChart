const {readFileSync} = require("node:fs");
const {runInNewContext} = require("node:vm");
const {test} = require("node:test");
const assert = require("node:assert/strict");
const script = readFileSync("cardchart/static/reconciliation.js", "utf8");

function preview(kind, basis, inputs, {applyCount = null, applyButton = null, confirmed = null, applyHint = null} = {}) {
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
    querySelector: (selector) => ({"[data-apply-count]": applyCount, "[data-apply-button]": applyButton, 'input[name="confirmed"]': confirmed, "[data-apply-hint]": applyHint}[selector] ?? null),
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
  assert.equal(applyCount.textContent, "1 of 2 rows selected");
  result.rows[0].querySelector('input[type="checkbox"]').checked = true;
  result.listeners.change();
  assert.equal(applyCount.textContent, "2 of 2 rows selected");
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

test("Apply stays disabled until the confirmation is ticked and at least one row is selected", () => {
  const applyButton = {disabled: false};
  const confirmed = {checked: false};
  const result = preview("snapshot", "", [{checked: false, total: 3}], {applyButton, confirmed});
  assert.equal(applyButton.disabled, true, "nothing selected, nothing confirmed");
  result.rows[0].querySelector('input[type="checkbox"]').checked = true;
  result.listeners.change();
  assert.equal(applyButton.disabled, true, "a row is selected but the confirmation is not ticked");
  confirmed.checked = true;
  result.listeners.change();
  assert.equal(applyButton.disabled, false, "confirmed with a selected row");
  result.rows[0].querySelector('input[type="checkbox"]').checked = false;
  result.listeners.change();
  assert.equal(applyButton.disabled, true, "confirmed but no row selected");
});

test("the printing select carries its full label as a tooltip, and none for a new printing", () => {
  const run = (value, label) => {
    const select = {value, title: "stale", selectedOptions: [{textContent: ` ${label} `, dataset: {quantity: "1"}}]};
    const controls = {
      'input[type="checkbox"]': {checked: false, disabled: false}, select, 'input[type="number"]': null,
      "[data-current]": {textContent: ""}, "[data-proposed]": {textContent: ""},
    };
    const row = {dataset: {quantity: "1", newIdentity: ""}, querySelector: (selector) => controls[selector]};
    const form = {dataset: {kind: "snapshot", basis: ""}, querySelectorAll: () => [row], querySelector: () => null, addEventListener() {}};
    runInNewContext(script, {document: {querySelector: () => form, querySelectorAll: () => []}});
    return select.title;
  };
  const long = "Sheoldred, the Apocalypse · DMU #107 · Non-foil · Qty 1";
  assert.equal(run("7", long), long);
  assert.equal(run("", "New printing from saved Scryfall card data"), "");
});

test("the bar says why Apply is disabled while rows are selected and the confirmation is not ticked", () => {
  const applyHint = {hidden: false};
  const confirmed = {checked: false};
  const result = preview("snapshot", "", [{checked: false, total: 3}], {applyButton: {disabled: false}, confirmed, applyHint});
  assert.equal(applyHint.hidden, true, "no row selected: nothing to explain");
  result.rows[0].querySelector('input[type="checkbox"]').checked = true;
  result.listeners.change();
  assert.equal(applyHint.hidden, false, "selected but not confirmed");
  confirmed.checked = true;
  result.listeners.change();
  assert.equal(applyHint.hidden, true, "confirmed: Apply is enabled");
});

test("a scroll hint shows only while its table overflows, at any width", () => {
  const hint = {dataset: {scrollHint: "sample-wrap"}, hidden: false, classList: {added: [], add(c) { this.added.push(c); }}};
  const wrap = {scrollWidth: 900, clientWidth: 700};
  let onResize = null;
  const window = {addEventListener: (event, handler) => { if (event === "resize") onResize = handler; }};
  runInNewContext(script, {window, document: {querySelector: () => null, getElementById: id => id === "sample-wrap" ? wrap : null,
    querySelectorAll: selector => selector === "[data-scroll-hint]" ? [hint] : []}});
  assert.equal(hint.hidden, false);
  assert.deepEqual(hint.classList.added, ["is-measured"]);
  wrap.clientWidth = 900; onResize();
  assert.equal(hint.hidden, true, "no hint once the table fits");
});
