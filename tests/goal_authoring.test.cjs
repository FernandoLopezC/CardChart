const {readFileSync} = require("node:fs");
const {runInNewContext} = require("node:vm");
const {test} = require("node:test");
const assert = require("node:assert/strict");

const script = readFileSync("cardchart/static/goal_authoring.js", "utf8");

class Element {
  constructor(value = "") {
    this.value = value;
    this.options = [];
    this.dataset = {};
    this.hidden = false;
    this.textContent = "";
    this.disabled = false;
    this.listeners = {};
    this.children = [];
    this.attributes = {};
    const classes = new Set();
    this.classes = classes;
    this.classList = {
      add: (name) => classes.add(name),
      toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)),
    };
  }
  addEventListener(name, fn) { this.listeners[name] = fn; }
  replaceChildren(...children) { this.children = children; }
  append(...children) { this.children.push(...children); }
  setAttribute(name, value) { this.attributes[name] = value; }
  getAttribute(name) { return this.attributes[name]; }
  removeAttribute(name) { delete this.attributes[name]; }
}

const STATES = ["#preview-empty", "#preview-loading", "#preview-error", "#preview-results"];
const visibleStates = (elements) => STATES.filter((selector) => !elements[selector].hidden);
// Depth-first search through appended children (tiles nest the check box under the art).
const findChild = (element, predicate) => {
  for (const child of element.children) {
    if (typeof child !== "object") continue;
    if (predicate(child)) return child;
    const nested = findChild(child, predicate);
    if (nested) return nested;
  }
  return undefined;
};

async function mount(initial, responses, {fetchImpl, extra = {}} = {}) {
  const elements = Object.fromEntries([
    "#set-search", "#set-code", "#goal-language", "#collector-from",
    "#collector-to", "#metadata-filters", "#selected-entry-keys",
    "#review-selected", "#selection-count", "#preview-empty",
    "#preview-loading", "#preview-error", "#preview-results",
    "#treatment-filters", "#selected-card-preview", "#preview-card-grid",
    "#visible-count", "#select-visible", "#deselect-visible",
    "#toggle-selected-only", "#preview-error-message",
  ].map((selector) => [selector, new Element()]));
  Object.assign(elements, extra);
  elements["#set-code"].value = "tst";
  elements["#set-code"].options = [new Element("")];
  elements["#goal-language"].value = "en";
  elements["#selected-entry-keys"].value = initial;
  const form = Object.assign(new Element(), {
    dataset: {previewUrl: "/preview"},
    querySelector: (selector) => elements[selector],
  });
  let responseIndex = 0;
  runInNewContext(script, {
    document: {
      querySelector: () => form,
      createElement: () => new Element(),
      createTextNode: (text) => text,
    },
    window: {clearTimeout, setTimeout},
    URLSearchParams,
    AbortController,
    fetch: fetchImpl || (async () => ({
      ok: true,
      json: async () => responses[responseIndex++],
    })),
  });
  await new Promise((resolve) => setImmediate(resolve));
  return {elements, form};
}

async function selectedKeys(initial, responses, changeSet = false) {
  const {elements} = await mount(initial, responses);
  if (changeSet) {
    elements["#set-code"].value = "other";
    await elements["#set-code"].listeners.change();
  }
  return JSON.parse(elements["#selected-entry-keys"].value);
}

const entry = (key) => ({
  key, name: key, image_url: "", collector_number: key,
  version_count: 1, treatment_keys: ["base"], treatments: [],
});
const payload = (...keys) => ({
  entries: keys.map(entry), treatments: [{key: "base", label: "Base", count: keys.length}],
});

test("fresh form selects all preview entries", async () => {
  assert.deepEqual(await selectedKeys("", [payload("a", "b")]), ["a", "b"]);
});

test("validation resubmission restores the submitted subset", async () => {
  assert.deepEqual(await selectedKeys('["b"]', [payload("a", "b", "c")]), ["b"]);
});

test("submitted empty selection stays empty and malformed input defaults to all", async () => {
  assert.deepEqual(await selectedKeys("[]", [payload("a")]), []);
  assert.deepEqual(await selectedKeys("not-json", [payload("a")]), ["a"]);
});

test("submitted selection is intersected with available preview keys", async () => {
  assert.deepEqual(await selectedKeys('["b", "gone"]', [payload("a", "b")]), ["b"]);
});

test("changing sets keeps the existing select-all behavior", async () => {
  assert.deepEqual(
    await selectedKeys('["b"]', [payload("a", "b"), payload("x", "y")], true),
    ["x", "y"],
  );
});

test("a card removed by hand stays removed when a filter is narrowed and widened again", async () => {
  const {elements} = await mount("", [payload("a", "b", "c"), payload("b", "c"), payload("a", "b", "c")]);
  const checkbox = findChild(elements["#preview-card-grid"].children[0], (child) => child.type === "checkbox");
  checkbox.checked = false;
  checkbox.listeners.change();
  await elements["#goal-language"].listeners.change();
  assert.deepEqual(JSON.parse(elements["#selected-entry-keys"].value), ["b", "c"]);
  await elements["#goal-language"].listeners.change();
  assert.deepEqual(JSON.parse(elements["#selected-entry-keys"].value), ["b", "c"]);
});

