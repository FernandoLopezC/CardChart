(() => {
  const form = document.querySelector("#goal-authoring-form");
  if (!form) return;

  const setSearch = form.querySelector("#set-search");
  const setSelect = form.querySelector("#set-code");
  const language = form.querySelector("#goal-language");
  const collectorFrom = form.querySelector("#collector-from");
  const collectorTo = form.querySelector("#collector-to");
  const metadataFilters = form.querySelector("#metadata-filters");
  const selectedInput = form.querySelector("#selected-entry-keys");
  const submitButton = form.querySelector("#review-selected");
  const selectionCount = form.querySelector("#selection-count");
  const emptyState = form.querySelector("#preview-empty");
  const loadingState = form.querySelector("#preview-loading");
  const errorState = form.querySelector("#preview-error");
  const errorMessage = form.querySelector("#preview-error-message") || errorState;
  const results = form.querySelector("#preview-results");
  const treatmentFilters = form.querySelector("#treatment-filters");
  const selectedPreview = form.querySelector("#selected-card-preview");
  const cardGrid = form.querySelector("#preview-card-grid");
  const visibleCount = form.querySelector("#visible-count");
  const selectVisible = form.querySelector("#select-visible");
  const deselectVisible = form.querySelector("#deselect-visible");
  const selectedOnlyButton = form.querySelector("#toggle-selected-only");

  const setOptions = Array.from(setSelect.options);
  let entries = [];
  let knownKeys = new Set();
  // Cards removed by hand in this set; a filter change must not select them again.
  let removedKeys = new Set();
  let selectedKeys = new Set();
  let submittedKeys = null;
  try {
    const submitted = selectedInput.value.trim();
    if (submitted) {
      const parsed = JSON.parse(submitted);
      if (Array.isArray(parsed) && parsed.every((key) => typeof key === "string")) {
        submittedKeys = new Set(parsed);
      }
    }
  } catch (_error) {
    // Invalid hidden input is treated like a fresh form.
  }
  let hasLoadedPreview = false;
  let activeTreatments = new Set();
  let selectedOnly = false;
  let requestController = null;
  let debounceTimer = null;
  let lastSetCode = "";
  let markedFields = [];

  // A preview error that concerns form fields (for example an inverted collector range) is also
  // shown at those fields: aria-invalid on each control and the message in its .field-error line.
  function showFieldErrors(fields, message) {
    for (const {control, error} of markedFields) {
      if (control) {
        control.removeAttribute("aria-invalid");
        const ids = (control.getAttribute("aria-describedby") || "").split(" ").filter((id) => id && id !== error?.id);
        if (ids.length) control.setAttribute("aria-describedby", ids.join(" "));
        else control.removeAttribute("aria-describedby");
      }
      if (error) error.hidden = true;
    }
    markedFields = [];
    for (const name of fields || []) {
      const control = form.querySelector(`[name="${name}"]`);
      const error = form.querySelector(`[data-field-error~="${name}"]`);
      if (!control && !error) continue;
      if (error) {
        const text = error.querySelector("[data-field-error-text]") || error;
        text.textContent = message;
        error.hidden = false;
        const details = typeof error.closest === "function" ? error.closest("details") : null;
        if (details) details.open = true;
      }
      if (control) {
        control.setAttribute("aria-invalid", "true");
        const ids = (control.getAttribute("aria-describedby") || "").split(" ").filter(Boolean);
        if (error && error.id && !ids.includes(error.id)) control.setAttribute("aria-describedby", [error.id, ...ids].join(" "));
      }
      markedFields.push({control, error});
    }
    const first = markedFields.find((marked) => marked.control);
    return first ? first.control : null;
  }

  // When a preview error is shown at its fields, the preview panel keeps only a short link to the
  // first one; the full message appears once, at the field.
  const FIELD_LINK_TEXT = {
    collector_from: "Check the collector numbers.",
    collector_to: "Check the collector numbers.",
    metadata_filters: "Check the Scryfall field filters.",
  };
  function fieldLink(control) {
    const link = document.createElement("a");
    link.href = `#${control.id}`;
    link.textContent = FIELD_LINK_TEXT[control.name] || "Check the marked field.";
    link.addEventListener("click", (event) => {
      event.preventDefault();
      const details = typeof control.closest === "function" ? control.closest("details") : null;
      if (details) details.open = true;
      control.focus();
    });
    return link;
  }

  function filterSetOptions() {
    const query = setSearch.value.trim().toLowerCase();
    for (const option of setOptions) {
      if (!option.value) continue;
      option.hidden = Boolean(query) && !option.dataset.search.includes(query);
    }
  }

  function previewParameters() {
    return new URLSearchParams({
      set_code: setSelect.value,
      language: language.value,
      collector_from: collectorFrom.value,
      collector_to: collectorTo.value,
      metadata_filters: metadataFilters.value,
    });
  }

  async function loadPreview() {
    if (!setSelect.value) {
      entries = [];
      showState("empty");
      updateSelection();
      return;
    }
    if (requestController) requestController.abort();
    requestController = new AbortController();
    showState("loading");
    selectionCount.textContent = "Loading cards…";
    try {
      const response = await fetch(
        `${form.dataset.previewUrl}?${previewParameters()}`,
        {signal: requestController.signal, headers: {Accept: "application/json"}},
      );
      const payload = await response.json();
      if (!response.ok) {
        const failure = new Error(payload.error || "Could not load cards.");
        failure.fields = Array.isArray(payload.fields) ? payload.fields : [];
        throw failure;
      }
      showFieldErrors([], "");

      const setChanged = lastSetCode !== setSelect.value;
      const nextKeys = new Set(payload.entries.map((entry) => entry.key));
      if (!hasLoadedPreview && submittedKeys !== null) {
        selectedKeys = new Set(
          Array.from(submittedKeys).filter((key) => nextKeys.has(key)),
        );
      } else if (setChanged || !knownKeys.size) {
        selectedKeys = new Set(nextKeys);
        removedKeys = new Set();
      } else {
        for (const key of knownKeys) {
          if (selectedKeys.has(key)) removedKeys.delete(key);
          else removedKeys.add(key);
        }
        selectedKeys = new Set(
          Array.from(nextKeys).filter((key) => !removedKeys.has(key)),
        );
      }
      lastSetCode = setSelect.value;
      hasLoadedPreview = true;
      knownKeys = nextKeys;
      entries = payload.entries;
      activeTreatments = new Set(payload.treatments.map((item) => item.key));
      selectedOnly = false;
      selectedOnlyButton.textContent = "Show selected only";
      selectedOnlyButton.setAttribute("aria-pressed", "false");
      renderTreatments(payload.treatments);
      renderCards();
      showState("results");
      updateSelection();
    } catch (error) {
      if (error.name === "AbortError") return;
      entries = [];
      const firstField = showFieldErrors(error.fields, error.message);
      if (firstField) {
        errorMessage.textContent = "";
        errorMessage.replaceChildren(fieldLink(firstField));
      } else {
        errorMessage.textContent = error.message;
      }
      showState("error");
      updateSelection();
    }
  }

  // Exactly one preview state is visible at a time: prompt, loading, error or the gallery.
  function showState(state) {
    emptyState.hidden = state !== "empty";
    loadingState.hidden = state !== "loading";
    errorState.hidden = state !== "error";
    results.hidden = state !== "results";
    form.dataset.previewState = state;
  }

  function renderTreatments(treatments) {
    treatmentFilters.replaceChildren();
    for (const treatment of treatments) {
      const chip = document.createElement("button");
      chip.type = "button";
      chip.className = "chip treatment-filter";
      chip.value = treatment.key;
      chip.setAttribute("aria-pressed", "true");
      chip.addEventListener("click", () => {
        const active = !activeTreatments.has(treatment.key);
        if (active) activeTreatments.add(treatment.key);
        else activeTreatments.delete(treatment.key);
        chip.setAttribute("aria-pressed", String(active));
        renderCards();
      });
      const count = document.createElement("span");
      count.className = "chip-count";
      count.textContent = String(treatment.count);
      chip.append(`${treatment.label} `, count);
      treatmentFilters.append(chip);
    }
  }

  function visibleEntries() {
    return entries.filter((entry) => {
      const matchesTreatment = entry.treatment_keys.some((key) =>
        activeTreatments.has(key),
      );
      return matchesTreatment && (!selectedOnly || selectedKeys.has(entry.key));
    });
  }

  // Each gallery tile is one label: the whole tile toggles its checkbox. The selected
  // state shows a check mark and the words "Included" or "Not included", not colour alone.
  function renderCards() {
    const visible = visibleEntries();
    cardGrid.replaceChildren();
    for (const entry of visible) {
      const tile = document.createElement("label");
      tile.className = "preview-card";
      const checkbox = document.createElement("input");
      checkbox.type = "checkbox";
      checkbox.className = "preview-card-check";
      checkbox.checked = selectedKeys.has(entry.key);
      checkbox.setAttribute("aria-label", `Include ${entry.name}`);
      const state = document.createElement("span");
      state.className = "preview-card-state";
      state.setAttribute("aria-hidden", "true");
      const showSelected = () => {
        tile.classList.toggle("selected", checkbox.checked);
        state.textContent = checkbox.checked ? "Included" : "Not included";
      };
      checkbox.addEventListener("change", () => {
        if (checkbox.checked) selectedKeys.add(entry.key);
        else selectedKeys.delete(entry.key);
        showSelected();
        updateSelection();
        if (selectedOnly && !checkbox.checked) renderCards();
      });
      showSelected();

      const art = document.createElement("span");
      art.className = "preview-card-art";
      if (entry.image_url) {
        const image = document.createElement("img");
        image.src = entry.image_url;
        image.alt = "";
        image.loading = "lazy";
        art.append(image);
      } else {
        const placeholder = document.createElement("span");
        placeholder.className = "preview-card-placeholder";
        placeholder.textContent = "No image";
        art.append(placeholder);
      }

      const body = document.createElement("span");
      body.className = "preview-card-body";
      const heading = document.createElement("strong");
      // Long card names hyphenate first (shared .hyphenate); breaking anywhere is the last resort.
      heading.className = "preview-card-name hyphenate";
      heading.textContent = entry.name;
      const metadata = document.createElement("span");
      // The same identity markup as ui.card_identity: "#14 · 1 version" with the shared separator list.
      metadata.className = "preview-card-meta";
      const facts = document.createElement("span");
      facts.className = "sep-list";
      for (const text of [`#${entry.collector_number}`, `${entry.version_count} version${entry.version_count === 1 ? "" : "s"}`]) {
        const fact = document.createElement("span");
        fact.className = "sep-item";
        fact.textContent = text;
        facts.append(fact);
      }
      metadata.append(facts);
      const badges = document.createElement("span");
      badges.className = "treatment-badges";
      for (const treatment of entry.treatments) {
        const badge = document.createElement("span");
        badge.className = "badge badge-neutral";
        badge.textContent = treatment;
        badges.append(badge);
      }
      // The check box and its state pill sit under the art, so they never cover the card name.
      const stateRow = document.createElement("span");
      stateRow.className = "preview-card-state-row";
      stateRow.append(checkbox, state);
      body.append(stateRow, heading, metadata, badges);
      tile.append(art, body);
      cardGrid.append(tile);
    }
    visibleCount.textContent = `Showing ${visible.length} of ${entries.length}`;
  }

  function updateSelection() {
    const selected = entries.filter((entry) => selectedKeys.has(entry.key));
    selectedInput.value = JSON.stringify(selected.map((entry) => entry.key));
    selectionCount.textContent = entries.length
      ? `${selected.length} of ${entries.length} selected`
      : setSelect.value ? "No cards selected" : "Choose a set";
    submitButton.disabled = selected.length === 0;
    if (!selectedPreview) return;
    selectedPreview.replaceChildren();
    for (const entry of selected.slice(0, 8)) {
      const item = document.createElement("span");
      if (entry.image_url) {
        const image = document.createElement("img");
        image.src = entry.image_url;
        image.alt = "";
        item.append(image);
      }
      // The name sits in its own element so a long name ends in an ellipsis inside its chip;
      // the chip's title keeps the full name readable.
      const name = document.createElement("span");
      name.className = "selected-card-name";
      name.textContent = entry.name;
      item.title = entry.name;
      item.append(name);
      selectedPreview.append(item);
    }
    if (selected.length > 8) {
      const more = document.createElement("span");
      more.className = "selected-card-more";
      more.textContent = `+${selected.length - 8} more`;
      selectedPreview.append(more);
    }
  }

  function schedulePreview() {
    window.clearTimeout(debounceTimer);
    debounceTimer = window.setTimeout(loadPreview, 350);
  }

  setSearch.addEventListener("input", filterSetOptions);
  setSelect.addEventListener("change", loadPreview);
  language.addEventListener("change", loadPreview);
  collectorFrom.addEventListener("input", schedulePreview);
  collectorTo.addEventListener("input", schedulePreview);
  metadataFilters.addEventListener("input", schedulePreview);
  selectVisible.addEventListener("click", () => {
    for (const entry of visibleEntries()) selectedKeys.add(entry.key);
    renderCards();
    updateSelection();
  });
  deselectVisible.addEventListener("click", () => {
    for (const entry of visibleEntries()) selectedKeys.delete(entry.key);
    renderCards();
    updateSelection();
  });
  selectedOnlyButton.addEventListener("click", () => {
    selectedOnly = !selectedOnly;
    selectedOnlyButton.textContent = selectedOnly
      ? "Show all matching"
      : "Show selected only";
    selectedOnlyButton.setAttribute("aria-pressed", String(selectedOnly));
    renderCards();
  });
  form.addEventListener("submit", (event) => {
    if (!selectedKeys.size) {
      event.preventDefault();
      errorMessage.textContent = "Select at least one card before continuing.";
      showState("error");
    }
  });

  filterSetOptions();
  if (setSelect.value) loadPreview();
})();
