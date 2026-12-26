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
  // Text labels measure by their length, so date-label fitting can be tested (charWidth: px per character).
  getBoundingClientRect() { return {left: 100, width: this.textContent.length * Element.charWidth, height: 20}; }
}
Element.charWidth = 7;

function mount(points, {ranges = false, subject, table = false, width = 400, charWidth = 7} = {}) {
  Element.charWidth = charWidth;
  const parts = {};
  for (const name of ['svg', 'lines', 'grid', 'cursor', 'marker', 'axis', 'status', 'value', 'date', 'meta', 'change', 'first', 'last', 'mids', 'count', 'toggle']) parts[name] = new Element();
  parts.svg.getBoundingClientRect = () => ({left: 100, width, height: 200});
  // Snapshot table rows, newest first, as the template renders them.
  const rows = points.slice().reverse().map(item => new Element({observedAt: item.observed_at}));
  const tbody = {rows};
  const buttons = ['1m', '3m', '6m', 'all'].map(range => new Element({range, label: range === 'all' ? 'all snapshots' : `${range[0]} months`}));
  const switcher = new Element();
  switcher.querySelectorAll = () => buttons;
  const icons = ['up', 'down', 'flat'].map(dir => new Element({dir}));
  // The readout change box holds the same three direction icons as ui.delta.
  const changeIcons = ['up', 'down', 'flat'].map(dir => new Element({dir}));
  const changeBox = new Element();
  changeBox.querySelectorAll = () => changeIcons;
  const hero = new Element();
  const heroParts = {'[data-period-delta]': new Element(), '[data-period-amount]': new Element(), '[data-period-percent]': new Element(), '[data-period-since]': new Element()};
  hero.querySelector = selector => heroParts[selector];
  hero.querySelectorAll = () => icons;
  const map = {
    'svg[role="img"]': parts.svg, '.chart-lines': parts.lines, '.chart-grid': parts.grid, '.chart-cursor': parts.cursor, '.chart-marker': parts.marker,
    '[data-chart-axis]': parts.axis, '[data-chart-status]': parts.status, '[data-readout-value]': parts.value, '[data-readout-date]': parts.date,
    '[data-readout-meta]': parts.meta, '[data-readout-change]': parts.change, '[data-chart-first]': parts.first, '[data-chart-last]': parts.last,
    '[data-chart-ranges]': ranges ? switcher : null,
    '[data-chart-mid]': parts.mids,
    '[data-readout-change-box]': changeBox,
    '[data-snapshot-rows]': table ? tbody : null,
    '[data-snapshot-count]': table ? parts.count : null,
    '[data-snapshot-toggle]': table ? parts.toggle : null,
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
  return {...parts, rows, buttons, switcher, hero, heroParts, icons, changeBox, changeIcons, key, flush, timers};
}

// The inspected collection facts are one shared separator list: span.sep-list > span.sep-item.
const metaItems = chart => {
  const list = chart.meta.children[chart.meta.children.length - 1];
  assert.equal(list.className, 'sep-list');
  return list.children.map(item => { assert.equal(item.className, 'sep-item'); return item.textContent; });
};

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
  assert.deepEqual(metaItems(chart), ['2 cards', '1 of 2 lines priced'], 'cards first, then lines');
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
  assert.equal(chart.meta.textContent, '3 snapshots. Hover, tap or use the arrow keys to inspect one.');
  assert.deepEqual(chart.changeIcons.map(icon => icon.hidden), [true, true, true], 'no direction icon at rest');
  chart.key('End');
  assert.equal(chart.value.textContent, '≈ £4,693.17');
  assert.equal(chart.date.textContent, '10 Dec 2026');
  assert.deepEqual(metaItems(chart), ['4 cards', '2 of 2 lines priced', '0 added, 1 removed since previous snapshot']);
  assert.equal(chart.change.textContent, '+£821.84 (+21.2%) since 12 Aug 2026');
  assert.equal(chart.changeBox.className, 'chart-readout-change text-up');
  assert.deepEqual(chart.changeIcons.map(icon => icon.hidden), [false, true, true], 'the up icon, as ui.delta shows');
  assert.equal(chart.first.textContent, '12 Aug 2026');
  assert.equal(chart.last.textContent, '10 Dec 2026');
  // The hero shows the same period change as the range's last point.
  assert.equal(chart.heroParts['[data-period-amount]'].textContent, '+£821.84');
  assert.equal(chart.heroParts['[data-period-percent]'].textContent, '+21.2%');
  assert.equal(chart.heroParts['[data-period-since]'].textContent, '12 Aug 2026');
  assert.equal(chart.heroParts['[data-period-delta]'].className, 'delta delta-up');
  assert.deepEqual(chart.icons.map(icon => icon.hidden), [false, true, true]);
  // Axis: rounded steps that cover the low and the high; the top and bottom gridlines frame the plot.
  const labels = chart.axis.children.map(label => label.textContent);
  assert.deepEqual(labels, ['£4,750', '£4,500', '£4,250', '£4,000', '£3,750']);
  assert.equal(chart.axis.children[0].style['--y'], '4.80%');
  assert.equal(chart.axis.children[4].style['--y'], '95.20%');
  assert.equal(chart.axis.style['--axis-ch'], '6ch');
});

