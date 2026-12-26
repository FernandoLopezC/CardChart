const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const {test} = require('node:test');
const assert = require('node:assert/strict');
class Element { constructor() { this.listeners = {}; this.dataset = {}; this.attrs = {}; this.children = []; } addEventListener(k, f) { this.listeners[k] = f; } setAttribute(k,v) { this.attrs[k] = v; } removeAttribute(k) { delete this.attrs[k]; } append(child) { this.children.push(child); } replaceChildren() { this.children = []; } }
test('inspector restores focus and switches exact version price and link', () => {
 const button = new Element(), dialog = new Element(), close = new Element(), select = new Element(), price = new Element(), link = new Element();
 button.dataset.openDialog = 'one'; button.focus = () => { button.focused = true; };
 dialog.showModal = () => { dialog.open = true; }; dialog.close = () => dialog.listeners.close();
 dialog.querySelector = s => ({'[data-close-dialog]':close,'[data-version]':select,'[data-price]':price,'[data-market-link]':link})[s];
 select.selectedOptions = [{dataset:{gbp:'3.20',eur:'4.00',cardmarketUrl:'https://example.test/card'}}];
 const window = {scrollY:42,scrollX:0,scrollTo(x,y){this.restored=y;}};
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === "[data-open-dialog]" ? [button] : [],getElementById:()=>dialog},window});
 button.listeners.click(); assert.equal(dialog.open,true); select.listeners.change(); assert.equal(price.textContent,'≈ £3.20 (€4.00)'); assert.equal(link.href,'https://example.test/card');
 select.selectedOptions = [{dataset:{}}]; select.listeners.change(); assert.equal(price.textContent,'No guide price'); assert.equal(link.hidden,true);
 close.listeners.click(); assert.equal(window.restored,42); assert.equal(button.focused,true);
});

test('failed goal covers reveal a labelled fallback, including cached failures', () => {
 const failed = new Element(), cached = new Element();
 failed.nextElementSibling = {hidden:true}; cached.nextElementSibling = {hidden:true};
 cached.complete = true; cached.naturalWidth = 0;
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === '[data-goal-cover]' ? [failed,cached] : []}});
 assert.equal(cached.hidden,true); assert.equal(cached.nextElementSibling.hidden,false);
 failed.listeners.error(); assert.equal(failed.hidden,true); assert.equal(failed.nextElementSibling.hidden,false);
});

test('failed card artwork has a readable unavailable state', () => {
 const image = new Element();
 image.after = element => { image.fallback = element; };
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === '.card-art img' ? [image] : [],createElement:()=>({})}});
 image.listeners.error();
 assert.equal(image.hidden,true);
 assert.equal(image.fallback.textContent,'Image unavailable');
 assert.equal(image.fallback.className,'card-art-placeholder');
});

test('inspector price switching keeps thousands separators', () => {
 const button = new Element(), dialog = new Element(), close = new Element(), select = new Element(), price = new Element(), link = new Element();
 button.dataset.openDialog = 'one';
 dialog.querySelector = s => ({'[data-close-dialog]':close,'[data-version]':select,'[data-price]':price,'[data-market-link]':link})[s];
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === "[data-open-dialog]" ? [button] : [],getElementById:()=>dialog}});
 select.selectedOptions = [{dataset:{gbp:'2856.86',eur:'3317.30'}}]; select.listeners.change();
 assert.equal(price.textContent,'≈ £2,856.86 (€3,317.30)');
});

function pendingFixture({prevented = false} = {}) {
 const timers = [];
 const label = {textContent:'Refresh guides'};
 const classes = new Set();
 const reveal = {hidden:true};
 const button = {dataset:{pendingLabel:'Refreshing guides…'}, attrs:{}, disabled:false,
  classList:{add:c=>classes.add(c), remove:c=>classes.delete(c), contains:c=>classes.has(c)},
  setAttribute(k,v){this.attrs[k]=v;}, removeAttribute(k){delete this.attrs[k];}, querySelector:s=>s === '.btn-label' ? label : null};
 const other = {disabled:false};
 const form = new Element();
 form.querySelector = () => button;
 form.querySelectorAll = s => s === '[data-pending-show]' ? [reveal] : [button, other];
 button.form = form;
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === 'button[data-pending-label]' ? [button] : []}, setTimeout:fn=>timers.push(fn)});
 form.listeners.submit({submitter:button, defaultPrevented:prevented});
 return {timers, label, classes, reveal, button, other};
}

