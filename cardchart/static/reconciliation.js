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

  const form = document.querySelector(".reconcile-review-form");
  if (!form) return;
  const rows = Array.from(form.querySelectorAll("[data-reconcile-row]"));
  const applyCount = form.querySelector("[data-apply-count]");
  let measure = null;

  // True when the select is too narrow to show its chosen label, so the browser cuts it off.
  function cutOff(select, text) {
    if (!text || typeof getComputedStyle !== "function") return false;
    const style = getComputedStyle(select);
    measure = measure || document.createElement("canvas").getContext("2d");
    if (!measure) return false;
    measure.font = style.font || `${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    const room = select.clientWidth - parseFloat(style.paddingLeft || 0) - parseFloat(style.paddingRight || 0);
    return room > 0 && measure.measureText(text).width > room;
  }

  function updatePreview() {
    const remaining = new Map();
    let selectedRows = 0;
    for (const row of rows) {
      const selected = row.querySelector('input[type="checkbox"]');
      const printing = row.querySelector("select");
      const choice = printing.selectedOptions[0];
      const identity = printing.value || row.dataset.newIdentity;
      // Repeat the chosen label in full under the select only when the select cuts it off.
      const full = row.querySelector("[data-printing-full]");
      if (full) {
        const text = printing.value && choice ? choice.textContent.trim() : "";
        const show = cutOff(printing, text);
        full.textContent = show ? text : "";
        full.hidden = !show;
      }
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
      applyCount.textContent = `${selectedRows} of ${total} row${total === "1" ? "" : "s"} selected.`;
    }
  }

  form.addEventListener("change", updatePreview);
  form.addEventListener("input", updatePreview);
  if (typeof window !== "undefined" && window.addEventListener) window.addEventListener("resize", updatePreview);
  updatePreview();
})();
