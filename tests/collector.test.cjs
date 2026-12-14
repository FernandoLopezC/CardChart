const {readFileSync} = require('node:fs');
const {runInNewContext} = require('node:vm');
const {test} = require('node:test');
const assert = require('node:assert/strict');
class Element { constructor() { this.listeners = {}; this.dataset = {}; this.attrs = {}; } addEventListener(k, f) { this.listeners[k] = f; } setAttribute(k,v) { this.attrs[k] = v; } removeAttribute(k) { delete this.attrs[k]; } }
test('inspector restores focus and switches exact version price and link', () => {
 const button = new Element(), dialog = new Element(), close = new Element(), select = new Element(), price = new Element(), link = new Element();
 button.dataset.openDialog = 'one'; button.focus = () => { button.focused = true; };
 dialog.showModal = () => { dialog.open = true; }; dialog.close = () => dialog.listeners.close();
 dialog.querySelector = s => ({'[data-close-dialog]':close,'[data-version]':select,'[data-price]':price,'[data-market-link]':link})[s];
 select.selectedOptions = [{dataset:{gbp:'3.20',eur:'4.00',cardmarketUrl:'https://example.test/card'}}];
 const window = {scrollY:42,scrollX:0,scrollTo(x,y){this.restored=y;}};
 runInNewContext(readFileSync('cardchart/static/collector.js','utf8'), {document:{querySelectorAll:s=>s === "[data-open-dialog]" ? [button] : [],getElementById:()=>dialog},window});
 button.listeners.click(); assert.equal(dialog.open,true); select.listeners.change(); assert.equal(price.textContent,'≈ £3.20 (€4.00)'); assert.equal(link.href,'https://example.test/card');
 select.selectedOptions = [{dataset:{}}]; select.listeners.change(); assert.equal(price.textContent,'Price unavailable'); assert.equal(link.hidden,true);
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