test('submit buttons with a pending label show progress and disable after the form data is built', () => {
 const {timers, label, classes, reveal, button, other} = pendingFixture();
 assert.equal(label.textContent,'Refreshing guides…');
 assert.equal(classes.has('is-pending'),true);
 assert.equal(button.attrs['aria-busy'],'true');
 assert.equal(reveal.hidden,false);
 assert.equal(button.disabled,false, 'still enabled while the browser collects the submitter value');
 assert.equal(timers.length,1);
 timers[0]();
 assert.equal(button.disabled,true);
 assert.equal(other.disabled,true);
});

test('a cancelled submit leaves the button untouched', () => {
 const {timers, label, classes, button} = pendingFixture({prevented:true});
 assert.equal(label.textContent,'Refresh guides');
 assert.equal(classes.has('is-pending'),false);
 assert.equal(button.disabled,false);
 assert.equal(timers.length,0);
});

test('opening an inspector moves focus to its title without scrolling the page', () => {
 const button = new Element(), dialog = new Element(), close = new Element(), title = new Element();
 button.dataset.openDialog = 'one';
 title.focus = options => { title.focusOptions = options; };
 dialog.showModal = () => { dialog.open = true; };
 dialog.querySelector = s => ({'[data-close-dialog]':close,'.inspector-title':title})[s];
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === "[data-open-dialog]" ? [button] : [],getElementById:()=>dialog},window:{scrollX:0,scrollY:0}});
 button.listeners.click();
 assert.equal(dialog.open,true);
 assert.equal(title.attrs.tabindex,'-1');
 assert.deepEqual({...title.focusOptions},{preventScroll:true});
});

test('a pending submitter outside its form (sticky dialog footer) is disabled too', () => {
 const timers = [];
 const label = {textContent:'Save'};
 const classes = new Set();
 const button = {dataset:{pendingLabel:'Saving…'}, attrs:{}, disabled:false,
  classList:{add:c=>classes.add(c), remove:c=>classes.delete(c), contains:c=>classes.has(c)},
  setAttribute(k,v){this.attrs[k]=v;}, removeAttribute(k){delete this.attrs[k];}, querySelector:s=>s === '.btn-label' ? label : null};
 const form = new Element();
 form.querySelectorAll = () => [];
 button.form = form;
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === 'button[data-pending-label]' ? [button] : []}, setTimeout:fn=>timers.push(fn)});
 form.listeners.submit({submitter:button, defaultPrevented:false});
 assert.equal(label.textContent,'Saving…');
 assert.equal(button.disabled,false);
 timers[0]();
 assert.equal(button.disabled,true);
});

test('selects marked data-auto-submit apply their choice at once', () => {
 const select = new Element(), form = {submitted:0, requestSubmit(){ this.submitted += 1; }};
 select.form = form;
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === 'select[data-auto-submit]' ? [select] : []}});
 select.listeners.change();
 assert.equal(form.submitted,1);
 const legacy = new Element(), oldForm = {submitted:0, submit(){ this.submitted += 1; }};
 legacy.form = oldForm;
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === 'select[data-auto-submit]' ? [legacy] : []}});
 legacy.listeners.change();
 assert.equal(oldForm.submitted,1, 'falls back to submit() without requestSubmit');
});

test('phone-collapsible disclosures close on phones and stay open on wider screens', () => {
 const run = matches => {
  const classes = new Set();
  const details = {open:true, classList:{add:c=>classes.add(c)}};
  runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === 'details[data-collapse-on-phone]' ? [details] : []}, window:{matchMedia:query => ({matches, query})}});
  return {details, classes};
 };
 const phone = run(true);
 assert.equal(phone.details.open,false);
 assert.equal(phone.classes.has('is-ready'),true);
 const desktop = run(false);
 assert.equal(desktop.details.open,true);
 assert.equal(desktop.classes.has('is-ready'),true);
});

