#!/usr/bin/env node
// Open CardChart pages in headless Chrome and check what HTTP requests cannot: script errors,
// failed requests, layout overflow and accessibility basics. No dependencies: Node 22+ and Chrome.
// Chrome is started with every outside address blocked, so remote card images do not load.
// In Git Bash, set MSYS_NO_PATHCONV=1 so that paths such as /inventory are not rewritten.
//
//   node browse.cjs <base-url> <evidence-dir> [--upload <csv>] <path> [<path> ...]
//
// --upload submits the real import form in the browser first (file chosen through the page).
// Writes <evidence-dir>/browser/<page>-<viewport>.png and browser/report.json; prints a summary.
// Exit code 1 when a page has a script error, a failed request or horizontal overflow.
const {spawn} = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const CHROME = process.env.CHROME_PATH || [
  'C:/Program Files/Google/Chrome/Application/chrome.exe',
  'C:/Program Files (x86)/Google/Chrome/Application/chrome.exe',
  '/usr/bin/google-chrome', '/usr/bin/chromium',
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
].find(candidate => fs.existsSync(candidate));
const VIEWPORTS = [{name: 'desktop', width: 1280, height: 800, mobile: false}, {name: 'phone', width: 390, height: 844, mobile: true}];

// Runs in the page. Returns plain data only.
function audit() {
  const name = el => (el.getAttribute('aria-label') || (el.getAttribute('aria-labelledby') || '').split(' ').map(id => (document.getElementById(id) || {}).textContent || '').join(' ') || el.textContent || el.getAttribute('title') || el.getAttribute('alt') || el.value || '').trim();
  const tag = el => `${el.tagName.toLowerCase()}${el.id ? '#' + el.id : ''}${el.classList.length ? '.' + [...el.classList].slice(0, 2).join('.') : ''}`;
  const visible = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el); return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && Number(s.opacity) > 0; };
  const parse = text => { const m = text.match(/rgba?\(([^)]+)\)/); if (!m) return null; const p = m[1].split(/[ ,/]+/).map(Number); return {r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1}; };
  const lum = c => { const f = v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }; return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b); };
  const background = el => { for (let node = el; node && node.nodeType === 1; node = node.parentElement) { const s = getComputedStyle(node); if (s.backgroundImage !== 'none') return null; const c = parse(s.backgroundColor); if (c && c.a === 1) return c; if (c && c.a > 0) return null; } return {r: 255, g: 255, b: 255, a: 1}; };
  const out = {title: document.title, lang: document.documentElement.lang, h1: document.querySelectorAll('h1').length, overflow: document.documentElement.scrollWidth - window.innerWidth, issues: []};
  const add = (kind, el, detail) => out.issues.push({kind, where: tag(el), detail: detail || ''});
  if (!out.lang) out.issues.push({kind: 'no-lang', where: 'html', detail: ''});
  if (out.h1 !== 1) out.issues.push({kind: 'h1-count', where: 'document', detail: String(out.h1)});
  if (!document.querySelector('main')) out.issues.push({kind: 'no-main', where: 'document', detail: ''});
  const ids = {}; document.querySelectorAll('[id]').forEach(el => { ids[el.id] = (ids[el.id] || 0) + 1; });
  Object.entries(ids).filter(([, count]) => count > 1).forEach(([id, count]) => out.issues.push({kind: 'duplicate-id', where: '#' + id, detail: String(count)}));
  let level = 0; document.querySelectorAll('h1,h2,h3,h4,h5,h6').forEach(el => { if (!visible(el)) return; const now = Number(el.tagName[1]); if (level && now > level + 1) add('heading-skip', el, `h${level} to h${now}`); level = now; });
  document.querySelectorAll('img').forEach(el => { if (!el.hasAttribute('alt')) add('img-no-alt', el, el.getAttribute('src') || ''); });
  document.querySelectorAll('input:not([type=hidden]):not([type=submit]):not([type=button]),select,textarea').forEach(el => {
    if (!visible(el)) return;
    const labelled = (el.labels && el.labels.length) || el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || el.getAttribute('title');
    if (!labelled) add('control-no-label', el, el.getAttribute('name') || '');
  });
  document.querySelectorAll('a[href],button,[role=button]').forEach(el => {
    if (!visible(el)) return;
    if (!name(el) && !el.querySelector('img[alt]:not([alt=""]),svg[aria-label],svg title')) add('no-accessible-name', el, (el.getAttribute('href') || '').slice(0, 60));
    const r = el.getBoundingClientRect();
    if (window.innerWidth < 500 && (r.width < 24 || r.height < 24) && getComputedStyle(el).display !== 'inline') add('small-target', el, `${Math.round(r.width)}x${Math.round(r.height)}`);
  });
  const seen = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    const el = node.parentElement;
    if (!node.textContent.trim() || !el || !visible(el) || el.closest('svg,[aria-hidden=true],.visually-hidden')) continue;
    const s = getComputedStyle(el), fg = parse(s.color), bg = background(el);
    if (!fg || !bg || fg.a < 1) continue;
    const a = lum(fg), b = lum(bg), ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05);
    const size = parseFloat(s.fontSize), large = size >= 24 || (size >= 18.66 && Number(s.fontWeight) >= 700);
    const key = `${tag(el)}|${s.color}`;
    if (ratio < (large ? 3 : 4.5) && !seen.has(key)) { seen.add(key); add('low-contrast', el, `${ratio.toFixed(2)}:1 "${node.textContent.trim().slice(0, 30)}"`); }
  }
  const clipped = [...document.querySelectorAll('body *')].filter(el => visible(el) && el.getBoundingClientRect().right > window.innerWidth + 1 && !el.closest('[class*=scroll],table,pre,.visually-hidden')).slice(0, 5);
  if (out.overflow > 1) clipped.forEach(el => add('overflows-viewport', el, `right edge ${Math.round(el.getBoundingClientRect().right)}`));
  return out;
}

