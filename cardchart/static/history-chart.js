(() => {
  // Value-over-time chart: warm unfilled line, square teal cursor, client-side ranges.
  const NS = 'http://www.w3.org/2000/svg';
  const MINUS = '\u2212';
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const RANGES = {'1m': 30, '3m': 91, '6m': 182, all: null};
  const DAY = 86400000;
  const PLOT = {left: 6, right: 794, top: 12, bottom: 238, tick: 246};
  const HINT = 'Hover, tap or use the arrow keys to inspect one';

  const grouped = number => number.replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  function money(value, places = 2) {
    const fixed = Math.abs(value).toFixed(places);
    const [whole, fraction] = fixed.split('.');
    const sign = value < 0 && Number(fixed) !== 0 ? MINUS : '';
    return `${sign}\u00a3${grouped(whole)}${fraction ? `.${fraction}` : ''}`;
  }
  function signedMoney(value) {
    const rounded = Number(Math.abs(value).toFixed(2));
    return `${rounded === 0 ? '' : value > 0 ? '+' : MINUS}${money(Math.abs(value))}`;
  }
  function signedPercent(value) {
    const rounded = Number(Math.abs(value).toFixed(1));
    return `${rounded === 0 ? '' : value > 0 ? '+' : MINUS}${Math.abs(value).toFixed(1)}%`;
  }
  function shortDate(time) {
    const moment = new Date(time);
    return `${moment.getUTCDate()} ${MONTHS[moment.getUTCMonth()]} ${moment.getUTCFullYear()}`;
  }
  // Compact end dates for a narrow axis: "12 Aug" when both ends share a year (the readout above
  // names the full range), otherwise "Aug 2025".
  function compactDate(time, sameYear) {
    const moment = new Date(time);
    return sameYear ? `${moment.getUTCDate()} ${MONTHS[moment.getUTCMonth()]}` : `${MONTHS[moment.getUTCMonth()]} ${moment.getUTCFullYear()}`;
  }
  const LABEL_GAP = 8;
  const widthOf = element => {
    const box = element && element.getBoundingClientRect ? element.getBoundingClientRect() : null;
    return box && box.width ? box.width : 0;
  };
  function direction(value) {
    if (value === null) return 'none';
    const rounded = Number(Math.abs(value).toFixed(2));
    return rounded === 0 ? 'flat' : value > 0 ? 'up' : 'down';
  }
  function svgLine(parent, x1, y1, x2, y2, cls) {
    const line = document.createElementNS(NS, 'line');
    line.setAttribute('x1', x1); line.setAttribute('x2', x2); line.setAttribute('y1', y1); line.setAttribute('y2', y2);
    if (cls) line.setAttribute('class', cls);
    parent.append(line);
  }
  function clear(element) { if (element.replaceChildren) element.replaceChildren(); else element.children = []; }
  // Rounded ("nice") axis: about four steps of 1, 2, 2.5 or 5 times a power of ten that cover low..high.
  function niceScale(low, high) {
    if (high === low) return {low, high, step: 0, ticks: [high]};
    const raw = (high - low) / 4;
    const power = 10 ** Math.floor(Math.log10(raw));
    const step = [1, 2, 2.5, 5, 10].map(factor => factor * power).find(candidate => candidate >= raw - 1e-9);
    const start = Math.floor(low / step + 1e-9) * step, end = Math.ceil(high / step - 1e-9) * step;
    const ticks = [];
    for (let value = end; value >= start - step / 2; value -= step) ticks.push(Number(value.toFixed(6)));
    return {low: start, high: end, step, ticks};
  }
  const SNAPSHOT_PREVIEW = 10;

  document.querySelectorAll('[data-history-chart]').forEach(chart => {
    const all = JSON.parse(chart.dataset.points).map(point => {
      const value = point.gbp === null || point.gbp === '' ? null : Number(point.gbp);
      return {...point, value: Number.isFinite(value) ? value : null, time: Date.parse(point.observed_at)};
    });
    if (all.length < 2) return;
    const find = selector => chart.querySelector(selector);
    // The plot is the chart's only svg with role=img (the readout's direction icons are svgs too).
    const svg = find('svg[role="img"]'), lines = find('.chart-lines'), grid = find('.chart-grid');
    const cursor = find('.chart-cursor'), marker = find('.chart-marker');
    const axis = find('[data-chart-axis]'), status = find('[data-chart-status]');
    const readout = find('.chart-readout');
    const out = {
      value: find('[data-readout-value]'), date: find('[data-readout-date]'),
      meta: find('[data-readout-meta]'), change: find('[data-readout-change]'),
      first: find('[data-chart-first]'), last: find('[data-chart-last]'),
    };
    const changeBox = find('[data-readout-change-box]');
    const changeIcons = changeBox && changeBox.querySelectorAll ? Array.from(changeBox.querySelectorAll('[data-dir]')) : [];
    const section = chart.closest ? chart.closest('.history-section') : null;
    const scope = section || chart;
    const switcher = scope.querySelector('[data-chart-ranges]');
    const mids = find('[data-chart-mid]');
    const table = scope.querySelector('[data-snapshot-rows]');
    const tableCount = scope.querySelector('[data-snapshot-count]');
    const tableToggle = scope.querySelector('[data-snapshot-toggle]');
    let expanded = false;
    if (tableToggle) {
      tableToggle.addEventListener('click', () => {
        expanded = true;
        syncTable();
        // The button hides itself, so focus moves to the table it expanded.
        const element = table.closest ? table.closest('table') : null;
        if (element && element.focus) { element.setAttribute('tabindex', '-1'); element.focus({preventScroll: true}); }
        if (status) status.textContent = `Showing all ${points.length} snapshots in the table.`;
      });
    }
    const hero = chart.dataset.periodTarget && document.querySelector ? document.querySelector(chart.dataset.periodTarget) : null;
    // 'collection' points are collection totals; 'card' points are one card's unit guide value.
    const cardSubject = chart.dataset.subject === 'card';
    const unavailable = cardSubject ? 'No guide price' : 'Value unavailable';
    const timed = all.every(point => Number.isFinite(point.time)) && all[all.length - 1].time > all[0].time;

    function inRange(key) {
      const days = RANGES[key];
      if (!days || !timed) return all;
      const start = all[all.length - 1].time - days * DAY;
      return all.filter(point => point.time >= start);
    }

    let points = all, coords = [], selected = all.length - 1, announceTimer = null;

    // End and intermediate date labels; re-run when the text size changes the row's height.
    function layoutDates(first, last, spread) {
      if (out.first) out.first.textContent = timed ? shortDate(first) : points[0].observed_at;
      if (out.last) out.last.textContent = timed ? shortDate(last) : points[points.length - 1].observed_at;
      // Intermediate date ticks: evenly spaced in time, as many as fit the plot width without touching
      // each other or the end dates (measured, so enlarged text drops them). If the end dates alone
      // still collide, they shorten.
      if (mids) {
        clear(mids);
        const width = svg.getBoundingClientRect().width || 0;
        const most = !spread ? 0 : width >= 640 ? 3 : width >= 280 ? 1 : 0;
        const fitsWith = ticks => {
          let right = widthOf(out.first);
          for (const {tick, fraction} of ticks) {
            const half = widthOf(tick) / 2, centre = fraction * width;
            if (centre - half < right + LABEL_GAP) return false;
            right = centre + half;
          }
          return right + LABEL_GAP <= width - widthOf(out.last);
        };
        for (const count of [3, 1, 0].filter(candidate => candidate <= most)) {
          const ticks = [];
          for (let index = 1; index <= count; index++) {
            const fraction = index / (count + 1);
            const tick = document.createElement('span');
            tick.textContent = shortDate(first + (last - first) * fraction);
            if (tick.style && tick.style.setProperty) tick.style.setProperty('--x', `${(fraction * 100).toFixed(2)}%`);
            mids.append(tick);
            ticks.push({tick, fraction});
          }
          if (!count || fitsWith(ticks)) break;
          clear(mids);
        }
        // The date row is narrower than the plot (padding and gap), so a rendered row checks its own
        // overflow; without layout (tests) the plot width stands in.
        const row = out.first && out.first.parentElement;
        const collide = row && row.clientWidth ? row.scrollWidth > row.clientWidth
          : widthOf(out.first) + widthOf(out.last) + LABEL_GAP > width;
        if (timed && width && out.first && out.last && collide) {
          const sameYear = new Date(first).getUTCFullYear() === new Date(last).getUTCFullYear();
          out.first.textContent = compactDate(first, sameYear);
          out.last.textContent = compactDate(last, sameYear);
        }
      }
    }

    function render() {
      clear(grid); clear(lines); if (axis) clear(axis);
      const valid = points.map(point => point.value).filter(value => value !== null);
      const scale = niceScale(valid.length ? Math.min(...valid) : 0, valid.length ? Math.max(...valid) : 0);
      const {high, low} = scale;
      const flat = high === low;
      const height = PLOT.bottom - PLOT.top;
      const yFor = value => flat ? PLOT.top + height / 2 : PLOT.bottom - (value - low) * height / (high - low);
      const first = points[0].time, last = points[points.length - 1].time;
      const spread = timed && last > first;
      coords = points.map((point, index) => ({
        x: spread ? PLOT.left + (point.time - first) * (PLOT.right - PLOT.left) / (last - first)
          : PLOT.left + index * (PLOT.right - PLOT.left) / Math.max(1, points.length - 1),
        y: point.value === null ? null : yFor(point.value),
      }));
      // Gridlines carry the axis at rounded steps; the plot spans the first to the last gridline.
      const ticks = valid.length ? scale.ticks : [];
      const places = flat ? (high >= 100 ? 0 : 2) : Number.isInteger(scale.step) ? 0 : 2;
      let widest = 0;
      ticks.forEach(value => {
        const y = yFor(value);
        svgLine(grid, PLOT.left, y, PLOT.right, y);
        if (axis) {
          const label = document.createElement('span');
          label.textContent = money(value, places);
          if (label.style && label.style.setProperty) label.style.setProperty('--y', `${((y / 250) * 100).toFixed(2)}%`);
          axis.append(label);
          widest = Math.max(widest, label.textContent.length);
        }
      });
      if (axis && axis.style && axis.style.setProperty) axis.style.setProperty('--axis-ch', `${widest}ch`);
      coords.forEach(point => svgLine(grid, point.x, PLOT.bottom, point.x, PLOT.tick, 'chart-tick'));
      let run = [];
      const draw = () => {
        if (run.length > 1) {
          const line = document.createElementNS(NS, 'polyline');
          line.setAttribute('points', run.join(' ')); line.setAttribute('class', 'chart-line');
          lines.append(line);
        }
        run = [];
      };
      coords.forEach(point => { if (point.y === null) draw(); else run.push(`${point.x},${point.y}`); });
      draw();
      layoutDates(first, last, spread);
      updateHero();
      syncTable();
      rest();
    }

    // Snapshot table: all rows are in the HTML (without scripts all show). The rows follow the selected
    // range; the latest ten show until "Show all N snapshots" expands the table in place.
    function syncTable() {
      if (!table) return;
      const shown = new Set(points.map(point => point.observed_at));
      const rows = Array.from(table.rows);
      let visible = 0;
      rows.forEach(row => {
        const inRange = shown.has(row.dataset.observedAt);
        if (inRange) visible += 1;
        row.hidden = !inRange || (!expanded && visible > SNAPSHOT_PREVIEW);
      });
      if (tableCount) tableCount.textContent = `${visible} ${visible === 1 ? 'snapshot' : 'snapshots'}`;
      if (tableToggle) {
        tableToggle.hidden = expanded || visible <= SNAPSHOT_PREVIEW;
        tableToggle.textContent = `Show all ${visible} snapshots`;
      }
    }

    function label(point) { return timed ? shortDate(point.time) : point.observed_at; }

    function moveCursor(index) {
      selected = Math.max(0, Math.min(points.length - 1, index));
      const p = coords[selected];
      cursor.setAttribute('x1', p.x); cursor.setAttribute('x2', p.x);
      cursor.setAttribute('y1', PLOT.top); cursor.setAttribute('y2', PLOT.bottom);
      marker.setAttribute('visibility', p.y === null ? 'hidden' : 'visible');
      if (p.y !== null) {
        const bounds = svg.getBoundingClientRect();
        const width = 8 * 800 / (bounds.width || 800), height = 8 * 250 / (bounds.height || 250);
        marker.setAttribute('x', p.x - width / 2); marker.setAttribute('y', p.y - height / 2);
        marker.setAttribute('width', width); marker.setAttribute('height', height);
      }
    }

    // At rest the readout names the range only: the hero already shows the latest value and the
    // period change, so repeating them under the chart heading would say the same thing twice.
    function rest() {
      moveCursor(points.length - 1);
      if (readout && readout.setAttribute) readout.setAttribute('data-readout-state', 'rest');
      out.date.textContent = `${label(points[0])} – ${label(points[points.length - 1])}`;
      out.value.textContent = '';
      if (out.change) { out.change.textContent = ''; setChangeTone('none', false); }
      setMetaText(`${points.length} snapshots. ${HINT}.`);
    }

    // The change sits in a box with three direction icons (data-dir up, down, flat); the box carries
    // the colour class. Without the box (older markup) the change element itself takes the class.
    function setChangeTone(dir, withIcon) {
      const target = changeBox || out.change;
      if (!target) return;
      target.className = `chart-readout-change text-${dir}`;
      changeIcons.forEach(icon => { icon.hidden = !withIcon || icon.dataset.dir !== dir; });
    }

    // Changes are measured from the first priced snapshot of the range: an unpriced start has no value.
    function basePoint() { return points.find(point => point.value !== null) || points[0]; }

    function changeFor(index) {
      const start = basePoint(), base = start.value, value = points[index].value;
      if (base === null || value === null || points.indexOf(start) > index || (start === points[index] && index > 0)) return {amount: null, percent: null};
      return {amount: value - base, percent: base ? (value - base) * 100 / base : null};
    }

    function updateHero() {
      if (!hero) return;
      const {amount, percent} = changeFor(points.length - 1);
      const dir = direction(amount);
      const delta = hero.querySelector('[data-period-delta]');
      delta.className = `delta delta-${dir}`;
      hero.querySelectorAll('[data-dir]').forEach(icon => { icon.hidden = icon.dataset.dir !== (dir === 'none' ? 'flat' : dir); });
      hero.querySelector('[data-period-amount]').textContent = amount === null ? 'Unavailable' : signedMoney(amount);
      const percentNode = hero.querySelector('[data-period-percent]');
      percentNode.hidden = percent === null || amount === null;
      percentNode.textContent = percent === null ? '' : signedPercent(percent);
      const since = label(basePoint());
      hero.querySelector('[data-period-since]').textContent = since;
    }

    // Collection facts under an inspected point use the shared separator list ("133 cards · 59 of 64
    // lines priced"); the announcement reads them as one sentence with commas.
    let metaText = null;
    function setMeta(items) {
      metaText = items.join(', ');
      out.meta.textContent = '';
      if (out.meta.replaceChildren) out.meta.replaceChildren();
      const list = document.createElement('span');
      list.className = 'sep-list';
      items.forEach(item => {
        const node = document.createElement('span');
        node.className = 'sep-item';
        node.textContent = item;
        list.append(node);
      });
      out.meta.append(list);
    }
    function setMetaText(text) { metaText = null; out.meta.textContent = text; }

    function readoutText() {
      return [out.date, out.value, out.change, out.meta].filter(Boolean)
        .map(node => (node === out.meta && metaText !== null ? metaText : node.textContent)).filter(Boolean).join(', ');
    }

    function show(index) {
      moveCursor(index);
      const point = points[selected];
      if (readout && readout.setAttribute) readout.setAttribute('data-readout-state', 'inspect');
      out.value.textContent = point.value === null ? unavailable : `\u2248 ${money(point.value)}`;
      out.date.textContent = label(point);
      if (cardSubject) {
        setMetaText(`${point.quantity} ${point.quantity === 1 ? 'copy' : 'copies'} held`);
      } else {
        const changes = point.quantity_changes || [];
        const added = changes.reduce((sum, entry) => sum + Math.max(0, entry.quantity_change), 0);
        const removed = changes.reduce((sum, entry) => sum + Math.max(0, -entry.quantity_change), 0);
        const meta = [`${point.quantity} ${point.quantity === 1 ? 'card' : 'cards'}`, `${point.priced_count} of ${point.inventory_count} lines priced`];
        if (selected > 0 && (added || removed)) meta.push(`${added} added, ${removed} removed since previous snapshot`);
        setMeta(meta);
      }
      if (out.change) {
        const {amount, percent} = changeFor(selected);
        const since = label(basePoint());
        // The same up, down or flat icon that ui.delta shows; none at the start of the range.
        setChangeTone(direction(amount), selected > 0 && amount !== null);
        out.change.textContent = selected === 0 ? `Start of range` : amount === null ? `Change since ${since} unavailable`
          : `${signedMoney(amount)}${percent === null ? '' : ` (${signedPercent(percent)})`} since ${since}`;
      }
    }

    function announce() {
      if (!status) return;
      clearTimeout(announceTimer);
      announceTimer = setTimeout(() => { status.textContent = readoutText(); }, 700);
    }

    function nearest(event) {
      const rect = svg.getBoundingClientRect();
      const x = (event.clientX - rect.left) * 800 / rect.width;
      return coords.reduce((best, p, index) => Math.abs(p.x - x) < Math.abs(coords[best].x - x) ? index : best, 0);
    }
    svg.addEventListener('pointermove', event => show(nearest(event)));
    svg.addEventListener('pointerdown', event => show(nearest(event)));
    svg.addEventListener('pointerleave', event => { if (event.pointerType === 'mouse') rest(); });
    svg.addEventListener('blur', () => rest());
    svg.addEventListener('keydown', event => {
      let next = selected;
      if (event.key === 'ArrowLeft') next--;
      else if (event.key === 'ArrowRight') next++;
      else if (event.key === 'Home') next = 0;
      else if (event.key === 'End') next = points.length - 1;
      else return;
      event.preventDefault();
      show(next);
      announce();
    });

    if (switcher) {
      const buttons = Array.from(switcher.querySelectorAll('[data-range]'));
      let available = 0;
      buttons.forEach(button => {
        const usable = button.dataset.range === 'all' || (timed && inRange(button.dataset.range).length >= 2);
        button.hidden = !usable;
        available += usable ? 1 : 0;
        button.addEventListener('click', () => {
          points = inRange(button.dataset.range);
          buttons.forEach(other => other.setAttribute('aria-pressed', String(other === button)));
          render();
          if (status) status.textContent = `Showing ${button.dataset.label || button.textContent}. ${readoutText()}`;
        });
      });
      switcher.hidden = available < 2;
    }
    render();
    // Enlarged text (zoom or a user font size) after the first render: fit the labels again. The end
    // date's box resizes with its text; only a change of the row's font size triggers a new fit, so
    // shortening the labels here cannot loop.
    const dateRow = out.last && out.last.parentElement;
    if (dateRow && typeof ResizeObserver === 'function' && typeof getComputedStyle === 'function') {
      let fontSize = getComputedStyle(dateRow).fontSize;
      new ResizeObserver(() => {
        const now = getComputedStyle(dateRow).fontSize;
        if (now === fontSize || !points.length) return;
        fontSize = now;
        layoutDates(points[0].time, points[points.length - 1].time, timed && points[points.length - 1].time > points[0].time);
      }).observe(out.last);
    }
  });
})();