test('toasts reveal a dismiss button that removes the message and keeps focus on the page', () => {
 const region = new Element(), first = new Element(), second = new Element(), main = new Element();
 const dismiss = [new Element(), new Element()];
 dismiss.forEach((button, index) => { button.hidden = true; button.closest = () => [first, second][index]; button.focus = () => { button.focused = true; }; });
 first.nextElementSibling = second; second.previousElementSibling = first;
 first.querySelector = () => dismiss[0]; second.querySelector = () => dismiss[1];
 first.remove = () => { first.removed = true; second.previousElementSibling = null; };
 second.remove = () => { second.removed = true; };
 region.querySelectorAll = s => s === '[data-dismiss-toast]' ? dismiss : [];
 region.remove = () => { region.removed = true; };
 main.focus = options => { main.focusOptions = options; };
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === '[data-toast-region]' ? [region] : [], getElementById:id => id === 'main' ? main : null}});
 assert.deepEqual(dismiss.map(button => button.hidden), [false, false], 'the dismiss buttons appear with scripts on');
 dismiss[0].listeners.click();
 assert.equal(first.removed,true);
 assert.equal(dismiss[1].focused,true, 'focus moves to the next message');
 dismiss[1].listeners.click();
 assert.equal(second.removed,true);
 assert.equal(region.removed,true, 'the empty region is removed');
 assert.deepEqual({...main.focusOptions},{preventScroll:true});
});

function inspectorFixture() {
 const button = new Element(), dialog = new Element(), close = new Element(), select = new Element(), price = new Element(), link = new Element();
 const status = new Element(), consequence = new Element(), panel = new Element(), badge = new Element(), identity = new Element();
 const drops = [Object.assign(new Element(), {dataset:{dropVersion:'nonfoil'}}), Object.assign(new Element(), {dataset:{dropVersion:'foil'}})];
 panel.querySelectorAll = s => s === '[data-drop-version]' ? drops : [];
 const lines = [Object.assign(new Element(), {dataset:{consequenceFor:'missing'}}), Object.assign(new Element(), {dataset:{consequenceFor:'owned'}})];
 consequence.querySelectorAll = s => s === '[data-consequence-for]' ? lines : [];
 button.dataset.openDialog = 'one';
 dialog.querySelector = s => ({'[data-close-dialog]':close,'[data-version]':select,'[data-price]':price,'[data-market-link]':link,
  '[data-drop-panel]':panel,'[data-consequence]':consequence,'[data-status]':status,'[data-finish-badge]':badge,'[data-identity]':identity})[s];
 status.scrollIntoView = options => { status.scrolled = options; };
 select.scrollIntoView = options => { select.scrolled = options; };
 select.value = 'nonfoil'; select.selectedOptions = [{dataset:{}}];
 status.value = 'missing';
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === "[data-open-dialog]" ? [button] : [],getElementById:()=>dialog,createElement:()=>new Element()}});
 return {select, status, consequence, lines, panel, drops, badge, identity};
}

test('every price drop stays listed whichever version is selected', () => {
 const {select, panel, drops} = inspectorFixture();
 for (const version of ['nonfoil', 'foil', 'surge']) {
  select.value = version; select.listeners.change();
  assert.deepEqual(drops.map(d => Boolean(d.hidden)), [false, false]);
  assert.equal(Boolean(panel.hidden), false);
 }
});

test('the save consequence appears only after a change and explains the chosen status', () => {
 const {select, status, consequence, lines} = inspectorFixture();
 assert.equal(consequence.hidden, true, 'nothing changed yet');
 status.value = 'owned'; status.listeners.change();
 assert.equal(consequence.hidden, false);
 assert.deepEqual(lines.map(l => l.hidden), [true, false]);
 status.value = 'missing'; status.listeners.change();
 assert.deepEqual(lines.map(l => l.hidden), [false, true]);
 const fresh = inspectorFixture();
 fresh.select.value = 'foil'; fresh.select.listeners.change();
 assert.equal(fresh.consequence.hidden, false, 'a version change also shows it');
});

test('the save consequence shows from the start when an unchanged save would change records', () => {
 const button = new Element(), dialog = new Element(), close = new Element(), status = new Element(), consequence = new Element();
 const lines = [Object.assign(new Element(), {dataset:{consequenceFor:'missing'}}), Object.assign(new Element(), {dataset:{consequenceFor:'owned'}})];
 consequence.querySelectorAll = s => s === '[data-consequence-for]' ? lines : [];
 consequence.dataset.consequenceOpen = '';
 button.dataset.openDialog = 'one';
 dialog.querySelector = s => ({'[data-close-dialog]':close,'[data-status]':status,'[data-consequence]':consequence})[s];
 status.value = 'owned';
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === "[data-open-dialog]" ? [button] : [],getElementById:()=>dialog}});
 assert.equal(consequence.hidden, false, 'saving as Owned would zero another recorded version');
 assert.deepEqual(lines.map(l => l.hidden), [true, false]);
});

