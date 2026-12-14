const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const {test} = require('node:test');
const assert = require('node:assert/strict');

const source = readFileSync('cardchart/static/history-chart.js', 'utf8');
const MINUS = '−';

class Element {
  constructor(dataset = {}) { this.listeners = {}; this.attrs = {}; this.children = []; this.dataset = dataset; this.textContent = ''; this.hidden = false; this.className = ''; this.style = {setProperty: (key, value) => { this.style[key] = value; }}; }
  addEventListener(kind, handler) { this.listeners[kind] = handler; }
  setAttribute(key, value) { this.attrs[key] = String(value); }
  append(child) { this.children.push(child); }
  replaceChildren() { this.children = []; }
  getBoundingClientRect() { return {left: 100, width: 400, height: 200}; }
}

function mount(points, {ranges = false, subject} = {}) {
  const parts = {};
  for (const name of ['svg', 'lines', 'grid', 'cursor', 'marker', 'axis', 'status', 'value', 'date', 'meta', 'change', 'first', 'last']) parts[name] = new Element();
  const buttons = ['1m', '3m', '6m', 'all'].map(range => new Element({range, label: range === 'all' ? 'all snapshots' : `${range[0]} months`}));
  const switcher = new Element();
  switcher.querySelectorAll = () => buttons;
  const icons = ['up', 'down', 'flat'].map(dir => new Element({dir}));
  const hero = new Element();
  const heroParts = {'[data-period-delta]': new Element(), '[data-period-amount]': new Element(), '[data-period-percent]': new Element(), '[data-period-since]': new Element()};
  hero.querySelector = selector => heroParts[selector];
  hero.querySelectorAll = () => icons;
  const map = {
    'svg': parts.svg, '.chart-lines': parts.lines, '.chart-grid': parts.grid, '.chart-cursor': parts.cursor, '.chart-marker': parts.marker,
    '[data-chart-axis]': parts.axis, '[data-chart-status]': parts.status, '[data-readout-value]': parts.value, '[data-readout-date]': parts.date,
    '[data-readout-meta]': parts.meta, '[data-readout-change]': parts.change, '[data-chart-first]': parts.first, '[data-chart-last]': parts.last,
    '[data-chart-ranges]': ranges ? switcher : null,
  };
  const chart = {dataset: {points: JSON.stringify(points), periodTarget: '#hero-period', ...(subject ? {subject} : {})}, querySelector: selector => map[selector]};
  const timers = [];
  const document = {
    querySelectorAll: () => [chart],
    querySelector: selector => (selector === '#hero-period' ? hero : null),
    createElementNS: () => new Element(),
    createElement: () => new Element(),
  };
  runInNewContext(source, {document, setTimeout: fn => { timers.push(fn); return timers.length; }, clearTimeout: id => { timers[id - 1] = null; }});
  const key = name => { let prevented = false; parts.svg.listeners.keydown({key: name, preventDefault() { prevented = true; }}); assert.equal(prevented, true); };
  const flush = () => { timers.splice(0).forEach(fn => fn && fn()); };
  return {...parts, buttons, switcher, hero, heroParts, icons, key, flush, timers};
}

const point = (observed_at, gbp, extra = {}) => ({observed_at, gbp, priced_count: 2, inventory_count: 2, quantity: 2, ...extra});

test('history uses dates, keeps unavailable gaps, and supports pointer and keyboard', () => {
  const chart = mount([point('2026-01-01T07:30:00+00:00', '10.00', {priced_count: 1}), point('2026-01-02T07:30:00+00:00', null, {priced_count: 0}), point('2026-01-11T07:30:00+00:00', '20.00')]);
  assert.equal(chart.lines.children.length, 0, 'unavailable observation breaks the line');
  chart.svg.listeners.pointerdown({clientX: 140});
  assert.equal(chart.value.textContent, 'Value unavailable');
  assert.equal(chart.date.textContent, '2 Jan 2026');
  assert.equal(chart.marker.attrs.visibility, 'hidden');
  chart.key('ArrowLeft');
  assert.equal(chart.value.textContent, '≈ £10.00');
  assert.equal(chart.date.textContent, '1 Jan 2026');
  assert.equal(chart.meta.textContent, '1 of 2 lines priced · 2 cards');
  assert.equal(chart.change.textContent, 'Start of range');
  chart.key('End');
  assert.equal(chart.date.textContent, '11 Jan 2026');
  assert.equal(chart.change.textContent, '+£10.00 (+100.0%) since 1 Jan 2026');
  chart.key('Home');
  assert.equal(chart.date.textContent, '1 Jan 2026');
  chart.key('ArrowRight');
  assert.equal(chart.date.textContent, '2 Jan 2026');
  assert.equal(chart.change.textContent, 'Change since 1 Jan 2026 unavailable');
});

