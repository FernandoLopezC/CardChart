(() => {
  const formatAmount = value => {
    const number = Number(value);
    if (!value || !Number.isFinite(number)) return value;
    return number.toLocaleString('en-GB', {minimumFractionDigits: 2, maximumFractionDigits: 2});
  };

  // Card art that fails to load shows a readable unavailable state instead of a broken image.
  document.querySelectorAll('.card-art img').forEach(image => {
    const showFallback = () => {
      if (image.hidden) return;
      image.hidden = true;
      const label = document.createElement('span');
      label.className = 'card-art-placeholder';
      label.textContent = 'Image unavailable';
      image.after(label);
    };
    image.addEventListener('error', showFallback);
    if (image.complete && !image.naturalWidth) showFallback();
  });

  document.querySelectorAll('[data-goal-cover]').forEach(image => {
    const showFallback = () => { image.hidden = true; image.nextElementSibling.hidden = false; };
    image.addEventListener('error', showFallback);
    if (image.complete && !image.naturalWidth) showFallback();
  });

  // Inspector dialogs: native modal focus containment and Escape; restore scroll and focus on close.
  document.querySelectorAll('[data-open-dialog]').forEach(button => {
    const dialog = document.getElementById(button.dataset.openDialog);
    if (!dialog) return;
    let scrollX = 0;
    let scrollY = 0;
    // Focus the title so assistive technology announces the card first; Tab then reaches Close.
    const title = dialog.querySelector('.inspector-title');
    button.addEventListener('click', () => {
      scrollX = window.scrollX;
      scrollY = window.scrollY;
      dialog.showModal();
      if (title) {
        title.setAttribute('tabindex', '-1');
        title.focus({preventScroll: true});
      }
    });
    dialog.querySelector('[data-close-dialog]').addEventListener('click', () => dialog.close());
    dialog.addEventListener('click', event => {
      if (event.target === dialog) dialog.close();
    });
    dialog.addEventListener('close', () => {
      window.scrollTo(scrollX, scrollY);
      button.focus({preventScroll: true});
    });
    // The consequence note appears once the status or version changes (or from the start when an
    // unchanged save would already change records), and says what saving
    // the chosen status does. Without scripts it is always shown, with both statuses explained.
    const consequence = dialog.querySelector('[data-consequence]');
    const status = dialog.querySelector('[data-status]');
    // The note sits in the footer, so showing it shortens the scrolling body: keep the changed
    // control in view above the footer.
    const keepInView = control => {
      if (!control || typeof control.scrollIntoView !== 'function') return;
      const run = () => control.scrollIntoView({block: 'nearest'});
      if (typeof requestAnimationFrame === 'function') requestAnimationFrame(run); else run();
    };
    // A status without a line (Missing when nothing is recorded) has no consequence to explain.
    const explain = control => {
      if (!consequence || !status) return;
      let shown = 0;
      consequence.querySelectorAll('[data-consequence-for]').forEach(line => {
        line.hidden = line.dataset.consequenceFor !== status.value;
        if (!line.hidden) shown += 1;
      });
      consequence.hidden = shown === 0;
      if (shown) keepInView(control);
    };
    // While the chosen status differs from the saved one, the saved-status pill gives way to a
    // neutral "Unsaved change" badge. Without scripts the pill shows the saved status.
    const statusPill = dialog.querySelector('[data-status-pill]');
    const unsavedBadge = dialog.querySelector('[data-unsaved-badge]');
    const markUnsaved = () => {
      if (!status || !statusPill || !unsavedBadge || !status.dataset.saved) return;
      const changed = status.value !== status.dataset.saved;
      statusPill.hidden = changed;
      unsavedBadge.hidden = !changed;
    };
    // An unchanged save can still zero other versions or delete records. The page marks that
    // case, and the note for the saved status then shows from the start.
    if (consequence && status) {
      if ('consequenceOpen' in consequence.dataset) explain(null);
      else consequence.hidden = true;
    }
    if (status) {
      status.addEventListener('change', () => {
        markUnsaved();
        explain(status);
      });
    }
    // Saving waits for a change in the form, with the reason beside the button. Without scripts the
    // button stays enabled and the reason hidden.
    const save = dialog.querySelector('[data-save-ownership]');
    const saveHint = dialog.querySelector('[data-save-hint]');
    if (save && saveHint) {
      const allowSave = allowed => { save.disabled = !allowed; saveHint.hidden = allowed; };
      // An unchanged save that would zero other versions or delete records is a change to save.
      allowSave(Boolean(consequence && 'consequenceOpen' in consequence.dataset));
      save.form.addEventListener('change', () => allowSave(true));
      // After Back without its page cache the browser restores the form before pageshow and sends no
      // change event, so replay it for every control that differs from the page's own value.
      if (typeof window !== 'undefined' && window.addEventListener) {
        window.addEventListener('pageshow', () => {
          Array.from(save.form.elements).filter(control => control.options
            ? Array.from(control.options).some(option => option.selected !== option.defaultSelected)
            : 'defaultValue' in control && (control.value !== control.defaultValue || control.checked !== control.defaultChecked)
          ).forEach(control => control.dispatchEvent(new Event('change', {bubbles: true})));
        });
      }
    }
    // The header finish badge and identity line describe the selected version; recorded
    // printings stay listed separately under their own heading.
    const finishBadge = dialog.querySelector('[data-finish-badge]');
    const identityLine = dialog.querySelector('[data-identity]');
    const select = dialog.querySelector('[data-version]');
    if (select) {
      select.addEventListener('change', () => {
        const option = select.selectedOptions[0];
        const {gbp, eur, cardmarketUrl, finish, special, identity} = option.dataset;
        dialog.querySelector('[data-price]').textContent = gbp
          ? `≈ £${formatAmount(gbp)}${eur ? ` (€${formatAmount(eur)})` : ''}`
          : 'No guide price';
        const link = dialog.querySelector('[data-market-link]');
        link.hidden = !cardmarketUrl;
        if (cardmarketUrl) link.href = cardmarketUrl;
        else link.removeAttribute('href');
        if (finishBadge && finish) {
          finishBadge.textContent = finish;
          if (special) finishBadge.setAttribute('title', special);
          else finishBadge.removeAttribute('title');
        }
        // The identity line is the shared separator list (span.sep-list > span.sep-item, as
        // ui.card_identity renders it); the option carries the facts as plain text joined by " · ".
        if (identityLine) {
          identityLine.replaceChildren();
          if (identity) {
            const list = document.createElement('span');
            list.className = 'sep-list';
            identity.split(' · ').filter(Boolean).forEach(part => {
              const item = document.createElement('span');
              item.className = 'sep-item';
              item.textContent = part;
              list.append(item);
            });
            identityLine.append(list);
          }
          identityLine.hidden = !identity;
        }
        if (consequence && status) explain(select);
      });
    }
  });

  // Ownership editor: saving as Missing ignores the copy fields (the route deletes every recorded
  // printing), so they are disabled while Missing is chosen, and the save button is described by the
  // deletion warning. CSS dims the fields and shows the warning without scripts.
  document.querySelectorAll('[data-ownership-form]').forEach(form => {
    const radios = Array.from(form.querySelectorAll('input[name="status"]'));
    const copyFields = form.querySelector('[data-copy-fields]');
    const save = form.querySelector('[data-missing-describedby]');
    const apply = () => {
      const missing = radios.some(radio => radio.checked && radio.value === 'missing');
      if (copyFields) {
        copyFields.querySelectorAll('input, select, textarea').forEach(field => { field.disabled = missing; });
      }
      if (save) {
        if (missing) save.setAttribute('aria-describedby', save.dataset.missingDescribedby);
        else save.removeAttribute('aria-describedby');
      }
    };
    radios.forEach(radio => radio.addEventListener('change', apply));
    apply();
  });

  // Auto-submit: a select with data-auto-submit applies its choice at once. The form keeps a
  // visible submit button for browsers without scripts.
  document.querySelectorAll('select[data-auto-submit]').forEach(select => {
    select.addEventListener('change', () => {
      const form = select.form;
      if (!form) return;
      if (form.requestSubmit) form.requestSubmit(); else form.submit();
    });
  });

  // A field that fails validation inside a closed disclosure opens it, so the browser can show
  // the message at the field.
  if (typeof document.addEventListener === 'function') {
    document.addEventListener('invalid', event => {
      const target = event.target;
      const details = target && target.closest ? target.closest('details:not([open])') : null;
      if (details) details.open = true;
    }, true);
    // Keyboard focus on tile art rings the whole tile, so bring the whole tile into view: the browser
    // scrolls only to the art, and the bottom navigation can cover the ring's lower edge.
    document.addEventListener('focusin', event => {
      if (event.target.matches('.card-tile > button.card-art:focus-visible')) event.target.parentElement.scrollIntoView({block: 'nearest'});
    });
  }

  // Disclosures marked data-collapse-on-phone start closed on phone widths and open elsewhere.
  const phone = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(max-width: 720px)') : null;
  document.querySelectorAll('details[data-collapse-on-phone]').forEach(details => {
    if (phone && phone.matches) details.open = false;
    details.classList.add('is-ready');
  });
  document.querySelectorAll('[data-toggle-details]').forEach(button => {
    const details = document.getElementById(button.getAttribute('aria-controls'));
    const report = () => button.setAttribute('aria-expanded', String(details.open));
    button.addEventListener('click', () => { details.open = !details.open; });
    details.addEventListener('toggle', report);
    report();
  });

  // Toasts: flash messages stay in the page flow, so they never cover a link or control. They sit at
  // the top of the page; after a quick-save, which lands on #card-<id>, below that card's row. Each
  // can be dismissed; without scripts the dismiss button stays hidden.
  const landed = typeof location !== 'undefined' && location.hash ? document.getElementById(location.hash.slice(1)) : null;
  document.querySelectorAll('[data-toast-region]').forEach(region => {
    if (landed && landed.matches('.goal-pocket')) {
      landed.after(region);
      // After the browser's own jump to the card, which runs up to the load event. With slow images
      // that can be seconds later, so a user who already moved the page is left where they are.
      let moved = false;
      ['wheel', 'touchmove', 'keydown'].forEach(type => window.addEventListener(type, () => { moved = true; }, {once: true, passive: true}));
      window.addEventListener('load', () => requestAnimationFrame(() => { if (!moved) region.scrollIntoView({block: 'nearest'}); }));
    }
    region.querySelectorAll('[data-dismiss-toast]').forEach(button => {
      button.hidden = false;
      button.addEventListener('click', () => {
        const toast = button.closest('.toast');
        const neighbour = toast.nextElementSibling || toast.previousElementSibling;
        toast.remove();
        const next = neighbour && neighbour.querySelector('[data-dismiss-toast]');
        if (next) next.focus();
        else {
          region.remove();
          const main = document.getElementById ? document.getElementById('main') : null;
          if (main) main.focus({preventScroll: true});
        }
      });
    });
  });

  // Pending state: a submit button with data-pending-label is disabled and relabelled while its form submits.
  const pendingButtons = [];
  const resetPending = () => pendingButtons.splice(0).forEach(({button, form, label}) => {
    button.disabled = false;
    button.classList.remove('is-pending');
    button.removeAttribute('aria-busy');
    const target = button.querySelector('.btn-label') || button;
    target.textContent = label;
    form.querySelectorAll('[data-pending-show]').forEach(element => { element.hidden = true; });
  });
  document.querySelectorAll('button[data-pending-label]').forEach(button => {
    const form = button.form;
    if (!form || form.dataset.pendingBound) return;
    form.dataset.pendingBound = 'true';
    form.addEventListener('submit', event => {
      if (event.defaultPrevented) return;
      const submitter = event.submitter || form.querySelector('button[data-pending-label]');
      if (!submitter || !submitter.dataset.pendingLabel || submitter.classList.contains('is-pending')) return;
      const target = submitter.querySelector('.btn-label') || submitter;
      pendingButtons.push({button: submitter, form, label: target.textContent});
      target.textContent = submitter.dataset.pendingLabel;
      submitter.classList.add('is-pending');
      submitter.setAttribute('aria-busy', 'true');
      form.querySelectorAll('[data-pending-show]').forEach(element => { element.hidden = false; });
      // Disable after the browser has built the form data, so the submitter's name and value still send.
      // The submitter may sit outside the form (form="..." in a sticky dialog footer), so disable it too.
      setTimeout(() => {
        form.querySelectorAll('button[type="submit"], button:not([type])').forEach(other => { other.disabled = true; });
        submitter.disabled = true;
      }, 0);
    });
  });
  if (typeof window !== 'undefined' && window.addEventListener) {
    window.addEventListener('pageshow', event => { if (event.persisted) resetPending(); });
  }
})();