test('an unpriced first snapshot does not hide the change: it is measured from the first priced snapshot', () => {
  const chart = mount([point('2026-01-01T07:30:00+00:00', null, {priced_count: 0}), point('2026-01-02T07:30:00+00:00', '10.00'), point('2026-01-11T07:30:00+00:00', '12.50')]);
  assert.equal(chart.heroParts['[data-period-amount]'].textContent, '+£2.50');
  assert.equal(chart.heroParts['[data-period-since]'].textContent, '2 Jan 2026');
  chart.key('End');
  assert.equal(chart.change.textContent, '+£2.50 (+25.0%) since 2 Jan 2026');
});

test('falling values use a true minus sign everywhere', () => {
  const chart = mount([point('2026-01-01T00:00:00+00:00', '1234.50'), point('2026-01-05T00:00:00+00:00', '1000.00')]);
  chart.key('End');
  assert.equal(chart.value.textContent, '≈ £1,000.00');
  assert.equal(chart.change.textContent, `${MINUS}£234.50 (${MINUS}19.0%) since 1 Jan 2026`);
  assert.equal(chart.changeBox.className, 'chart-readout-change text-down');
  assert.deepEqual(chart.changeIcons.map(icon => icon.hidden), [true, false, true], 'the down icon');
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
  assert.match(chart.status.textContent, /^1 Jan 2026, ≈ £10\.00, Start of range, \d+ cards, \d+ of \d+ lines priced/);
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
  assert.deepEqual(chart.axis.children.map(label => label.textContent), ['£220', '£215', '£210', '£205', '£200']);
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
  assert.equal(chart.value.textContent, 'No guide price');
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

test('axis ticks use rounded steps of 1, 2, 2.5 or 5 times a power of ten', () => {
  const labels = (low, high) => mount([point('2026-01-01T00:00:00+00:00', low), point('2026-02-01T00:00:00+00:00', high)]).axis.children.map(label => label.textContent);
  assert.deepEqual(labels('10.20', '11.90'), ['£12.00', '£11.50', '£11.00', '£10.50', '£10.00']);
  assert.deepEqual(labels('3854.00', '4714.00'), ['£4,750', '£4,500', '£4,250', '£4,000', '£3,750']);
  assert.deepEqual(labels('0.12', '0.31'), ['£0.35', '£0.30', '£0.25', '£0.20', '£0.15', '£0.10']);
  assert.deepEqual(labels('100.00', '100.00'), ['£100'], 'a flat line keeps one gridline');
  const values = labels('1234.56', '9876.54').map(text => Number(text.replace(/[£,]/g, '')));
  assert.ok(values.every(value => value % 1000 === 0 || value % 2500 === 0), `steps are round: ${values}`);
});

test('intermediate date ticks sit between the first and last date and follow the plot width', () => {
  const points = [point('2026-08-12T07:30:00+00:00', '10.00'), point('2026-10-11T07:30:00+00:00', '11.00'), point('2026-12-10T07:30:00+00:00', '12.00')];
  const wide = mount(points, {width: 900});
  assert.deepEqual(wide.mids.children.map(tick => tick.style['--x']), ['25.00%', '50.00%', '75.00%']);
  assert.equal(wide.mids.children[1].textContent, '11 Oct 2026');
  const phone = mount(points, {width: 320});
  assert.deepEqual(phone.mids.children.map(tick => tick.textContent), ['11 Oct 2026']);
  assert.equal(mount(points, {width: 200}).mids.children.length, 0, 'too narrow for an intermediate date');
});

test('snapshot table shows the latest ten rows, expands in place and follows the selected range', () => {
  const points = Array.from({length: 25}, (_, index) => point(new Date(Date.UTC(2026, 7, 12) + index * 5 * 86400000).toISOString(), `${100 + index}.00`));
  const chart = mount(points, {ranges: true, table: true});
  const shown = () => chart.rows.filter(row => !row.hidden).length;
  assert.equal(shown(), 10, 'the latest ten rows show');
  assert.equal(chart.rows.slice(0, 10).every(row => !row.hidden), true, 'rows are newest first, so the first ten show');
  assert.equal(chart.count.textContent, '25 snapshots');
  assert.equal(chart.toggle.hidden, false);
  assert.equal(chart.toggle.textContent, 'Show all 25 snapshots');
  const [oneMonth, threeMonths] = chart.buttons;
  oneMonth.listeners.click();
  assert.equal(chart.count.textContent, '7 snapshots', 'the count follows the selected range');
  assert.equal(shown(), 7);
  assert.equal(chart.toggle.hidden, true, 'nothing to expand when the range holds ten rows or fewer');
  threeMonths.listeners.click();
  assert.equal(chart.count.textContent, '19 snapshots');
  assert.equal(shown(), 10);
  assert.equal(chart.toggle.textContent, 'Show all 19 snapshots');
  chart.toggle.listeners.click();
  assert.equal(shown(), 19, 'expanding shows every row in the range');
  assert.equal(chart.toggle.hidden, true);
  assert.equal(chart.rows.slice(19).every(row => row.hidden), true, 'rows before the range stay hidden');
});

test('date labels never collide: intermediate dates drop first, then the end dates shorten', () => {
  const points = [point('2026-08-12T07:30:00+00:00', '10.00'), point('2026-10-11T07:30:00+00:00', '11.00'), point('2026-12-10T07:30:00+00:00', '12.00')];
  // Enlarged text (20px per character): three intermediate dates would overlap at 900px, one fits.
  const large = mount(points, {width: 900, charWidth: 20});
  assert.equal(large.mids.children.length, 1);
  assert.equal(large.first.textContent, '12 Aug 2026');
  // A phone at 200% text: no intermediate date fits and the full end dates would touch, so they shorten.
  const phone = mount(points, {width: 342, charWidth: 16});
  assert.equal(phone.mids.children.length, 0);
  assert.equal(phone.first.textContent, '12 Aug');
  assert.equal(phone.last.textContent, '10 Dec');
  // Across a year boundary the short form keeps the year.
  const years = mount([point('2025-11-02T07:30:00+00:00', '10.00'), point('2026-02-01T07:30:00+00:00', '12.00')], {width: 300, charWidth: 16});
  assert.equal(years.first.textContent, 'Nov 2025');
  assert.equal(years.last.textContent, 'Feb 2026');
  // Normal text keeps the full dates and an intermediate date.
  const normal = mount(points, {width: 342});
  assert.equal(normal.last.textContent, '10 Dec 2026');
  assert.equal(normal.mids.children.length, 1);
});