test('a changed status swaps the saved-status pill for an Unsaved change badge', () => {
 const button = new Element(), dialog = new Element(), close = new Element(), status = new Element(), consequence = new Element();
 const pill = new Element(), unsaved = new Element();
 unsaved.hidden = true;
 const owned = Object.assign(new Element(), {dataset:{consequenceFor:'owned'}});
 consequence.querySelectorAll = s => s === '[data-consequence-for]' ? [owned] : [];
 button.dataset.openDialog = 'one';
 dialog.querySelector = s => ({'[data-close-dialog]':close,'[data-status]':status,'[data-consequence]':consequence,
  '[data-status-pill]':pill,'[data-unsaved-badge]':unsaved})[s];
 status.dataset.saved = 'missing'; status.value = 'missing';
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === "[data-open-dialog]" ? [button] : [],getElementById:()=>dialog}});
 status.value = 'owned'; status.listeners.change();
 assert.equal(pill.hidden, true);
 assert.equal(unsaved.hidden, false);
 assert.equal(consequence.hidden, false);
 status.value = 'missing'; status.listeners.change();
 assert.equal(pill.hidden, false, 'back to the saved status');
 assert.equal(unsaved.hidden, true);
 assert.equal(consequence.hidden, true, 'nothing is recorded, so saving as Missing has no consequence line');
});

test('the ownership editor disables the copy fields while Missing is chosen', () => {
 const form = new Element(), copy = new Element(), save = new Element();
 const missing = Object.assign(new Element(), {value:'missing', checked:false});
 const owned = Object.assign(new Element(), {value:'owned', checked:true});
 const fields = [{disabled:false}, {disabled:false}];
 save.dataset.missingDescribedby = 'save-consequence';
 copy.querySelectorAll = s => s === 'input, select, textarea' ? fields : [];
 form.querySelectorAll = s => s === 'input[name="status"]' ? [missing, owned] : [];
 form.querySelector = s => ({'[data-copy-fields]':copy,'[data-missing-describedby]':save})[s];
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === '[data-ownership-form]' ? [form] : []}});
 assert.deepEqual(fields.map(f => f.disabled), [false, false], 'the saved Owned status keeps them active');
 assert.equal(save.attrs['aria-describedby'], undefined);
 missing.checked = true; owned.checked = false; missing.listeners.change();
 assert.deepEqual(fields.map(f => f.disabled), [true, true]);
 assert.equal(save.attrs['aria-describedby'], 'save-consequence');
 owned.checked = true; missing.checked = false; owned.listeners.change();
 assert.deepEqual(fields.map(f => f.disabled), [false, false]);
 assert.equal(save.attrs['aria-describedby'], undefined);
});

test('the finish badge and identity line follow the selected version', () => {
 const {select, badge, identity} = inspectorFixture();
 select.selectedOptions = [{dataset:{finish:'Surge foil', special:'A special foil treatment listed by Scryfall', identity:'HOC · #53 · <b>x</b>'}}];
 select.listeners.change();
 assert.equal(badge.textContent, 'Surge foil');
 assert.equal(badge.attrs.title, 'A special foil treatment listed by Scryfall');
 // The shared separator list, one item per fact, built as text (markup in the attribute stays text).
 assert.equal(identity.children.length, 1);
 const [list] = identity.children;
 assert.equal(list.className, 'sep-list');
 assert.deepEqual(list.children.map(item => [item.className, item.textContent]), [['sep-item', 'HOC'], ['sep-item', '#53'], ['sep-item', '<b>x</b>']]);
 assert.equal(list.children.some(item => 'innerHTML' in item), false);
 assert.equal(identity.hidden, false);
 select.selectedOptions = [{dataset:{finish:'Non-foil', special:'', identity:''}}];
 select.listeners.change();
 assert.equal(badge.textContent, 'Non-foil');
 assert.equal(badge.attrs.title, undefined, 'no tooltip for an ordinary finish');
 assert.equal(identity.hidden, true, 'no identity line without a collector number');
 assert.equal(identity.children.length, 0, 'the previous identity is cleared');
});

