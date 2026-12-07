(() => {
  const $ = (id) => document.getElementById(id);
  const els = {
    summary: $("summary"), books: $("books"), search: $("search"), sort: $("sort"), filters: $("filters"),
    empty: $("empty"), emptyTitle: $("empty-title"), emptyText: $("empty-text"), emptyActions: $("empty-actions"),
    bookDialog: $("book-dialog"), bookForm: $("book-form"), bookTitle: $("book-dialog-title"),
    lendDialog: $("lend-dialog"), lendForm: $("lend-form"), lendBook: $("lend-book"), lendDue: $("lend-due"),
    importDialog: $("import-dialog"), importForm: $("import-form"), importFile: $("import-file"),
    dropzone: $("dropzone"), dropTitle: $("dropzone-title"), dropHint: $("dropzone-hint"), importPreview: $("import-preview"),
    exportDialog: $("export-dialog"), exportForm: $("export-form"), exportCount: $("export-count"),
    genres: $("genres"), borrowers: $("borrowers"), toast: $("toast"),
  };

  const FIELDS = ["title", "author", "genre", "year", "edition"];
  const state = { status: "", editing: null, lending: null, total: 0 };

  const ICONS = {
    edit: '<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 20h4L19 9a2.8 2.8 0 0 0-4-4L4 16v4Z" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round"/></svg>',
    trash: '<svg width="16" height="16" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>',
  };

  // ---------- Helpers ----------
  async function api(path, options = {}) {
    const headers = typeof options.body === "string" ? { "Content-Type": "application/json" } : {};
    const res = await fetch(path, { headers, ...options });
    if (res.status === 204) return null;
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || "Something went wrong");
    return data;
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text != null) node.textContent = text;
    return node;
  }

  function button(className, label, onClick, html) {
    const b = el("button", className, html ? null : label);
    b.type = "button";
    if (html) { b.innerHTML = html; b.title = label; }
    b.setAttribute("aria-label", label);
    b.onclick = onClick;
    return b;
  }

  const dateFmt = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric" });
  const formatDate = (iso) => dateFmt.format(new Date(iso + "T00:00:00"));
  const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

  function daysUntil(iso) {
    const today = new Date(); today.setHours(0, 0, 0, 0);
    return Math.round((new Date(iso + "T00:00:00") - today) / 86400000);
  }

  function setOptions(datalist, values) {
    datalist.replaceChildren(...values.map((v) => Object.assign(document.createElement("option"), { value: v })));
  }

  // ---------- Rendering ----------
  function loanLabel(book) {
    const { borrower, due } = book.loan;
    const days = daysUntil(due);
    if (book.status === "overdue") return `Overdue ${plural(-days, "day")} · ${borrower}`;
    if (days === 0) return `Due today · ${borrower}`;
    return `${borrower} · due ${formatDate(due)}`;
  }

  function renderBook(book) {
    const li = el("li", "book");
    const main = el("div", "book-main");
    main.append(el("div", "book-title", book.title));

    const meta = el("div", "book-meta");
    meta.append(el("span", null, book.author));
    if (book.genre) meta.append(el("span", "chip", book.genre));
    if (book.year) meta.append(el("span", null, book.year));
    if (book.edition) meta.append(el("span", null, `Ed. ${book.edition}`));
    main.append(meta);

    if (book.loan) main.append(el("span", `status ${book.status}`, loanLabel(book)));

    const actions = el("div", "book-actions");
    actions.append(
      book.loan
        ? button("text-btn", "Return", () => returnBook(book))
        : button("text-btn", "Lend", () => openLend(book)),
      button("icon-btn", `Edit ${book.title}`, () => openBook(book), ICONS.edit),
    );
    const del = button("icon-btn danger", `Delete ${book.title}`, () => askDelete(del, book), ICONS.trash);
    actions.append(del);

    li.append(main, actions);
    return li;
  }

  function renderStats(stats) {
    const parts = [plural(stats.total, "book")];
    if (stats.on_loan) parts.push(`${stats.on_loan} on loan`);
    if (stats.overdue) parts.push(`${stats.overdue} overdue`);
    els.summary.textContent = parts.join(" · ");
    for (const span of els.filters.querySelectorAll("[data-count]")) {
      const n = stats[span.dataset.count];
      span.textContent = n || "";
    }
  }

  function renderEmpty(books, query, stats) {
    els.empty.hidden = books.length > 0;
    if (books.length) return;
    const noBooks = stats.total === 0;
    els.emptyActions.hidden = !noBooks;
    if (noBooks) {
      els.emptyTitle.textContent = "No books yet";
      els.emptyText.textContent = "Add your first book or import a library to get started.";
    } else if (query) {
      els.emptyTitle.textContent = "No matches";
      els.emptyText.textContent = `Nothing found for “${query}”.`;
    } else {
      const label = { available: "available", on_loan: "on loan", overdue: "overdue" }[state.status];
      els.emptyTitle.textContent = `No ${label} books`;
      els.emptyText.textContent = state.status === "overdue" ? "Everything is back on time." : "Try another filter.";
    }
  }

  async function load() {
    const query = els.search.value.trim();
    const params = new URLSearchParams({ sort: els.sort.value });
    if (query) params.set("q", query);
    if (state.status) params.set("status", state.status);
    try {
      const [books, stats, all] = await Promise.all([
        api(`/api/books?${params}`), api("/api/stats"), api("/api/books"),
      ]);
      els.books.replaceChildren(...books.map(renderBook));
      state.total = stats.total;
      renderStats(stats);
      renderEmpty(books, query, stats);
      // Suggestions for the forms
      const unique = (xs) => [...new Set(xs.filter(Boolean))].sort();
      setOptions(els.genres, unique(all.map((b) => b.genre)));
      setOptions(els.borrowers, unique(all.map((b) => b.loan && b.loan.borrower)));
    } catch (err) {
      toast(err.message);
    }
  }

  // ---------- Dialog helpers ----------
  function formError(form, message, field) {
    const p = form.querySelector(".form-error");
    p.textContent = message;
    p.hidden = false;
    if (field) { field.setAttribute("aria-invalid", "true"); field.focus(); }
  }

  function resetForm(form) {
    form.reset();
    form.querySelector(".form-error").hidden = true;
    for (const input of form.querySelectorAll("input")) input.removeAttribute("aria-invalid");
  }

  async function submit(form, request, done) {
    const btn = form.querySelector('[type="submit"]');
    btn.disabled = true;
    try {
      await request();
      form.closest("dialog").close();
      done();
      load();
    } catch (err) {
      formError(form, err.message);
    } finally {
      btn.disabled = false;
    }
  }

  for (const dialog of [els.bookDialog, els.lendDialog, els.importDialog, els.exportDialog]) {
    dialog.querySelector("[data-close]").onclick = () => dialog.close();
    dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); });
  }

  // ---------- Add / edit ----------
  function openBook(book = null) {
    state.editing = book ? book.id : null;
    resetForm(els.bookForm);
    els.bookTitle.textContent = book ? "Edit book" : "Add book";
    els.bookForm.querySelector('[type="submit"]').textContent = book ? "Save changes" : "Add book";
    if (book) for (const name of FIELDS) els.bookForm.elements[name].value = book[name] ?? "";
    els.bookDialog.showModal();
    els.bookForm.elements.title.focus();
  }

  els.bookForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = els.bookForm.elements;
    for (const name of ["title", "author"]) {
      if (!f[name].value.trim()) return formError(els.bookForm, `${name[0].toUpperCase()}${name.slice(1)} is required.`, f[name]);
    }
    const data = Object.fromEntries(FIELDS.map((n) => [n, f[n].value.trim() || null]));
    const id = state.editing;
    submit(
      els.bookForm,
      () => id
        ? api(`/api/books/${id}`, { method: "PUT", body: JSON.stringify(data) })
        : api("/api/books", { method: "POST", body: JSON.stringify(data) }),
      () => toast(id ? "Changes saved" : `Added “${data.title}”`),
    );
  });

  // ---------- Lend / return ----------
  function updateDueHint() {
    const days = parseInt(els.lendForm.elements.days.value, 10);
    if (!(days >= 1 && days <= 365)) { els.lendDue.textContent = "Between 1 and 365 days."; return; }
    const due = new Date(); due.setDate(due.getDate() + days);
    els.lendDue.textContent = `Due ${new Intl.DateTimeFormat(undefined, { weekday: "short", month: "short", day: "numeric" }).format(due)}`;
  }

  function openLend(book) {
    state.lending = book;
    resetForm(els.lendForm);
    els.lendBook.textContent = `${book.title} · ${book.author}`;
    updateDueHint();
    els.lendDialog.showModal();
    els.lendForm.elements.borrower.focus();
  }

  els.lendForm.elements.days.addEventListener("input", updateDueHint);
  els.lendForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const f = els.lendForm.elements;
    const borrower = f.borrower.value.trim();
    if (!borrower) return formError(els.lendForm, "Borrower is required.", f.borrower);
    const book = state.lending;
    submit(
      els.lendForm,
      () => api(`/api/books/${book.id}/lend`, { method: "POST", body: JSON.stringify({ borrower, days: f.days.value || 14 }) }),
      () => toast(`Lent “${book.title}” to ${borrower}`),
    );
  });

  async function returnBook(book) {
    try {
      await api(`/api/books/${book.id}/return`, { method: "POST" });
      toast(`“${book.title}” returned`);
      load();
    } catch (err) {
      toast(err.message);
    }
  }

  // ---------- Delete (inline confirm, no browser dialogs) ----------
  function askDelete(trigger, book) {
    let timer;
    const restore = () => { clearTimeout(timer); if (confirm.isConnected) confirm.replaceWith(trigger); };
    const confirm = button("confirm-btn", `Confirm delete ${book.title}`, async () => {
      clearTimeout(timer);
      try {
        await api(`/api/books/${book.id}`, { method: "DELETE" });
        toast(`Deleted “${book.title}”`);
        load();
      } catch (err) {
        toast(err.message);
        restore();
      }
    });
    confirm.textContent = "Delete?";
    confirm.onblur = () => { timer = setTimeout(restore, 150); };
    trigger.replaceWith(confirm);
    confirm.focus();
    timer = setTimeout(restore, 4000);
  }

  // ---------- Import library ----------
  const importSubmit = els.importForm.querySelector('[type="submit"]');
  let importFile = null;
  let importCount = 0;

  function resetImport() {
    importFile = null;
    resetForm(els.importForm);
    els.importPreview.hidden = true;
    els.dropzone.classList.remove("ready", "dragging");
    els.dropTitle.textContent = "Choose a file or drop it here";
    els.dropHint.textContent = ".csv or .json · up to 2 MB";
    importSubmit.disabled = true;
    importSubmit.textContent = "Import";
  }

  function openImport() {
    resetImport();
    els.importDialog.showModal();
  }

  function uploadForm(file) {
    const data = new FormData();
    data.append("file", file);
    return data;
  }

  async function chooseFile(file) {
    resetImport();
    if (!file) return;
    importFile = file;
    els.dropTitle.textContent = file.name;
    els.dropHint.textContent = "Checking file…";
    try {
      const { count } = await api("/api/import?dry_run=1", { method: "POST", body: uploadForm(file) });
      if (importFile !== file) return; // a newer file was chosen meanwhile
      importCount = count;
      els.dropzone.classList.add("ready");
      els.dropHint.textContent = "Click to choose a different file";
      els.importPreview.textContent = `Ready to add ${plural(count, "book")} to your library.`;
      els.importPreview.hidden = false;
      importSubmit.textContent = `Import ${plural(count, "book")}`;
      importSubmit.disabled = false;
    } catch (err) {
      if (importFile !== file) return;
      els.dropHint.textContent = "Click to choose a different file";
      formError(els.importForm, err.message);
    }
  }

  els.importFile.addEventListener("change", () => chooseFile(els.importFile.files[0]));
  for (const type of ["dragenter", "dragover"]) {
    els.dropzone.addEventListener(type, (e) => { e.preventDefault(); els.dropzone.classList.add("dragging"); });
  }
  els.dropzone.addEventListener("dragleave", () => els.dropzone.classList.remove("dragging"));
  els.dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    els.dropzone.classList.remove("dragging");
    chooseFile(e.dataTransfer.files[0]);
  });

  els.importForm.addEventListener("submit", (e) => {
    e.preventDefault();
    if (!importFile) return;
    const file = importFile;
    submit(
      els.importForm,
      () => api("/api/import", { method: "POST", body: uploadForm(file) }),
      () => toast(`Imported ${plural(importCount, "book")}`),
    );
  });

  // ---------- Export library ----------
  function openExport() {
    els.exportCount.textContent = state.total
      ? `Download a copy of all ${plural(state.total, "book")}.`
      : "Your library is empty, so the file will have no books.";
    els.exportDialog.showModal();
  }

  els.exportForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const format = els.exportForm.elements.format.value;
    const link = Object.assign(document.createElement("a"), { href: `/api/export.${format}`, download: "" });
    document.body.append(link);
    link.click();
    link.remove();
    els.exportDialog.close();
    toast(`Exported ${plural(state.total, "book")} as ${format.toUpperCase()}`);
  });

  // ---------- Toast ----------
  let toastTimer;
  function toast(message) {
    els.toast.textContent = message;
    els.toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => (els.toast.hidden = true), 2500);
  }

  // ---------- Search, filter, sort ----------
  let searchTimer;
  els.search.addEventListener("input", () => { clearTimeout(searchTimer); searchTimer = setTimeout(load, 200); });
  els.search.addEventListener("keydown", (e) => { if (e.key === "Escape") { els.search.value = ""; load(); } });
  els.sort.addEventListener("change", () => { remember(); load(); });

  els.filters.addEventListener("click", (e) => {
    const tab = e.target.closest(".tab");
    if (!tab) return;
    state.status = tab.dataset.status;
    for (const t of els.filters.querySelectorAll(".tab")) t.setAttribute("aria-pressed", String(t === tab));
    load();
  });

  document.addEventListener("keydown", (e) => {
    const typing = ["INPUT", "SELECT", "TEXTAREA"].includes(document.activeElement.tagName);
    if (typing || document.querySelector("dialog[open]")) return;
    if (e.key === "/") { e.preventDefault(); els.search.focus(); }
    if (e.key === "n") { e.preventDefault(); openBook(); }
  });

  $("add-btn").onclick = () => openBook();
  $("empty-add").onclick = () => openBook();
  $("import-btn").onclick = () => openImport();
  $("empty-import").onclick = () => openImport();
  $("export-btn").onclick = () => openExport();

  // Remember sort choice per browser (optional convenience).
  function remember() { try { localStorage.setItem("library.sort", els.sort.value); } catch {} }
  try { const s = localStorage.getItem("library.sort"); if (s) els.sort.value = s; } catch {}

  load();
})();
