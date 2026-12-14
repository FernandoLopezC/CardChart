(() => {
  // File pickers: show the chosen file name next to the styled control (upload and reconcile pages).
  for (const picker of document.querySelectorAll("[data-file-picker]")) {
    const input = picker.querySelector('input[type="file"]');
    const name = picker.querySelector("[data-file-name]");
    if (!input || !name) continue;
    const showName = () => {
      const file = input.files && input.files[0];
      name.textContent = file ? file.name : name.dataset.emptyText || "No file chosen";
      picker.classList.toggle("has-file", Boolean(file));
    };
    input.addEventListener("change", showName);
    showName();
  }

  // Scroll hints: shown at any width while their table really overflows its wrap. Without scripts
  // CSS shows them on phones only.
  for (const hint of document.querySelectorAll("[data-scroll-hint]")) {
    const id = hint.dataset && hint.dataset.scrollHint;
    const wrap = id ? document.getElementById(id) : null;
    if (!wrap) continue;
    const measure = () => {
      hint.hidden = !(wrap.scrollWidth > wrap.clientWidth + 1);
      hint.classList.add("is-measured");
    };
    measure();
    if (typeof window !== "undefined" && window.addEventListener) window.addEventListener("resize", measure);
  }

  const form = document.querySelector(".reconcile-review-form");
  if (!form) return;
  const rows = Array.from(form.querySelectorAll("[data-reconcile-row]"));
  const applyCount = form.querySelector("[data-apply-count]");
  const applyButton = form.querySelector("[data-apply-button]");
  const confirmed = form.querySelector('input[name="confirmed"]');
  const applyHint = form.querySelector("[data-apply-hint]");

  // Chosen inventory printing: the facts line under the select repeats the option's facts after
  // the name (set, number, finish, quantity) in the shared separator form, and shows only while the
  // closed select cuts the option (the whole option text is
  // measured with the select's own font). Without scripts the server renders it whenever a printing
  // is chosen.
  let measure = null;
  function selectShowsWhole(select, text) {
    if (typeof window === "undefined" || !window.getComputedStyle || !select.clientWidth) return false;
    if (!measure) {
      const canvas = document.createElement ? document.createElement("canvas") : null;
      measure = canvas && canvas.getContext ? canvas.getContext("2d") : null;
      if (!measure) return false;
    }
    const style = window.getComputedStyle(select);
    measure.font = `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    const room = select.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
    // A small margin: the select draws its text a little narrower than the canvas measures.
    return measure.measureText(text).width <= room - 4;
  }
  function showFacts(row) {
    const facts = row.querySelector("[data-printing-facts]");
    if (!facts) return;
    const printing = row.querySelector("select");
    const choice = printing.selectedOptions[0];
    const text = printing.value && choice ? (choice.textContent || "").trim() : "";
    if (facts.dataset.text !== text) {
      facts.dataset.text = text;
      const list = document.createElement("span");
      list.className = "sep-list";
      // The facts after the name: the select always shows the start of the option.
      text.split(" · ").slice(1).forEach((part) => {
        const item = document.createElement("span");
        item.className = "sep-item";
        item.textContent = part;
        list.append(item);
      });
      facts.replaceChildren(...(text ? [list] : []));
    }
    facts.hidden = !text || selectShowsWhole(printing, text);
  }
  const showAllFacts = () => rows.forEach(showFacts);

  function updatePreview() {
    const remaining = new Map();
    let selectedRows = 0;
    for (const row of rows) {
      const selected = row.querySelector('input[type="checkbox"]');
      const printing = row.querySelector("select");
      const choice = printing.selectedOptions[0];
      const identity = printing.value || row.dataset.newIdentity;
      // A long printing label can be cut off by the select; the tooltip carries it in full.
      printing.title = printing.value && choice ? (choice.textContent || "").trim() : "";
      showFacts(row);
      const before = printing.value ? Number(choice.dataset.quantity) : identity ? 0 : null;
      const current = identity && remaining.has(identity) ? remaining.get(identity) : before;
      row.querySelector("[data-current]").textContent = current ?? "—";
      const proposed = row.querySelector("[data-proposed]");
      if (!selected.checked || selected.disabled) {
        proposed.textContent = "Not selected";
        continue;
      }
      selectedRows += 1;
      const total = row.querySelector('input[type="number"]');
      const amount = Number(total ? total.value : row.dataset.quantity);
      if (!identity || !Number.isSafeInteger(amount) || amount < 0 || current === null) {
        proposed.textContent = "Review required";
        continue;
      }
      const after = form.dataset.kind === "snapshot" ? amount : current - (form.dataset.basis === "already_reflected" ? 0 : amount);
      proposed.textContent = after < 0 ? "Exceeds owned quantity" : String(after);
      remaining.set(identity, after);
    }
    if (applyCount) {
      const total = applyCount.dataset.total || String(rows.length);
      applyCount.textContent = `${selectedRows} of ${total} row${total === "1" ? "" : "s"} selected`;
    }
    // Apply stays disabled until the confirmation is ticked and a row is selected. The server
    // checks both again; without scripts the button stays enabled.
    if (applyButton) applyButton.disabled = !(confirmed && confirmed.checked && selectedRows > 0);
    // A disabled Apply states its reason beside it: rows are selected but the confirmation is not ticked.
    if (applyHint) applyHint.hidden = !(selectedRows > 0 && confirmed && !confirmed.checked);
  }

  form.addEventListener("change", updatePreview);
  form.addEventListener("input", updatePreview);
  updatePreview();
  // Measure again when a select changes size (window width, text size) and once web fonts load.
  if (typeof ResizeObserver === "function") {
    const observer = new ResizeObserver(showAllFacts);
    rows.forEach((row) => observer.observe(row.querySelector("select")));
  } else if (typeof window !== "undefined" && window.addEventListener) {
    window.addEventListener("resize", showAllFacts);
  }
  if (document.fonts && document.fonts.ready) document.fonts.ready.then(showAllFacts);
})();