test('the changed control is scrolled into view when the save note appears', () => {
 const {status, select} = inspectorFixture();
 status.value = 'owned'; status.listeners.change();
 assert.deepEqual({...status.scrolled}, {block:'nearest'});
 select.value = 'foil'; select.listeners.change();
 assert.deepEqual({...select.scrolled}, {block:'nearest'});
});

test('a field that fails validation inside a closed disclosure opens it', () => {
 const listeners = {};
 const details = {open: false};
 const field = {closest: s => s === 'details:not([open])' ? details : null};
 const document = {querySelectorAll: () => [], addEventListener: (k, f, capture) => { listeners[k] = {f, capture}; }};
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document});
 assert.equal(listeners.invalid.capture, true, 'invalid does not bubble, so it is caught in the capture phase');
 listeners.invalid.f({target: field});
 assert.equal(details.open, true);
 listeners.invalid.f({target: {closest: () => null}});
});

test('Save ownership waits for a change in its form and says why', () => {
 const button = new Element(), dialog = new Element(), close = new Element(), save = new Element(), hint = new Element();
 hint.hidden = true; save.form = new Element(); save.disabled = false;
 button.dataset.openDialog = 'one';
 dialog.querySelector = s => ({'[data-close-dialog]':close,'[data-save-ownership]':save,'[data-save-hint]':hint})[s];
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === "[data-open-dialog]" ? [button] : [],getElementById:()=>dialog}});
 assert.equal(save.disabled, true);
 assert.equal(hint.hidden, false, 'the reason shows beside the disabled button');
 save.form.listeners.change();
 assert.equal(save.disabled, false);
 assert.equal(hint.hidden, true);
});

test('Save ownership is ready from the start when an unchanged save would change records', () => {
 const button = new Element(), dialog = new Element(), close = new Element(), save = new Element(), hint = new Element(), status = new Element(), consequence = new Element();
 consequence.querySelectorAll = () => []; consequence.dataset.consequenceOpen = '';
 save.form = new Element(); button.dataset.openDialog = 'one'; status.value = 'owned';
 dialog.querySelector = s => ({'[data-close-dialog]':close,'[data-save-ownership]':save,'[data-save-hint]':hint,'[data-status]':status,'[data-consequence]':consequence})[s];
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === "[data-open-dialog]" ? [button] : [],getElementById:()=>dialog}});
 assert.equal(save.disabled, false, 'saving as Owned would zero another recorded version');
 assert.equal(hint.hidden, true);
});

test('a form the browser restored with a change can be saved, and the inspector describes the restored choice', () => {
 const control = (options, form, value) => {
  const select = Object.assign(new Element(), {options, value, dispatchEvent(event) { this.listeners[event.type](); if (event.bubbles) form.listeners[event.type](); }});
  Object.defineProperty(select, 'selectedOptions', {get: () => options.filter(option => option.selected)});
  return select;
 };
 const restore = (version, status) => {
  const parts = Object.fromEntries(['close','save','hint','pill','badge','consequence','finish','identity','price','link'].map(name => [name, new Element()]));
  const versions = [{selected:true, defaultSelected:true, dataset:{gbp:'1.00', finish:'Non-foil', identity:'HOC · #13'}}, {selected:false, defaultSelected:false, dataset:{gbp:'3.20', finish:'Foil', identity:'HOC · #14'}}];
  const statuses = [{selected:false, defaultSelected:false}, {selected:true, defaultSelected:true}];
  const form = new Element(), versionSelect = control(versions, form), statusSelect = control(statuses, form, 'owned'); statusSelect.dataset.saved = 'owned';
  const lines = ['missing','owned'].map(value => ({dataset:{consequenceFor:value}}));
  parts.consequence.querySelectorAll = () => lines; parts.badge.hidden = true;
  parts.save.form = Object.assign(form, {elements:[{value:'cards', defaultValue:'cards'}, versionSelect, statusSelect, {value:''}]});
  const dialog = new Element(), button = new Element(), listeners = {}; button.dataset.openDialog = 'one';
  dialog.querySelector = s => ({'[data-close-dialog]':parts.close,'[data-save-ownership]':parts.save,'[data-save-hint]':parts.hint,'[data-status-pill]':parts.pill,'[data-unsaved-badge]':parts.badge,'[data-consequence]':parts.consequence,'[data-finish-badge]':parts.finish,'[data-identity]':parts.identity,'[data-price]':parts.price,'[data-market-link]':parts.link,'[data-version]':versionSelect,'[data-status]':statusSelect})[s];
  runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {Event: class { constructor(type, options) { Object.assign(this, options, {type}); } }, window:{addEventListener:(k, f) => { (listeners[k] ||= []).push(f); }}, document:{createElement:() => new Element(), querySelectorAll:s=>s === "[data-open-dialog]" ? [button] : [], getElementById:()=>dialog}});
  versions.forEach((option, index) => { option.selected = index === version; });
  statuses.forEach((option, index) => { option.selected = index === status; }); statusSelect.value = ['missing','owned'][status];
  listeners.pageshow.forEach(f => f({persisted:false}));
  return {...parts, lines};
 };
 const both = restore(1, 0);
 assert.equal(both.save.disabled, false); assert.equal(both.hint.hidden, true);
 assert.equal(both.pill.hidden, true); assert.equal(both.badge.hidden, false);
 assert.equal(both.consequence.hidden, false); assert.deepEqual(both.lines.map(line => line.hidden), [false, true]);
 assert.equal(both.price.textContent, '≈ £3.20'); assert.equal(both.finish.textContent, 'Foil');
 assert.deepEqual(both.identity.children[0].children.map(item => item.textContent), ['HOC', '#14']);
 const version = restore(1, 1);
 assert.equal(version.save.disabled, false); assert.equal(version.badge.hidden, true, 'the status is still the saved one');
 assert.equal(version.consequence.hidden, false); assert.equal(version.price.textContent, '≈ £3.20');
 const unchanged = restore(0, 1);
 assert.equal(unchanged.save.disabled, true); assert.equal(unchanged.hint.hidden, false); assert.equal(unchanged.consequence.hidden, true);
});