async function main() {
  const args = process.argv.slice(2);
  const upload = args.includes('--upload') ? args.splice(args.indexOf('--upload'), 2)[1] : null;
  const [base, evidence, ...paths] = args;
  if (!base || !evidence || !paths.length) { console.error('usage: browse.cjs <base-url> <evidence-dir> [--upload <csv>] <path>...'); process.exit(2); }
  if (!CHROME) { console.error('Chrome was not found. Set CHROME_PATH.'); process.exit(2); }
  if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(base)) { console.error('Only a local instance (http://127.0.0.1:<port>) is driven.'); process.exit(2); }
  const outDir = path.join(evidence, 'browser');
  fs.mkdirSync(outDir, {recursive: true});
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'verify-cardchart-chrome-'));
  const chrome = spawn(CHROME, ['--headless=new', '--remote-debugging-port=0', `--user-data-dir=${profile}`, '--no-first-run', '--no-default-browser-check', '--disable-extensions', '--disable-background-networking', '--disable-sync', '--disable-component-update', '--hide-scrollbars',
    // No outbound network: card images and any other outside address do not resolve.
    '--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1', 'about:blank'], {stdio: 'ignore'});
  const stop = () => { try { chrome.kill(); } catch {} setTimeout(() => { try { fs.rmSync(profile, {recursive: true, force: true}); } catch {} }, 500); };
  try {
    const portFile = path.join(profile, 'DevToolsActivePort');
    for (let i = 0; i < 100 && !fs.existsSync(portFile); i++) await new Promise(r => setTimeout(r, 100));
    const port = fs.readFileSync(portFile, 'utf8').split('\n')[0].trim();
    const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const socket = new WebSocket(targets.find(target => target.type === 'page').webSocketDebuggerUrl);
    await new Promise((resolve, reject) => { socket.onopen = resolve; socket.onerror = reject; });
    let nextId = 0; const pending = new Map(); let events = [];
    socket.onmessage = message => {
      const data = JSON.parse(message.data);
      if (data.id && pending.has(data.id)) { const {resolve, reject} = pending.get(data.id); pending.delete(data.id); data.error ? reject(new Error(data.error.message)) : resolve(data.result); }
      else if (data.method) events.push(data);
    };
    const send = (method, params = {}) => new Promise((resolve, reject) => { const id = ++nextId; pending.set(id, {resolve, reject}); socket.send(JSON.stringify({id, method, params})); });
    const evaluate = async expression => { const r = await send('Runtime.evaluate', {expression, returnByValue: true, awaitPromise: true}); if (r.exceptionDetails) throw new Error(r.exceptionDetails.text); return r.result.value; };
    const waitFor = async (method, ms = 15000) => { const end = Date.now() + ms; while (Date.now() < end) { if (events.some(event => event.method === method)) return true; await new Promise(r => setTimeout(r, 50)); } return false; };
    const go = async url => { events = []; await send('Page.navigate', {url}); const loaded = await waitFor('Page.loadEventFired'); await new Promise(r => setTimeout(r, 400)); return loaded; };
    const problems = () => ({
      errors: events.filter(e => e.method === 'Runtime.exceptionThrown').map(e => (e.params.exceptionDetails.exception || {}).description || e.params.exceptionDetails.text)
        .concat(events.filter(e => e.method === 'Runtime.consoleAPICalled' && e.params.type === 'error').map(e => e.params.args.map(a => a.value || a.description || '').join(' '))),
      failed: events.filter(e => e.method === 'Network.loadingFailed' && !e.params.canceled && !/NAME_NOT_RESOLVED/.test(e.params.errorText)).map(e => e.params.errorText)
        .concat(events.filter(e => e.method === 'Network.responseReceived' && e.params.response.status >= 400).map(e => `${e.params.response.status} ${e.params.response.url}`)),
    });
    await Promise.all(['Page.enable', 'Runtime.enable', 'Network.enable', 'DOM.enable'].map(method => send(method)));
    const report = {base, pages: []};

    if (upload) {
      await send('Emulation.setDeviceMetricsOverride', {width: 1280, height: 800, deviceScaleFactor: 1, mobile: false});
      await go(`${base}/upload`);
      const {root} = await send('DOM.getDocument');
      const {nodeId} = await send('DOM.querySelector', {nodeId: root.nodeId, selector: 'input[type=file]'});
      await send('DOM.setFileInputFiles', {nodeId, files: [path.resolve(upload)]});
      events = [];
      await evaluate(`(() => { const form = document.querySelector('input[type=file]').form; (form.querySelector('button[type=submit],button:not([type])') || form).click(); })()`);
      await waitFor('Page.loadEventFired'); await new Promise(r => setTimeout(r, 400));
      const landed = await evaluate('location.pathname');
      const flash = await evaluate(`[...document.querySelectorAll('[role=status],[role=alert],.toast,.notice')].map(n => n.textContent.trim().replace(/\\s+/g, ' ')).filter(Boolean).slice(0, 4)`);
      report.upload = {landed, flash, ...problems()};
      console.log(`UPLOAD in browser -> ${landed} | ${flash[0] || 'no message found'}`);
    }

    for (const viewport of VIEWPORTS) {
      await send('Emulation.setDeviceMetricsOverride', {width: viewport.width, height: viewport.height, deviceScaleFactor: 1, mobile: viewport.mobile});
      for (const route of paths) {
        const loaded = await go(base + (route.startsWith('/') ? route : '/' + route));
        const result = await evaluate(`(${audit.toString()})()`);
        // Keyboard: the first Tab must land on something with a visible focus indicator.
        await send('Input.dispatchKeyEvent', {type: 'keyDown', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9});
        await send('Input.dispatchKeyEvent', {type: 'keyUp', key: 'Tab', code: 'Tab', windowsVirtualKeyCode: 9});
        const focus = await evaluate(`(() => { const el = document.activeElement; if (!el || el === document.body) return {where: 'nothing', visible: false}; const s = getComputedStyle(el); return {where: el.tagName.toLowerCase() + (el.className ? '.' + String(el.className).split(' ')[0] : ''), text: (el.textContent || '').trim().slice(0, 30), visible: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0 || s.boxShadow !== 'none'}; })()`);
        const slug = (route.replace(/^\/+/, '').replace(/[^a-z0-9]+/gi, '-') || 'home').slice(0, 60);
        const shot = await send('Page.captureScreenshot', {format: 'png', captureBeyondViewport: true});
        fs.writeFileSync(path.join(outDir, `${slug}-${viewport.name}.png`), Buffer.from(shot.data, 'base64'));
        const page = {route, viewport: viewport.name, loaded, ...result, firstTab: focus, ...problems()};
        report.pages.push(page);
        const counts = {}; page.issues.forEach(issue => { counts[issue.kind] = (counts[issue.kind] || 0) + 1; });
        console.log(`${viewport.name.padEnd(7)} ${route.padEnd(44)} errors ${page.errors.length} failed ${page.failed.length} overflow ${Math.max(0, page.overflow)}px focus ${focus.visible ? 'ok' : 'NOT VISIBLE (' + focus.where + ')'} ${JSON.stringify(counts)}`);
      }
    }
    fs.writeFileSync(path.join(outDir, 'report.json'), JSON.stringify(report, null, 2));
    console.log(`Report: ${path.join(outDir, 'report.json')}`);
    socket.close();
    const bad = report.pages.some(page => page.errors.length || page.failed.length || page.overflow > 1 || !page.loaded);
    process.exitCode = bad ? 1 : 0;
  } finally {
    stop();
  }
}

main().catch(error => { console.error(error); process.exit(2); });