test('readout rests on the range, then shows the inspected point with formatted money, dates and signed change', () => {
  const chart = mount([
    point('2026-08-12T07:30:00+00:00', '3871.33'),
    point('2026-09-01T07:30:00+00:00', '4100.00', {quantity: 5, quantity_changes: [{card_id: 1, quantity_change: 3}]}),
    point('2026-12-10T07:30:00+00:00', '4693.17', {quantity: 4, quantity_changes: [{card_id: 2, quantity_change: -1}]}),
  ]);
  // At rest the hero carries the latest value and period change, so the readout names the range only.
  assert.equal(chart.value.textContent, '');
  assert.equal(chart.change.textContent, '');
  assert.equal(chart.date.textContent, '12 Aug 2026 – 10 Dec 2026');
  assert.equal(chart.meta.textContent, '3 snapshots · Hover, tap or use the arrow keys to inspect one');
  chart.key('End');
  assert.equal(chart.value.textContent, '≈ £4,693.17');
  assert.equal(chart.date.textContent, '10 Dec 2026');
  assert.equal(chart.meta.textContent, '2 of 2 lines priced · 4 cards · 0 added, 1 removed since previous snapshot');
  assert.equal(chart.change.textContent, '+£821.84 (+21.2%) since 12 Aug 2026');
  assert.equal(chart.change.className, 'chart-readout-change text-up');
  assert.equal(chart.first.textContent, '12 Aug 2026');
  assert.equal(chart.last.textContent, '10 Dec 2026');
  // The hero shows the same period change as the range's last point.
  assert.equal(chart.heroParts['[data-period-amount]'].textContent, '+£821.84');
  assert.equal(chart.heroParts['[data-period-percent]'].textContent, '+21.2%');
  assert.equal(chart.heroParts['[data-period-since]'].textContent, '12 Aug 2026');
  assert.equal(chart.heroParts['[data-period-delta]'].className, 'delta delta-up');
  assert.deepEqual(chart.icons.map(icon => icon.hidden), [false, true, true]);
  // Axis: high on the top gridline, low on the bottom one, two even steps between.
  const labels = chart.axis.children.map(label => label.textContent);
  assert.deepEqual(labels, ['£4,693', '£4,419', '£4,145', '£3,871']);
  assert.equal(chart.axis.children[0].style['--y'], '4.80%');
  assert.equal(chart.axis.children[3].style['--y'], '95.20%');
  assert.equal(chart.axis.style['--axis-ch'], '6ch');
});

test('falling values use a true minus sign everywhere', () => {
  const chart = mount([point('2026-01-01T00:00:00+00:00', '1234.50'), point('2026-01-05T00:00:00+00:00', '1000.00')]);
  chart.key('End');
  assert.equal(chart.value.textContent, '≈ £1,000.00');
  assert.equal(chart.change.textContent, `${MINUS}£234.50 (${MINUS}19.0%) since 1 Jan 2026`);
  assert.equal(chart.change.className, 'chart-readout-change text-down');
  assert.equal(chart.heroParts['[data-period-amount]'].textContent, `${MINUS}£234.50`);
  assert.equal(chart.heroParts['[data-period-delta]'].className, 'delta delta-down');
  assert.deepEqual(chart.icons.map(icon => icon.hidden), [true, false, true]);
});

test('keyboard inspection announces politely only when inspection pauses; pointer moves stay silent', () => {
  const chart = mount([point('2026-01-01T00:00:00+00:00', '10.00'), point('2026-01-02T00:00:00+00:00', '12.00'), point('2026-01-03T00:00:00+00:00', '11.00')]);
  chart.svg.listeners.pointermove({clientX: 300});
  assert.equal(chart.timers.length, 0);
  assert.equal(chart.status.textContent, '');
  chart.key('ArrowLeft');
  chart.key('ArrowLeft');
  assert.equal(chart.status.textContent, '', 'nothing is announced while keys are still moving');
  chart.flush();
  assert.match(chart.status.textContent, /^1 Jan 2026, ≈ £10\.00, Start of range, /);
  chart.svg.listeners.pointerleave({pointerType: 'mouse'});
  assert.equal(chart.date.textContent, '1 Jan 2026 – 3 Jan 2026', 'leaving with a mouse returns the readout to rest');
  assert.equal(chart.value.textContent, '');
  chart.key('Home');
  chart.svg.listeners.pointerleave({pointerType: 'touch'});
  assert.equal(chart.date.textContent, '1 Jan 2026', 'a touch keeps the inspected point');
});