test('the phone Filters button opens and closes the panel and reports its state', () => {
 const button = new Element(), panel = new Element();
 button.setAttribute('aria-controls', 'collection-filters'); button.getAttribute = name => button.attrs[name];
 panel.open = true; panel.classList = {add() {}}; panel.dataset.collapseOnPhone = '';
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {window:{matchMedia:() => ({matches:true})}, document:{getElementById:id => id === 'collection-filters' ? panel : null, querySelectorAll:s => ({'details[data-collapse-on-phone]':[panel], '[data-toggle-details]':[button]})[s] || []}});
 assert.equal(button.attrs['aria-expanded'], 'false', 'the panel starts closed on phones');
 button.listeners.click(); panel.listeners.toggle();
 assert.equal(panel.open, true); assert.equal(button.attrs['aria-expanded'], 'true');
 button.listeners.click(); panel.listeners.toggle();
 assert.equal(panel.open, false); assert.equal(button.attrs['aria-expanded'], 'false');
});

test('after a quick-save the message moves into the page below the saved card', () => {
 const run = (hash, early = '') => {
  const region = new Element(), card = new Element();
  region.querySelectorAll = () => [];
  region.scrollIntoView = options => { region.scrolled = options; };
  card.matches = s => s === '.goal-pocket';
  card.after = element => { card.next = element; };
  runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {location:{hash}, requestAnimationFrame:f => f(), window:{addEventListener:(k, f) => { if (k === 'load' || k === early) f(); }}, document:{querySelectorAll:s=>s === '[data-toast-region]' ? [region] : [], getElementById:id => id === 'card-14' ? card : null}});
  return {region, card};
 };
 const saved = run('#card-14');
 assert.equal(saved.card.next, saved.region);
 assert.deepEqual({...saved.region.scrolled}, {block:'nearest'});
 assert.equal(run('#card-14', 'wheel').region.scrolled, undefined, 'a user who already moved the page is not pulled back');
 for (const hash of ['', '#checklist']) assert.equal(run(hash).card.next, undefined, 'elsewhere it stays at the top of the page');
});

test('keyboard focus on tile art scrolls the whole tile, and its focus ring, into view', () => {
 const listeners = {};
 const document = {querySelectorAll: () => [], addEventListener: (k, f) => { listeners[k] = f; }};
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document});
 const tile = {scrollIntoView(options) { this.scrolled = options; }};
 const focus = keyboard => listeners.focusin({target: {matches: s => s === '.card-tile > button.card-art:focus-visible' && keyboard, parentElement: tile}});
 focus(false);
 assert.equal(tile.scrolled, undefined, 'a pointer press moves nothing');
 focus(true);
 assert.deepEqual({...tile.scrolled}, {block:'nearest'});
});
