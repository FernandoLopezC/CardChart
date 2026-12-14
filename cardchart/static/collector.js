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
    // The price-drop panel lists drops per version; only the selected version's drop is shown,
    // and the panel hides when that version has none. Without scripts every drop stays listed.
    const dropPanel = dialog.querySelector('[data-drop-panel]');
    const showDrops = version => {
      if (!dropPanel) return;
      let shown = 0;
      dropPanel.querySelectorAll('[data-drop-version]').forEach(item => {
        item.hidden = item.dataset.dropVersion !== version;
        if (!item.hidden) shown += 1;
      });
      dropPanel.hidden = shown === 0;
    };
    // The consequence note appears only once the status or version changes, and says what saving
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
    const explain = control => {
      if (!consequence || !status) return;
      consequence.querySelectorAll('[data-consequence-for]').forEach(line => {
        line.hidden = line.dataset.consequenceFor !== status.value;
      });
      consequence.hidden = false;
      keepInView(control);
    };
    if (consequence && status) {
      consequence.hidden = true;
      status.addEventListener('change', () => explain(status));
    }
    // The header finish badge and identity line describe the selected version; recorded
    // printings stay listed separately under their own heading.
    const finishBadge = dialog.querySelector('[data-finish-badge]');
    const identityLine = dialog.querySelector('[data-identity]');
    const select = dialog.querySelector('[data-version]');
    if (select) {
      showDrops(select.value);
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
        if (identityLine) {
          identityLine.textContent = identity || '';
          identityLine.hidden = !identity;
        }
        showDrops(select.value);
        if (consequence && status) explain(select);
      });
    }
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
  }

  // Disclosures marked data-collapse-on-phone start closed on phone widths and open elsewhere.
  const phone = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(max-width: 720px)') : null;
  document.querySelectorAll('details[data-collapse-on-phone]').forEach(details => {
    if (phone && phone.matches) details.open = false;
    details.classList.add('is-ready');
  });

  // Toasts: flash messages float above the bottom navigation and can be dismissed. Without
  // scripts they stay in the page flow and the dismiss button stays hidden.
  document.querySelectorAll('[data-toast-region]').forEach(region => {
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