test('range switch filters client side and hides ranges with fewer than two points', () => {
  const chart = mount([
    point('2026-01-01T00:00:00+00:00', '100.00'),
    point('2026-03-01T00:00:00+00:00', '150.00'),
    point('2026-06-01T00:00:00+00:00', '200.00'),
    point('2026-07-15T00:00:00+00:00', '220.00'),
  ], {ranges: true});
  const [oneMonth, threeMonths, sixMonths, all] = chart.buttons;
  assert.equal(oneMonth.hidden, true, '1M holds a single snapshot');
  assert.deepEqual([threeMonths.hidden, sixMonths.hidden, all.hidden], [false, false, false]);
  assert.equal(chart.switcher.hidden, false);
  assert.equal(chart.first.textContent, '1 Jan 2026', 'All is the default range');
  threeMonths.listeners.click();
  assert.equal(threeMonths.attrs['aria-pressed'], 'true');
  assert.equal(all.attrs['aria-pressed'], 'false');
  assert.equal(chart.first.textContent, '1 Jun 2026');
  assert.equal(chart.last.textContent, '15 Jul 2026');
  assert.equal(chart.date.textContent, '1 Jun 2026 – 15 Jul 2026', 'the resting readout names the selected range');
  chart.key('End');
  assert.equal(chart.change.textContent, '+£20.00 (+10.0%) since 1 Jun 2026');
  assert.equal(chart.heroParts['[data-period-since]'].textContent, '1 Jun 2026');
  assert.equal(chart.heroParts['[data-period-amount]'].textContent, '+£20.00');
  assert.deepEqual(chart.axis.children.map(label => label.textContent), ['£220.00', '£213.33', '£206.67', '£200.00']);
  assert.match(chart.status.textContent, /^Showing 3 months\./);
  chart.key('Home');
  assert.equal(chart.date.textContent, '1 Jun 2026', 'keys stay inside the selected range');
  all.listeners.click();
  assert.equal(chart.first.textContent, '1 Jan 2026');
  assert.equal(chart.heroParts['[data-period-amount]'].textContent, '+£120.00');
});

test('card subject reads one card\'s unit guide value and copies held, never collection coverage', () => {
  const unit = (observed_at, gbp, quantity) => ({observed_at, gbp, quantity});
  const chart = mount([unit('2026-08-12T07:30:00+00:00', '2110.00', 1), unit('2026-09-01T07:30:00+00:00', null, 2), unit('2026-12-10T07:30:00+00:00', '2856.86', 2)], {subject: 'card'});
  chart.key('End');
  assert.equal(chart.value.textContent, '≈ £2,856.86');
  assert.equal(chart.meta.textContent, '2 copies held');
  assert.equal(chart.change.textContent, '+£746.86 (+35.4%) since 12 Aug 2026');
  chart.key('ArrowLeft');
  assert.equal(chart.value.textContent, 'Guide price unavailable');
  chart.key('Home');
  assert.equal(chart.meta.textContent, '1 copy held');
  assert.doesNotMatch(chart.meta.textContent, /lines priced/);
});

test('leaving the chart by keyboard returns the readout to rest', () => {
  const chart = mount([point('2026-01-01T00:00:00+00:00', '10.00'), point('2026-01-02T00:00:00+00:00', '12.00')]);
  chart.key('Home');
  assert.equal(chart.date.textContent, '1 Jan 2026');
  assert.equal(chart.value.textContent, '≈ £10.00');
  chart.svg.listeners.blur();
  assert.equal(chart.date.textContent, '1 Jan 2026 – 2 Jan 2026');
  assert.equal(chart.value.textContent, '');
  assert.equal(chart.change.textContent, '');
  assert.equal(chart.marker.attrs.visibility, 'visible', 'the cursor stays on the latest point at rest');
});