test("the preview shows exactly one state at a time", async () => {
  let release;
  const pending = new Promise((resolve) => { release = resolve; });
  const {elements} = await mount("", [], {fetchImpl: () => pending});
  assert.deepEqual(visibleStates(elements), ["#preview-loading"]);
  release({ok: true, json: async () => payload("a")});
  await new Promise((resolve) => setImmediate(resolve));
  assert.deepEqual(visibleStates(elements), ["#preview-results"]);

  elements["#set-code"].value = "";
  await elements["#set-code"].listeners.change();
  assert.deepEqual(visibleStates(elements), ["#preview-empty"]);
});

test("a failed preview shows only the error notice with the server message", async () => {
  const {elements} = await mount("", [], {
    fetchImpl: async () => ({ok: false, json: async () => ({error: "No Scryfall cards matched those filters."})}),
  });
  assert.deepEqual(visibleStates(elements), ["#preview-error"]);
  assert.equal(elements["#preview-error-message"].textContent, "No Scryfall cards matched those filters.");
});

test("toggling a gallery tile updates its state text and the submitted keys", async () => {
  const {elements} = await mount("", [payload("a", "b")]);
  const tiles = elements["#preview-card-grid"].children;
  assert.equal(tiles.length, 2);
  assert.equal(tiles[0].className, "preview-card");
  const checkbox = findChild(tiles[0], (child) => child.type === "checkbox");
  const state = findChild(tiles[0], (child) => child.className === "preview-card-state");
  assert.equal(state.textContent, "Included");
  assert.ok(tiles[0].classes.has("selected"));

  checkbox.checked = false;
  checkbox.listeners.change();
  assert.equal(state.textContent, "Not included");
  assert.ok(!tiles[0].classes.has("selected"));
  assert.deepEqual(JSON.parse(elements["#selected-entry-keys"].value), ["b"]);
  assert.equal(elements["#selection-count"].textContent, "1 of 2 selected");
  assert.equal(elements["#review-selected"].disabled, false);

  const other = findChild(tiles[1], (child) => child.type === "checkbox");
  other.checked = false;
  other.listeners.change();
  assert.equal(elements["#review-selected"].disabled, true);
});

test("treatment chips are pressed buttons that filter the gallery", async () => {
  const response = {
    entries: [
      {...entry("a"), treatment_keys: ["base"]},
      {...entry("b"), treatment_keys: ["showcase"]},
    ],
    treatments: [{key: "base", label: "Base", count: 1}, {key: "showcase", label: "Showcase", count: 1}],
  };
  const {elements} = await mount("", [response]);
  const chips = elements["#treatment-filters"].children;
  assert.equal(chips[1].getAttribute("aria-pressed"), "true");
  chips[1].listeners.click();
  assert.equal(chips[1].getAttribute("aria-pressed"), "false");
  assert.equal(elements["#preview-card-grid"].children.length, 1);
  assert.equal(elements["#visible-count"].textContent, "Showing 1 of 2");
  assert.deepEqual(JSON.parse(elements["#selected-entry-keys"].value), ["a", "b"]);
});

test("loading cards says so in the footer instead of asking for a set", async () => {
  const {elements} = await mount("", [], {fetchImpl: () => new Promise(() => {})});
  assert.equal(elements["#selection-count"].textContent, "Loading cards…");
});

test("a preview error about the collector range is shown at both range fields", async () => {
  const from = Object.assign(new Element("50"), {id: "collector-from", name: "collector_from"});
  const to = new Element("1");
  to.setAttribute("aria-describedby", "collector-hint");
  const error = Object.assign(new Element(), {id: "collector-error", hidden: true});
  const text = new Element();
  error.querySelector = () => text;
  const message = "The first collector number must not be higher than the last.";
  const responses = [{ok: false, json: async () => ({error: message, fields: ["collector_from", "collector_to"]})},
    {ok: true, json: async () => payload("a")}];
  let call = 0;
  const {elements} = await mount("", [], {
    fetchImpl: async () => responses[call++],
    extra: {
      '[name="collector_from"]': from, '[name="collector_to"]': to,
      '[data-field-error~="collector_from"]': error, '[data-field-error~="collector_to"]': error,
    },
  });
  assert.deepEqual(visibleStates(elements), ["#preview-error"]);
  assert.equal(from.getAttribute("aria-invalid"), "true");
  assert.equal(to.getAttribute("aria-invalid"), "true");
  assert.equal(from.getAttribute("aria-describedby"), "collector-error");
  assert.equal(to.getAttribute("aria-describedby"), "collector-error collector-hint");
  assert.equal(error.hidden, false);
  assert.equal(text.textContent, message);
  // The preview panel keeps only a short link to the first field; the message appears once, at the field.
  const panel = elements["#preview-error-message"];
  assert.equal(panel.textContent, "");
  assert.equal(panel.children.length, 1);
  const link = panel.children[0];
  assert.equal(link.textContent, "Check the collector numbers.");
  assert.equal(link.href, "#collector-from");
  let focused = false;
  from.focus = () => { focused = true; };
  link.listeners.click({preventDefault() {}});
  assert.equal(focused, true);

  // A corrected range loads the gallery and clears the field errors.
  await elements["#set-code"].listeners.change();
  assert.deepEqual(visibleStates(elements), ["#preview-results"]);
  assert.equal(from.getAttribute("aria-invalid"), undefined);
  assert.equal(to.getAttribute("aria-describedby"), "collector-hint");
  assert.equal(error.hidden, true);
});
