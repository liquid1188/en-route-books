/* En Route Books and Media. Site behaviour, no dependencies.
   Everything here is an enhancement: every page reads and links without it. */
(() => {
  "use strict";
  const doc = document;
  const root = doc.documentElement;
  const BASE = root.dataset.base || "/";
  const $ = (s, el = doc) => el.querySelector(s);
  const $$ = (s, el = doc) => [...el.querySelectorAll(s)];
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fold = (s) => String(s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, " ").trim();
  const reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const smooth = reduced ? "auto" : "smooth";
  const store = {
    get(k, d) { try { const v = localStorage.getItem(k); return v ? JSON.parse(v) : d; } catch (e) { return d; } },
    set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) { /* private mode */ } },
  };
  const bookUrl = (slug) => `${BASE}books/${slug}/`;
  const plural = (n, one, many) => `${n} ${n === 1 ? one : many || one + "s"}`;

  /* ---------- catalog index, loaded once when something needs it ---------- */
  let indexP;
  const loadIndex = () => (indexP ||= fetch(`${BASE}search.json`).then((r) => r.json()).then((d) => {
    const people = d.people.map(([slug, name, sort, count, photo]) => ({ slug, name, sort, count, photo, f: fold(name) }));
    const bySlug = {};
    d.books.forEach((b, i) => {
      b.i = i;
      b._t = fold(b.t); b._u = fold(b.u); b._a = fold(`${b.a} ${b.o || ""}`); b._k = fold(b.k.join(" ")); b._b = fold(b.b);
      bySlug[b.s] = b;
    });
    return { books: d.books, people, bySlug };
  }));

  /* ---------- search scoring, shared by the header search and the catalog ---------- */
  const STOP = new Set(["the", "of", "and", "a", "an", "in", "to", "for", "on", "by", "with"]);
  const tokens = (q) => { const all = fold(q).split(" ").filter(Boolean); const keep = all.filter((t) => !STOP.has(t)); return keep.length ? keep : all; };
  const starts = (hay, t) => hay.startsWith(t) || hay.includes(` ${t}`);
  const scoreBook = (b, toks, phrase) => {
    let score = 0;
    for (const t of toks) {
      let s = 0;
      if (starts(b._t, t)) s = 10; else if (t.length > 2 && b._t.includes(t)) s = 6;
      if (starts(b._a, t)) s = Math.max(s, 8); else if (t.length > 2 && b._a.includes(t)) s = Math.max(s, 5);
      if (!s && starts(b._u, t)) s = 4;
      if (!s && starts(b._k, t)) s = 3;
      if (!s && t.length > 3 && b.s.includes(t)) s = 2;
      if (!s && t.length > 2 && starts(b._b, t)) s = 1;
      if (!s) return 0;
      score += s;
    }
    if (phrase.length > 2) { if (b._t === phrase) score += 30; else if (b._t.startsWith(phrase)) score += 12; else if (b._t.includes(phrase)) score += 6; }
    return score;
  };
  const lev1 = (a, b, max) => {
    if (Math.abs(a.length - b.length) > max) return false;
    let prev = Array.from({ length: b.length + 1 }, (_, i) => i);
    for (let i = 1; i <= a.length; i++) {
      const cur = [i]; let low = i;
      for (let j = 1; j <= b.length; j++) { cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1)); low = Math.min(low, cur[j]); }
      if (low > max) return false;
      prev = cur;
    }
    return prev[b.length] <= max;
  };
  let vocab;
  const nearWord = (data, t) => {
    if (t.length < 4) return null;
    if (!vocab) { vocab = new Map(); for (const b of data.books) for (const w of `${b._t} ${b._a}`.split(" ")) if (w.length > 3) vocab.set(w, (vocab.get(w) || 0) + 1); }
    const max = t.length >= 8 ? 2 : 1; let best = null;
    for (const [w, n] of vocab) if (w[0] === t[0] && lev1(t, w, max) && (!best || n > best[1])) best = [w, n];
    return best && best[0];
  };
  // Returns { list:[{b,score}], corrected:"query used" | null }
  const searchBooks = (data, q) => {
    let toks = tokens(q); if (!toks.length) return { list: data.books.map((b) => ({ b, score: 0 })), corrected: null };
    const run = (tk) => { const phrase = tk.join(" "); const out = []; for (const b of data.books) { const s = scoreBook(b, tk, phrase); if (s) out.push({ b, score: s }); } return out; };
    let list = run(toks); let corrected = null;
    if (!list.length) {
      const fixed = toks.map((t) => (data.books.some((b) => starts(b._t, t) || starts(b._a, t)) ? t : nearWord(data, t) || t));
      if (fixed.join(" ") !== toks.join(" ")) { list = run(fixed); if (list.length) corrected = fixed.join(" "); }
    }
    list.sort((x, y) => y.score - x.score || x.b.i - y.b.i);
    return { list, corrected };
  };

  /* ---------- toast ---------- */
  const toastEl = $(".toast"); let toastT;
  const toast = (html, ms = 3600) => {
    if (!toastEl) return;
    toastEl.innerHTML = html; toastEl.hidden = false;
    requestAnimationFrame(() => toastEl.classList.add("on"));
    clearTimeout(toastT);
    toastT = setTimeout(() => { toastEl.classList.remove("on"); setTimeout(() => { toastEl.hidden = true; }, 260); }, ms);
  };
  const copyText = async (text) => { try { await navigator.clipboard.writeText(text); return true; } catch (e) { const t = doc.createElement("textarea"); t.value = text; t.style.cssText = "position:fixed;opacity:0"; doc.body.append(t); t.select(); let ok = false; try { ok = doc.execCommand("copy"); } catch (e2) { /* no clipboard */ } t.remove(); return ok; } };

  /* ---------- header: menus, mobile panel, scroll state ---------- */
  const head = $(".site-head");
  if (head) {
    const menuBtn = $(".menu-btn", head); const searchBtn = $(".search-btn", head);
    const closeSubs = (except) => $$(".has-sub.open", head).forEach((li) => { if (li !== except) { li.classList.remove("open"); $(".sub-toggle", li).setAttribute("aria-expanded", "false"); } });
    const setMenu = (on) => { doc.body.classList.toggle("nav-open", on); menuBtn.setAttribute("aria-expanded", String(on)); if (!on) closeSubs(); };
    menuBtn?.addEventListener("click", () => { setSearch(false); setMenu(!doc.body.classList.contains("nav-open")); });
    const setSearch = (on) => { head.classList.toggle("search-open", on); searchBtn?.setAttribute("aria-expanded", String(on)); if (on) { setMenu(false); $("#qs-input")?.focus(); } };
    searchBtn?.addEventListener("click", () => setSearch(!head.classList.contains("search-open")));
    $$(".sub-toggle", head).forEach((btn) => btn.addEventListener("click", () => {
      const li = btn.closest(".has-sub"); const on = !li.classList.contains("open");
      closeSubs(li); li.classList.toggle("open", on); btn.setAttribute("aria-expanded", String(on));
    }));
    doc.addEventListener("click", (e) => { if (!e.target.closest(".has-sub")) closeSubs(); if (!e.target.closest(".site-head")) { setMenu(false); } });
    doc.addEventListener("keydown", (e) => { if (e.key === "Escape") { closeSubs(); setMenu(false); } });
    const onScroll = () => head.classList.toggle("scrolled", scrollY > 8);
    addEventListener("scroll", onScroll, { passive: true }); onScroll();
  }

  /* ---------- header search with suggestions ---------- */
  const qs = $(".qs");
  if (qs) {
    const input = $("#qs-input"); const panel = $("#qs-panel"); let rows = []; let active = -1; let seq = 0;
    const close = () => { panel.hidden = true; input.setAttribute("aria-expanded", "false"); input.removeAttribute("aria-activedescendant"); active = -1; };
    const mark = () => { rows.forEach((r, i) => { r.classList.toggle("on", i === active); r.setAttribute("aria-selected", String(i === active)); }); if (active >= 0) input.setAttribute("aria-activedescendant", rows[active].id); else input.removeAttribute("aria-activedescendant"); };
    const update = async () => {
      const q = input.value.trim(); const my = ++seq;
      if (q.length < 2) { close(); return; }
      const data = await loadIndex(); if (my !== seq) return;
      const { list, corrected } = searchBooks(data, q);
      const toks = tokens(corrected || q);
      const ppl = data.people.filter((p) => toks.every((t) => starts(p.f, t))).sort((a, b) => b.count - a.count).slice(0, 3);
      const subj = [...new Set(data.books.flatMap((b) => b.k))].filter((k) => toks.every((t) => starts(fold(k), t))).slice(0, 2);
      let html = "";
      if (corrected) html += `<p class="qs-note">Showing results for “${esc(corrected)}”</p>`;
      if (list.length) html += `<p class="qs-label">Books</p>` + list.slice(0, 5).map(({ b }) => `<a class="qs-row" role="option" href="${bookUrl(b.s)}"><span class="qs-thumb"${b.h ? ` style="--tone:#${b.h.slice(0, 6)}"` : ""}>${b.c ? `<img src="${esc(b.m || b.c)}" alt="" loading="lazy">` : ""}</span><span><strong>${esc(b.t)}</strong><em>${esc(b.a)}</em></span></a>`).join("");
      if (ppl.length) html += `<p class="qs-label">Authors</p>` + ppl.map((p) => `<a class="qs-row person" role="option" href="${BASE}authors/${p.slug}/"><span class="qs-thumb round">${p.photo ? `<img src="${BASE}${p.photo.replace(/^\//, "").replace("images/authors/", "images/authors/thumbs/")}" alt="" loading="lazy">` : `<b>${esc(p.sort[0] || "")}</b>`}</span><span><strong>${esc(p.name)}</strong><em>${plural(p.count, "title")}</em></span></a>`).join("");
      if (subj.length) html += `<p class="qs-label">Subjects</p>` + subj.map((k) => `<a class="qs-row plain" role="option" href="${BASE}books/?subject=${encodeURIComponent(k)}"><span><strong>${esc(k)}</strong></span></a>`).join("");
      html += list.length || ppl.length || subj.length
        ? `<a class="qs-all" role="option" href="${BASE}books/?q=${encodeURIComponent(corrected || q)}">See all ${plural(list.length, "result")} for “${esc(corrected || q)}”</a>`
        : `<p class="qs-none">Nothing matches “${esc(q)}”. Try an author’s last name or one word from the title.</p>`;
      panel.innerHTML = html; panel.hidden = false; input.setAttribute("aria-expanded", "true");
      rows = $$("a", panel); rows.forEach((r, i) => { r.id = `qs-r${i}`; }); active = -1; input.removeAttribute("aria-activedescendant");
    };
    input.addEventListener("focus", () => { loadIndex(); if (input.value.trim().length > 1) update(); });
    input.addEventListener("input", update);
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown" || e.key === "ArrowUp") { if (panel.hidden || !rows.length) return; e.preventDefault(); active = (active + (e.key === "ArrowDown" ? 1 : -1) + rows.length + (active < 0 && e.key === "ArrowUp" ? 1 : 0)) % rows.length; mark(); rows[active].scrollIntoView({ block: "nearest" }); }
      else if (e.key === "Enter" && active >= 0 && rows[active]) { e.preventDefault(); location.href = rows[active].href; }
      else if (e.key === "Escape") { close(); input.blur(); }
    });
    doc.addEventListener("click", (e) => { if (!e.target.closest(".qs")) close(); });
    doc.addEventListener("keydown", (e) => {
      if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey) return;
      const t = e.target; if (/^(input|textarea|select)$/i.test(t.tagName) || t.isContentEditable) return;
      e.preventDefault(); head?.classList.add("search-open"); input.focus(); input.select();
    });
  }

  /* ---------- cards built in the browser (catalog, list, recently viewed) ---------- */
  const NEW_MS = 120 * 864e5;
  const tagFor = (b) => (b.x === "f" ? `<span class="tag soon">Forthcoming</span>` : b.w ? `<span class="tag award">Award winner</span>` : b.x === "r" ? `<span class="tag free">Free</span>` : Date.now() - Date.parse(`${b.d}T12:00:00Z`) < NEW_MS ? `<span class="tag new">New</span>` : "");
  const coverHtml = (b, small) => {
    const tone = b.h ? ` style="--tone:#${b.h.slice(0, 6)}"` : "";
    const h = b.r ? Math.round(400 / b.r) : 600;
    const img = b.c ? `<img src="${esc((small && b.m) || b.c)}" alt="" width="400" height="${h}" loading="lazy" decoding="async" onerror="this.closest('.cover').classList.add('none');this.remove()">` : "";
    return `<span class="cover${b.c ? "" : " none"}"${tone}>${img}<span class="nocover" aria-hidden="true">${esc(b.t)}</span></span>`;
  };
  const clip = (s, n) => { s = String(s || ""); if (s.length <= n) return s; const c = s.slice(0, n); return `${c.slice(0, c.lastIndexOf(" "))}…`; };
  const cardHtml = (b) => `<a class="book" href="${bookUrl(b.s)}" data-slug="${b.s}">${coverHtml(b)}${tagFor(b)}<h3>${esc(b.t)}</h3>${b.u ? `<p class="sub">${esc(clip(b.u, 70))}</p>` : ""}${b.a ? `<p class="by">${esc(b.a)}${b.n ? `, ${esc(b.n)}` : ""}</p>` : ""}</a>`;
  const FMT = { p: "Paperback", h: "Hardcover", e: "eBook", a: "Audiobook", f: "Free to read" };
  const rowHtml = (b) => `<a class="row" href="${bookUrl(b.s)}" data-slug="${b.s}">${coverHtml(b, true)}<span class="row-text"><strong>${esc(b.t)}</strong>${b.u ? `<em>${esc(b.u)}</em>` : ""}${b.a ? `<span class="by">${esc(b.a)}${b.n ? `, ${esc(b.n)}` : ""}</span>` : ""}${b.b ? `<span class="blurb">${esc(b.b)}…</span>` : ""}<span class="meta">${tagFor(b)}<span>${esc(b.k.join(" · "))}</span>${b.f ? `<span>${[...b.f].map((c) => FMT[c]).join(", ")}</span>` : ""}</span></span></a>`;

  /* ---------- the catalog ---------- */
  const cat = $("[data-catalog]");
  if (cat) {
    const PAGE = 48;
    const results = $("#results"); const countEl = $("#count"); const qInput = $("#q"); const clearQ = $(".clear-q", cat); const sortSel = $("#sort");
    const moreBtn = $("[data-more]", cat); const chips = $("[data-chips]", cat); const filtersBtn = $(".filters-open", cat); const badge = $("[data-filter-count]", cat);
    const featured = JSON.parse(cat.dataset.featured || "[]");
    const FACETS = ["subject", "format", "lang", "more"];
    const state = { q: "", subject: new Set(), format: new Set(), lang: new Set(), more: new Set(), year: "", author: "", sort: "", shown: PAGE, view: store.get("er-view", "grid") };
    const LABEL = { format: FMT, lang: { en: "English", es: "Spanish", fr: "French", other: "Other languages" }, more: { award: "Award winners", soon: "Forthcoming", media: "With an author interview" } };
    const yearLabel = (y) => (y === "recent" ? "Last six months" : y === "early" ? "2019 and earlier" : y);
    let data = null; let current = [];

    const readUrl = () => {
      const p = new URLSearchParams(location.search);
      state.q = p.get("q") || "";
      state.subject = new Set((p.get("subject") || "").split("|").filter(Boolean));
      for (const f of ["format", "lang", "more"]) state[f] = new Set((p.get(f) || "").split(",").filter(Boolean));
      state.year = p.get("year") || ""; state.author = p.get("author") || ""; state.sort = p.get("sort") || "";
      state.shown = Math.max(PAGE, (history.state && history.state.shown) || PAGE);
    };
    const writeUrl = () => {
      const p = new URLSearchParams();
      if (state.q) p.set("q", state.q);
      if (state.subject.size) p.set("subject", [...state.subject].join("|"));
      for (const f of ["format", "lang", "more"]) if (state[f].size) p.set(f, [...state[f]].join(","));
      if (state.year) p.set("year", state.year);
      if (state.author) p.set("author", state.author);
      if (state.sort) p.set("sort", state.sort);
      const s = p.toString();
      history.replaceState({ shown: state.shown }, "", s ? `?${s}` : location.pathname);
    };
    const syncControls = () => {
      qInput.value = state.q; clearQ.hidden = !state.q;
      for (const f of FACETS) $$(`[data-facet="${f}"] input`, cat).forEach((i) => { i.checked = state[f].has(i.value); });
      $('[data-facet="year"] select', cat).value = state.year;
      const relOpt = $('option[value="rel"]', sortSel); relOpt.hidden = !state.q;
      sortSel.value = state.sort || (state.q ? "rel" : "new");
      $$("[data-view]", cat).forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.view === state.view)));
      results.classList.toggle("as-list", state.view === "list");
    };
    const now = Date.now();
    const tests = {
      subject: (b, v) => b.k.includes(v),
      format: (b, v) => (b.f || "").includes(v),
      lang: (b, v) => (v === "other" ? b.l && b.l !== "es" && b.l !== "fr" : (b.l || "en") === v),
      more: (b, v) => (v === "award" ? !!b.w : v === "soon" ? b.x === "f" : !!b.v),
    };
    const yearOk = (b) => !state.year || (state.year === "recent" ? now - Date.parse(`${b.d}T12:00:00Z`) < 183 * 864e5 : state.year === "early" ? b.d < "2020" : b.d.startsWith(state.year));
    const passes = (b, skip) => {
      for (const f of FACETS) {
        if (f === skip || !state[f].size) continue;
        const vals = [...state[f]];
        if (f === "more" ? !vals.every((v) => tests.more(b, v)) : !vals.some((v) => tests[f](b, v))) return false;
      }
      if (skip !== "year" && !yearOk(b)) return false;
      if (state.author) { const i = data.people.findIndex((p) => p.slug === state.author); if (!(b.p || []).includes(i)) return false; }
      return true;
    };
    const titleKey = (b) => b._t.replace(/^(the|a|an) /, "");
    const authorKey = (b) => { const p = b.p && data.people[b.p[0]]; return p ? fold(p.sort) : b._a; };
    const apply = () => {
      const { list, corrected } = searchBooks(data, state.q);
      const base = list;
      const hits = base.filter(({ b }) => passes(b));
      const sort = state.sort || (state.q ? "rel" : "new");
      if (sort === "new") hits.sort((x, y) => x.b.i - y.b.i);
      else if (sort === "old") hits.sort((x, y) => y.b.i - x.b.i);
      else if (sort === "title") hits.sort((x, y) => titleKey(x.b).localeCompare(titleKey(y.b)));
      else if (sort === "author") hits.sort((x, y) => authorKey(x.b).localeCompare(authorKey(y.b)) || titleKey(x.b).localeCompare(titleKey(y.b)));
      else if (sort === "featured") { const rank = (b) => { const i = featured.indexOf(b.s); return i < 0 ? 1e6 + b.i : i; }; hits.sort((x, y) => rank(x.b) - rank(y.b)); }
      current = hits.map((h) => h.b);
      // counts beside each option: what you would get by adding it
      for (const f of FACETS) $$(`[data-facet="${f}"] label`, cat).forEach((lab) => {
        const inp = $("input", lab); const n = base.filter(({ b }) => passes(b, f === "more" ? null : f) && (f === "more" ? state.more.has(inp.value) || tests.more(b, inp.value) : tests[f](b, inp.value))).length;
        let small = $("small", lab); if (!small) { small = doc.createElement("small"); lab.append(small); }
        small.textContent = n; lab.classList.toggle("zero", !n && !inp.checked);
      });
      return corrected;
    };
    const render = (corrected) => {
      const rnd = $("[data-random]", cat); if (rnd) rnd.hidden = !!state.author; $$("[data-wheel-open]").forEach((w) => { w.hidden = !!state.author; });   // one author's list is short; random only makes sense across the catalog
      const total = data.books.length; const n = current.length; const fn = state.view === "list" ? rowHtml : cardHtml;
      results.innerHTML = n ? current.slice(0, state.shown).map(fn).join("") : `<div class="empty"><h2>No titles match.</h2><p>Try fewer filters, an author’s last name, or one word from the title.</p><button class="btn ghost small" type="button" data-reset>Clear search and filters</button></div>`;
      countEl.innerHTML = (n === total ? `${total} titles` : `${plural(n, "title")} of ${total}`) + (corrected ? ` <span class="did">No exact match for “${esc(state.q)}”. Showing results for “${esc(corrected)}”.</span>` : "");
      moreBtn.hidden = n <= state.shown; if (!moreBtn.hidden) moreBtn.textContent = `Show ${Math.min(PAGE, n - state.shown)} more`;
      const parts = [];
      const chip = (f, v, label) => parts.push(`<button type="button" class="chip" data-f="${f}" data-v="${esc(v)}"><span>${esc(label)}</span><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 7 10 10M17 7 7 17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"/></svg><span class="sr">Remove</span></button>`);
      state.subject.forEach((v) => chip("subject", v, v));
      for (const f of ["format", "lang", "more"]) state[f].forEach((v) => chip(f, v, LABEL[f][v] || v));
      if (state.year) chip("year", state.year, `Added: ${yearLabel(state.year)}`);
      if (state.author) { const p = data.people.find((x) => x.slug === state.author); chip("author", state.author, `Author: ${p ? p.name : state.author}`); }
      if (parts.length > 1) parts.push(`<button type="button" class="chip clear" data-reset>Clear all</button>`);
      chips.innerHTML = parts.join(""); chips.hidden = !parts.length;
      const active = parts.length - (parts.length > 1 ? 1 : 0);
      badge.hidden = !active; badge.textContent = active;
    };
    const refresh = (resetShown) => { if (!data) return; if (resetShown) state.shown = PAGE; syncControls(); const c = apply(); render(c); writeUrl(); };
    const reset = () => { state.q = ""; for (const f of FACETS) state[f].clear(); state.year = ""; state.author = ""; state.sort = ""; refresh(true); };

    let typing;
    qInput.addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => { state.q = qInput.value.trim(); if (state.sort === "rel" && !state.q) state.sort = ""; refresh(true); }, 120); });
    qInput.addEventListener("focus", loadIndex);
    clearQ.addEventListener("click", () => { state.q = ""; if (state.sort === "rel") state.sort = ""; refresh(true); qInput.focus(); });
    cat.addEventListener("change", (e) => {
      const fs = e.target.closest("[data-facet]"); if (!fs) return;
      const f = fs.dataset.facet;
      if (f === "year") state.year = e.target.value; else if (e.target.checked) state[f].add(e.target.value); else state[f].delete(e.target.value);
      refresh(true);
    });
    sortSel.addEventListener("change", () => { state.sort = sortSel.value === (state.q ? "rel" : "new") ? "" : sortSel.value; refresh(true); });
    cat.addEventListener("click", (e) => {
      const t = e.target;
      const chipEl = t.closest(".chip[data-f]");
      if (chipEl) { const { f, v } = chipEl.dataset; if (f === "year" || f === "author") state[f] = ""; else state[f].delete(v); refresh(true); return; }
      if (t.closest("[data-reset]")) { reset(); return; }
      const v = t.closest("[data-view]");
      if (v) { state.view = v.dataset.view; store.set("er-view", state.view); refresh(false); return; }
      if (t.closest("[data-more]")) { const first = state.shown; state.shown += PAGE; refresh(false); results.children[first]?.focus?.(); return; }
      if (t.closest("[data-random]")) {
        e.preventDefault();
        const all = data ? data.books : [];
        let pool = current.length >= 5 ? current : all;   // a short filtered list (one author's books) would keep landing on the same title, so pick from the whole catalog
        let last = ""; try { last = sessionStorage.getItem("er-random-last") || ""; } catch (_) {}
        const ref = (document.referrer.match(/\/books\/([^/?#]+)\//) || [])[1] || "";
        const fresh = pool.filter((b) => b.s !== last && b.s !== ref);
        if (fresh.length) pool = fresh;
        if (pool.length) { const pick = pool[Math.floor(Math.random() * pool.length)].s; try { sessionStorage.setItem("er-random-last", pick); } catch (_) {} location.href = bookUrl(pick); }
        return;
      }
      if (t.closest(".filters-open")) { setDrawer(true); return; }
      if (t.closest(".filters-close")) { setDrawer(false); }
    });
    const setDrawer = (on) => { doc.body.classList.toggle("filters-on", on); filtersBtn.setAttribute("aria-expanded", String(on)); if (on) $(".filters-close", cat).focus(); else filtersBtn.focus({ preventScroll: true }); };
    doc.addEventListener("keydown", (e) => { if (e.key === "Escape" && doc.body.classList.contains("filters-on")) setDrawer(false); });
    doc.addEventListener("click", (e) => { if (doc.body.classList.contains("filters-on") && !e.target.closest(".filters") && !e.target.closest(".filters-open")) setDrawer(false); });
    addEventListener("popstate", () => { readUrl(); refresh(false); });

    readUrl(); syncControls();
    const idle = window.requestIdleCallback || ((f) => setTimeout(f, 60));
    const start = () => loadIndex().then((d) => { data = d; refresh(false); cat.classList.add("ready"); }).catch(() => { countEl.textContent = "Search could not load. The newest titles are below."; });
    // With a search or filter in the address, load at once. Otherwise the newest 48 are already on the page.
    if (location.search) start(); else idle(start);
  }

  /* ---------- rows of books that scroll sideways ---------- */
  // a strip that only scrolls on small screens joins the same standard
  $$(".col-strip").forEach((strip) => { const w = document.createElement("div"); w.className = "rail"; w.setAttribute("data-rail", ""); strip.before(w); w.append(strip); strip.setAttribute("data-rail-track", ""); });
  const arrow = (d) => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d < 0 ? "m14.5 5-7 7 7 7" : "m9.5 5 7 7-7 7"}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
  $$("[data-rail]").forEach((rail) => {
    const track = $(".rail-track", rail) || $("[data-rail-track]", rail); if (!track) return;
    const prev = $(".rail-nav.prev", rail), next = $(".rail-nav.next", rail);
    // under the row: where you are in it, and a way back and forward that covers nothing
    const foot = document.createElement("div"); foot.className = "rail-foot";
    foot.innerHTML = `<div class="rail-bar" aria-hidden="true"><i></i></div><button class="rail-step" type="button" style="--d:-1" aria-label="Scroll back">${arrow(-1)}</button><button class="rail-step" type="button" style="--d:1" aria-label="Scroll forward">${arrow(1)}</button>`;
    rail.append(foot);
    const thumb = $(".rail-bar i", foot), [back, fwd] = $$(".rail-step", foot);
    const sync = () => {
      const max = track.scrollWidth - track.clientWidth, x = track.scrollLeft, atStart = x < 8, atEnd = max < 8 || x > max - 8;
      if (prev) prev.hidden = atStart; if (next) next.hidden = atEnd; back.disabled = atStart; fwd.disabled = atEnd;
      rail.classList.toggle("at-start", atStart); rail.classList.toggle("at-end", atEnd); rail.classList.toggle("scrolls", max >= 8);
      thumb.style.setProperty("--w", (track.clientWidth / track.scrollWidth) * 100 + "%"); thumb.style.setProperty("--l", (x / track.scrollWidth) * 100 + "%");
    };
    // If a whole number of cards happens to fill the row, nothing says there are more. Narrow the cards a touch so a slice of the next one shows.
    const fit = () => {
      track.style.removeProperty("--rail-card");
      const kids = [...track.children].filter((k) => k.offsetWidth);
      if (kids.length < 2 || track.scrollWidth - track.clientWidth < 8) return;
      const cs = getComputedStyle(track), gap = parseFloat(cs.columnGap) || 0, w = track.clientWidth - (parseFloat(cs.paddingLeft) || 0), card = kids[0].offsetWidth;
      const whole = Math.floor((w + gap) / (card + gap)), slice = w - whole * (card + gap);
      const n = slice > card - 12 ? whole + 1 : slice < 24 ? whole : 0;
      if (n > 0) track.style.setProperty("--rail-card", Math.floor((w - n * gap - 34) / n) + "px");
    };
    const go = (dir) => track.scrollBy({ left: dir * Math.max(200, track.clientWidth * 0.85), behavior: smooth });
    if (prev) prev.addEventListener("click", () => go(-1)); if (next) next.addEventListener("click", () => go(1));
    back.addEventListener("click", () => go(-1)); fwd.addEventListener("click", () => go(1));
    let raf = 0; const refit = () => { cancelAnimationFrame(raf); raf = requestAnimationFrame(() => { fit(); sync(); }); };
    track.addEventListener("scroll", sync, { passive: true }); addEventListener("resize", refit); fit(); sync();
    $$("img", track).forEach((i) => i.addEventListener("load", sync, { once: true }));
  });

  /* ---------- lists that can be put in a different order ---------- */
  $$("[data-sortbar]").forEach((bar) => {
    const list = document.getElementById(bar.dataset.sortbar); if (!list) return; const items = [...list.children];
    bar.addEventListener("click", (e) => {
      const b = e.target.closest("button[data-sort]"); if (!b) return; const k = b.dataset.sort;
      $$("button[data-sort]", bar).forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      const sorted = items.slice().sort(k === "new" ? (x, y) => x.dataset.i - y.dataset.i : (x, y) => x.dataset[k].localeCompare(y.dataset[k]) || x.dataset.t.localeCompare(y.dataset.t));
      list.dataset.by = k; list.append(...sorted);
    });
  });
  $$("[data-showall]").forEach((b) => b.addEventListener("click", () => { const list = document.getElementById(b.dataset.showall); const open = list.classList.toggle("is-clipped") === false; b.setAttribute("aria-expanded", String(open)); b.textContent = open ? "Show fewer" : b.dataset.label; }));
  $$("[data-showall]").forEach((b) => { b.dataset.label = b.textContent; });

  /* ---------- the backlist shelf: peek at a cover, pull another shelf ---------- */
  const shelf = $("[data-backlist]");
  if (shelf) {
    const spines = $("[data-spines]", shelf);
    const hash = (s) => { let x = 0; for (const ch of s) x = (x * 31 + ch.charCodeAt(0)) >>> 0; return x; };
    const spineHtml = (b, i) => { const x = hash(b.s); const t = b.t; return `<a class="spine${b.h[6] === "d" ? " dark-ink" : ""}" role="listitem" href="${bookUrl(b.s)}" style="--tone:#${b.h.slice(0, 6)};--h:${Math.max(80 + (x % 21), 62 + b.t.length * 2)}%;--w:${30 + ((x >>> 5) % 17)}px;--i:${i}" data-c="${esc(b.m || b.c)}" data-a="${esc(b.a)}" title="${esc(b.t)}${b.a ? `, by ${esc(b.a)}` : ""}"><span>${esc(t)}</span></a>`; };
    $("[data-reshuffle]", shelf)?.addEventListener("click", async () => {
      const data = await loadIndex();
      const cutoff = new Date(Date.now() - 365 * 864e5).toISOString().slice(0, 10);
      const pool = data.books.filter((b) => b.h && (b.m || b.c) && !b.l && !b.x && b.t.length <= 20 && b.d < cutoff).map((b) => [Math.random(), b]).sort((a, b) => a[0] - b[0]).map((x) => x[1]);
      const n = spines.children.length || 36; const per = {}; const pick = [];
      for (const b of pool) { const k = b.k[0] || "x"; if ((per[k] || 0) >= Math.ceil(n / 7)) continue; per[k] = (per[k] || 0) + 1; pick.push(b); if (pick.length >= n) break; }
      const lum = (h) => { const v = parseInt(h.slice(0, 6), 16); return (0.299 * (v >> 16) + 0.587 * ((v >> 8) & 255) + 0.114 * (v & 255)) / 255; };
      for (const end of [0, pick.length - 1]) { if (pick.length > 2 && lum(pick[end].h) > 0.5) { const j = pick.findIndex((b, i) => i > 0 && i < pick.length - 1 && lum(b.h) < 0.4); if (j > 0) [pick[end], pick[j]] = [pick[j], pick[end]]; } }
      spines.classList.remove("swap"); spines.innerHTML = pick.map(spineHtml).join(""); void spines.offsetWidth; spines.classList.add("swap");
    });
    // hovering or focusing a spine shows its front cover
    const peek = doc.createElement("div"); peek.className = "spine-peek"; peek.hidden = true; peek.setAttribute("aria-hidden", "true"); shelf.append(peek);
    let cur = null; const touch = matchMedia("(hover: none)").matches;
    const show = (a) => {
      if (!a || !a.dataset.c) return;
      cur = a; const title = (a.getAttribute("title") || "").split(", by ")[0];
      peek.classList.toggle("touch", touch); if (touch) peek.removeAttribute("aria-hidden");
      peek.innerHTML = `<img src="${esc(a.dataset.c)}" alt=""><span><strong>${esc(title)}</strong>${a.dataset.a ? `<em>${esc(a.dataset.a)}</em>` : ""}${touch ? `<a href="${esc(a.getAttribute("href"))}">Open the book</a>` : ""}</span>`;
      peek.hidden = false;
      const r = a.getBoundingClientRect(); const host = shelf.getBoundingClientRect(); const w = peek.offsetWidth;
      const left = Math.max(0, Math.min(host.width - w, r.left - host.left + r.width / 2 - w / 2));
      peek.style.left = `${left}px`; peek.style.top = `${r.top - host.top}px`;
      peek.style.setProperty("--arrow", `${r.left - host.left + r.width / 2 - left}px`);
    };
    const hide = (a) => { if (!a || cur === a) { cur = null; peek.hidden = true; } };
    if (touch) {
      // On a touch screen the first tap shows the cover and a link; the second tap, or the link, opens the book.
      spines.addEventListener("click", (e) => { const a = e.target.closest(".spine"); if (!a || cur === a || !a.dataset.c) return; e.preventDefault(); show(a); });
      spines.addEventListener("scroll", () => hide(), { passive: true });
      doc.addEventListener("click", (e) => { if (cur && !e.target.closest(".spine, .spine-peek")) hide(); });
    } else {
      spines.addEventListener("mouseover", (e) => show(e.target.closest(".spine")));
      spines.addEventListener("mouseout", (e) => hide(e.target.closest(".spine")));
      spines.addEventListener("focusin", (e) => show(e.target.closest(".spine")));
      spines.addEventListener("focusout", (e) => hide(e.target.closest(".spine")));
    }
  }

  /* ---------- a turning row of covers, for series and small author collections ---------- */
  $$("[data-cflow]").forEach((el) => {
    const cards = $$(".cflow-card", el); const n = cards.length; if (!n) return;
    const cap = el.parentElement.querySelector("[data-cflow-cap]"); const dots = $$("button", el.parentElement.querySelector("[data-cflow-dots]") || el);
    let cur = 0;
    const rel = (k) => { let r = k - cur; if (n > 2) { if (r > n / 2) r -= n; if (r < -n / 2) r += n; } return r; };
    const draw = () => {
      const w = cards[0].offsetWidth || 240; const step = w * 0.62;
      cards.forEach((c, k) => {
        const r = rel(k); const a = Math.abs(r);
        const rot = r === 0 ? 0 : r < 0 ? 42 : -42; const sc = a === 0 ? 1 : a === 1 ? 0.82 : 0.66;
        c.style.transform = `translate(-50%, -50%) translateX(${r * step}px) translateZ(${-140 * a}px) rotateY(${rot}deg) scale(${sc})`;
        c.style.zIndex = String(10 - a); c.style.opacity = a > 2 ? "0" : "1"; c.style.pointerEvents = a > 2 ? "none" : "";
        c.classList.toggle("is-cur", r === 0); c.tabIndex = r === 0 ? 0 : -1; c.setAttribute("aria-hidden", String(r !== 0));
      });
      const c = cards[cur];
      if (cap) { $(".cflow-title", cap).textContent = c.dataset.title; $(".cflow-by", cap).textContent = [c.dataset.sub, c.dataset.by].filter(Boolean).join(" · "); $(".cflow-open", cap).href = c.href; }
      dots.forEach((d, i) => d.setAttribute("aria-current", String(i === cur)));
    };
    const go = (k) => { cur = ((k % n) + n) % n; draw(); };
    $(".cflow-nav.prev", el).addEventListener("click", () => go(cur - 1));
    $(".cflow-nav.next", el).addEventListener("click", () => go(cur + 1));
    dots.forEach((d, i) => d.addEventListener("click", () => go(i)));
    cards.forEach((c, k) => c.addEventListener("click", (e) => { if (k !== cur) { e.preventDefault(); go(k); } }));
    el.addEventListener("keydown", (e) => { if (e.key === "ArrowLeft") { e.preventDefault(); go(cur - 1); } else if (e.key === "ArrowRight") { e.preventDefault(); go(cur + 1); } });
    let x0 = null;
    el.addEventListener("pointerdown", (e) => { x0 = e.clientX; });
    el.addEventListener("pointerup", (e) => { if (x0 == null) return; const dx = e.clientX - x0; x0 = null; if (Math.abs(dx) > 40) { go(cur + (dx < 0 ? 1 : -1)); el.dataset.swiped = "1"; setTimeout(() => delete el.dataset.swiped, 50); } });
    el.addEventListener("click", (e) => { if (el.dataset.swiped) e.preventDefault(); }, true);
    addEventListener("resize", draw);
    el.classList.add("ready"); draw();
  });

  /* ---------- reading list ---------- */
  const List = {
    all: () => store.get("er-list", []),
    save(items) { store.set("er-list", items); List.badge(); },
    has: (slug) => List.all().some((x) => x.s === slug),
    add(item) { const items = List.all(); if (items.some((x) => x.s === item.s)) return false; items.push({ s: item.s, t: item.t, a: item.a || "", c: item.c || "", h: item.h || "", q: item.q || 1 }); List.save(items); return true; },
    remove(slug) { List.save(List.all().filter((x) => x.s !== slug)); },
    badge() { const n = List.all().length; $$("[data-list-count]").forEach((el) => { el.textContent = n; el.hidden = !n; }); },
  };
  List.badge();
  addEventListener("storage", (e) => { if (e.key === "er-list") List.badge(); });
  const listLink = `<a href="${BASE}list/">View your list</a>`;

  const page = $("[data-book]");
  let here = null;
  if (page) { try { here = JSON.parse(page.dataset.book); } catch (e) { here = null; } }
  $$("[data-save]").forEach((btn) => {
    if (!here) return;
    const label = $("[data-save-label]", btn);
    const sync = () => { const on = List.has(here.s); btn.setAttribute("aria-pressed", String(on)); label.textContent = on ? "Saved to my list" : "Save to my list"; };
    btn.addEventListener("click", () => { if (List.has(here.s)) { List.remove(here.s); toast("Removed from your list."); } else { List.add(here); toast(`Saved to your list. ${listLink}`); } sync(); });
    sync();
  });
  $$("[data-save-all]").forEach((btn) => btn.addEventListener("click", async () => {
    const slugs = JSON.parse(btn.dataset.saveAll || "[]"); const data = await loadIndex(); let n = 0;
    for (const s of slugs) { const b = data.bySlug[s]; if (b && List.add({ s: b.s, t: b.t, a: b.a, c: b.m || b.c, h: b.h ? `#${b.h.slice(0, 6)}` : "" })) n++; }
    toast(n ? `Added ${plural(n, "book")} to your list. ${listLink}` : `These are already on your list. ${listLink}`);
  }));

  /* ---------- the reading list page ---------- */
  const lp = $("[data-list-page]");
  if (lp) {
    const itemsEl = $("[data-list-items]", lp); const empty = $("[data-list-empty]", lp); const side = $("[data-list-side]", lp);
    const rates = JSON.parse(lp.dataset.rates || "[]");
    const rateFor = (n) => { for (const [label, price] of rates) { const m = label.match(/(\d+)(?:\D+(\d+))?/); if (!m) continue; if (/over/i.test(label)) { if (n > +m[1]) return price; continue; } const lo = +m[1]; const hi = m[2] ? +m[2] : lo; if (n >= lo && n <= hi) return price; } return "Ask En Route"; };
    const lines = (items) => items.map((x) => `${x.q} × ${x.t}${x.a ? `, ${x.a}` : ""}`).join("\n");
    const draw = () => {
      const items = List.all(); const copies = items.reduce((n, x) => n + (x.q || 1), 0);
      empty.hidden = !!items.length; side.hidden = !items.length; itemsEl.hidden = !items.length;
      itemsEl.innerHTML = items.map((x) => `<li data-s="${esc(x.s)}"><a class="saved-cover" href="${bookUrl(x.s)}" data-slug="${esc(x.s)}"${x.h ? ` style="--tone:${esc(x.h)}"` : ""}>${x.c ? `<img src="${esc(x.c)}" alt="" loading="lazy">` : ""}</a><div class="saved-text"><a href="${bookUrl(x.s)}"><strong>${esc(x.t)}</strong></a>${x.a ? `<span>${esc(x.a)}</span>` : ""}<a class="textlink" href="${bookUrl(x.s)}#buy">Formats and where to buy</a></div><div class="qty" role="group" aria-label="Copies of ${esc(x.t)}"><button type="button" data-q="-1" aria-label="One fewer">−</button><output>${x.q || 1}</output><button type="button" data-q="1" aria-label="One more">+</button></div><button class="remove" type="button" data-remove aria-label="Remove ${esc(x.t)}"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="m7 7 10 10M17 7 7 17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"/></svg></button></li>`).join("");
      $("[data-list-titles]", lp).textContent = items.length; $("[data-list-copies]", lp).textContent = copies; $("[data-list-ship]", lp).textContent = copies ? rateFor(copies) : "";
      const body = `Hello,\n\nI would like to order the following from En Route Books and Media:\n\n${lines(items)}\n\nShip to:\n\n\nOrganization (bookstore, parish, school, or other):\n\n\nThank you.`;
      $("[data-list-order]", lp).href = `mailto:${lp.dataset.email}?subject=${encodeURIComponent("Order from the En Route website")}&body=${encodeURIComponent(body)}`;
    };
    itemsEl.addEventListener("click", (e) => {
      const li = e.target.closest("li[data-s]"); if (!li) return; const items = List.all(); const it = items.find((x) => x.s === li.dataset.s); if (!it) return;
      const q = e.target.closest("[data-q]");
      if (q) { it.q = Math.max(1, Math.min(999, (it.q || 1) + +q.dataset.q)); List.save(items); draw(); return; }
      if (e.target.closest("[data-remove]")) { List.remove(it.s); draw(); toast(`Removed “${esc(it.t)}”. <button type="button" class="undo" data-undo>Undo</button>`, 6000); toastEl.querySelector("[data-undo]")?.addEventListener("click", () => { const now = List.all(); now.push(it); List.save(now); draw(); toast("Back on your list."); }); }
    });
    $("[data-list-copy]", lp).addEventListener("click", async () => toast((await copyText(lines(List.all()))) ? "List copied." : "Could not copy on this device."));
    $("[data-list-share]", lp).addEventListener("click", async () => {
      const url = `${location.origin}${BASE}list/?add=${List.all().map((x) => `${x.s}${x.q > 1 ? `.${x.q}` : ""}`).join(",")}`;
      if (navigator.share) { try { await navigator.share({ title: "A reading list from En Route Books and Media", url }); return; } catch (e) { /* dismissed */ } }
      toast((await copyText(url)) ? "Link to this list copied." : "Could not copy on this device.");
    });
    $("[data-list-clear]", lp).addEventListener("click", () => { const before = List.all(); List.save([]); draw(); toast(`List cleared. <button type="button" class="undo" data-undo>Undo</button>`, 6000); toastEl.querySelector("[data-undo]")?.addEventListener("click", () => { List.save(before); draw(); }); });
    const shared = new URLSearchParams(location.search).get("add");
    if (shared) loadIndex().then((data) => { let n = 0; for (const part of shared.split(",")) { const [s, q] = part.split("."); const b = data.bySlug[s]; if (b && List.add({ s: b.s, t: b.t, a: b.a, c: b.m || b.c, h: b.h ? `#${b.h.slice(0, 6)}` : "", q: Math.max(1, Math.min(999, +q || 1)) })) n++; } history.replaceState(null, "", location.pathname); draw(); if (n) toast(`Added ${plural(n, "book")} from a shared list.`); });
    draw();
  }

  /* ---------- book pages: recently viewed, share, the buy bar ---------- */
  if (here) {
    const seen = store.get("er-recent", []).filter((x) => x.s !== here.s);
    const wrap = $("[data-recent]"); const listEl = $("[data-recent-list]");
    if (wrap && seen.length) {
      listEl.innerHTML = seen.slice(0, 8).map((x) => `<a class="book" href="${bookUrl(x.s)}" data-slug="${esc(x.s)}"><span class="cover"${x.h ? ` style="--tone:${esc(x.h)}"` : ""}>${x.c ? `<img src="${esc(x.c)}" alt="" loading="lazy" width="400" height="600">` : ""}<span class="nocover" aria-hidden="true">${esc(x.t)}</span></span><h3>${esc(x.t)}</h3>${x.a ? `<p class="by">${esc(x.a)}</p>` : ""}</a>`).join("");
      wrap.hidden = false;
      $("[data-recent-clear]", wrap)?.addEventListener("click", () => { store.set("er-recent", []); wrap.hidden = true; });
    }
    store.set("er-recent", [here, ...seen].slice(0, 13));
    const bar = $("[data-buybar]"); const buy = $("#buy");
    if (bar && buy && "IntersectionObserver" in window) {
      new IntersectionObserver(([en]) => { const past = !en.isIntersecting && en.boundingClientRect.bottom < 80; bar.hidden = false; bar.classList.toggle("on", past); doc.body.classList.toggle("has-buybar", past); }, { rootMargin: "-80px 0px 0px 0px" }).observe(buy);
    }
  }
  $$("[data-share]").forEach((btn) => btn.addEventListener("click", async () => {
    const url = location.href.split("#")[0]; const title = doc.title;
    if (navigator.share) { try { await navigator.share({ title, url }); return; } catch (e) { /* dismissed */ } }
    toast((await copyText(url)) ? "Link copied." : "Copy the address from your browser to share this page.");
  }));

  /* ---------- long text: read more, show all ---------- */
  $$("[data-expand]").forEach((btn) => {
    const el = doc.getElementById(btn.dataset.expand); if (!el) return;
    if (el.scrollHeight <= el.clientHeight + 40) { el.classList.remove("clamp"); btn.hidden = true; return; }
    const more = btn.textContent;
    btn.addEventListener("click", () => {
      const open = el.classList.toggle("clamp") === false;
      btn.setAttribute("aria-expanded", String(open)); btn.textContent = open ? "Show less" : more;
      if (!open) el.scrollIntoView({ block: "nearest", behavior: smooth });
    });
  });
  $$("[data-reveal]").forEach((btn) => btn.addEventListener("click", () => {
    const sec = doc.getElementById(btn.dataset.reveal); if (!sec) return;
    const hidden = $$(btn.dataset.target || ".extra", sec).filter((x) => x.hidden);
    hidden.forEach((x) => { x.hidden = false; });
    hidden[0]?.querySelector("a, iframe, p")?.focus?.({ preventScroll: true });
    btn.remove();
  }));

  /* ---------- quick name filters (author directory, radio programs) ---------- */
  const nameFilter = (input, items, groups, emptyEl, extra) => {
    if (!input) return;
    input.addEventListener("input", () => {
      const toks = fold(input.value).split(" ").filter(Boolean); let any = false;
      items.forEach((el) => { const hay = el.dataset.f || (el.dataset.f = fold(el.dataset.n)); const on = toks.every((t) => starts(hay, t)); el.hidden = !on; any = any || on; });
      groups.forEach((g) => { g.hidden = !$$("[data-n]", g).some((x) => !x.hidden); });
      if (emptyEl) emptyEl.hidden = any;
      if (extra) extra.hidden = toks.length > 0;
    });
  };
  nameFilter($("#af"), $$(".authors a[data-n]"), $$(".az-group"), $("#directory .az-empty"), $(".az-bar .az"));
  nameFilter($("#pf"), $$("[data-showlist] li[data-n]"), [], $("#programs .az-empty"));

  /* ---------- contact form ---------- */
  const cf = $("[data-contact]");
  if (cf) {
    const p = new URLSearchParams(location.search); const topic = p.get("topic"); const book = p.get("book");
    if (topic && $(`option[value="${CSS.escape(topic)}"]`, cf.topic)) cf.topic.value = topic;
    if (book && !cf.message.value) {
      const fill = (t) => { cf.message.value = topic === "buy" ? `I would like to order “${t}”.\n\nNumber of copies: 1\nShip to:\n\n` : `I’m writing about “${t}”.\n\n`; };
      fill(book);
      loadIndex().then((d) => { const b = d.books.find((x) => x.s === book); if (b && cf.message.value.includes(`“${book}”`)) fill(b.t + (b.u ? `: ${b.u}` : "")); }).catch(() => {});
    }
    if (cf.dataset.mailto) cf.addEventListener("submit", (e) => {
      e.preventDefault();
      const label = cf.topic.selectedOptions[0].textContent;
      const body = `${cf.message.value.trim()}\n\n${cf.name.value.trim()}\n${cf.email.value.trim()}`;
      location.href = `mailto:${cf.dataset.mailto}?subject=${encodeURIComponent(`${label} (from the En Route website)`)}&body=${encodeURIComponent(body)}`;
    });
  }

  /* ---------- shipping rate lookup ---------- */
  const sc = $("[data-ship-calc]");
  if (sc) {
    const rates = JSON.parse(sc.dataset.rates || "[]"); const inp = $("input", sc); const out = $("[data-ship-out]", sc);
    const rows = $$("table.rates tbody tr");
    const calc = () => {
      const n = Math.max(1, Math.floor(+inp.value || 1)); let hit = -1;
      rates.forEach(([label], i) => { const m = label.match(/(\d+)(?:\D+(\d+))?/); if (!m) return; if (/over/i.test(label)) { if (n > +m[1]) hit = i; return; } const lo = +m[1]; const hi = m[2] ? +m[2] : lo; if (n >= lo && n <= hi) hit = i; });
      out.textContent = hit < 0 ? "" : rates[hit][1]; rows.forEach((r, i) => r.classList.toggle("on", i === hit));
    };
    inp.addEventListener("input", calc); calc();
  }

  /* ---------- for institutions: send an order from the page ---------- */
  const of = $("[data-order]");
  if (of) {
    const status = $("[data-order-status]", of); const box = of.elements.order; const row = $("[data-order-list]", of);
    const say = (t, bad) => { status.textContent = t; status.hidden = !t; status.classList.toggle("bad", !!bad); };
    const v = (k) => String((of.elements[k] && of.elements[k].value) || "").trim();
    const mailto = () => { const body = ["Order:", v("order"), "", "Ship to:", v("ship_to"), "", [v("name"), v("organization"), v("email"), v("phone")].filter(Boolean).join("\n")].join("\n"); return `mailto:${of.dataset.email}?subject=${encodeURIComponent("Order from the En Route website")}&body=${encodeURIComponent(body)}`; };
    // a saved list fills in the titles
    const saved = List.all();
    const addList = () => { const l = saved.map((x) => `${x.q || 1} × ${x.t}${x.a ? `, ${x.a}` : ""}`).join("\n"); box.value = box.value.trim() ? `${box.value.trim()}\n${l}` : l; box.dispatchEvent(new Event("input", { bubbles: true })); row.hidden = true; };
    if (saved.length) {
      $("[data-order-n]", row).textContent = plural(saved.length, "title"); row.hidden = false;
      $("[data-order-fill]", row).addEventListener("click", () => { addList(); box.focus(); });
      if (new URLSearchParams(location.search).get("from") === "list" && !box.value) addList();
    }
    of.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (of.dataset.mailto) { location.href = mailto(); return; }
      const btn = $('button[type="submit"]', of); const label = btn.textContent; btn.disabled = true; btn.textContent = "Sending"; say("");
      try {
        const r = await fetch(of.action, { method: "POST", body: new FormData(of), headers: { Accept: "application/json" } });
        const j = await r.json().catch(() => ({}));
        if (!r.ok || j.success === false) throw new Error(j.message || "not sent");
        of.classList.add("sent"); say(of.dataset.sent); status.scrollIntoView({ block: "center", behavior: smooth });
      } catch (err) {
        // the email stays as the way through when the form cannot send
        status.innerHTML = `The order could not be sent from this page. <a href="${esc(mailto())}">Open it in your email app</a>, or write to ${esc(of.dataset.email)}.`;
        status.hidden = false; status.classList.add("bad"); btn.disabled = false; btn.textContent = label;
      }
    });
  }

  /* ---------- not found: guess the book from the address ---------- */
  const guess = $("[data-guess]");
  if (guess) {
    const seg = fold(decodeURIComponent(location.pathname.replace(/\/+$/, "").split("/").pop() || "")).replace(/ /g, "");
    if (seg.length > 2) loadIndex().then((data) => {
      // an exact book address always counts; a partial one only when enough of it was typed to mean something
      const b = data.bySlug[seg] || (seg.length >= 6 && (data.books.find((x) => x.s.startsWith(seg) || (x.s.length >= 6 && seg.startsWith(x.s))) || data.books.find((x) => x._t.replace(/ /g, "").includes(seg))));
      if (b) { guess.innerHTML = `Did you mean the book <a class="textlink" href="${bookUrl(b.s)}">${esc(b.t)}</a>${b.a ? ` by ${esc(b.a)}` : ""}?`; guess.hidden = false; }
    }).catch(() => {});
  }

  /* ---------- home: the newest books, one at a time, on the colour of their own cover ---------- */
  const stage = $("[data-stage]");
  if (stage) {
    const picks = $$(".stage-pick", stage); const data = picks.map((p) => JSON.parse(p.dataset.pick));
    const img = $("[data-stage-img]", stage); const cover = $(".stage-cover", stage); const links = $$("[data-stage-link]", stage);
    const part = (k) => $(`[data-stage-${k}]`, stage);
    let cur = 0; let timer = null; let busy = false; let seen = true;
    const stop = () => { clearInterval(timer); timer = null; };
    const show = (i, byUser) => {
      i = (i + data.length) % data.length; if (byUser) stop();
      if (i === cur || busy) return; busy = true; const d = data[i];
      const pre = new Image(); if (d.r) pre.srcset = d.r; pre.src = d.i;
      stage.classList.add("swap");
      setTimeout(() => {
        img.srcset = d.r || ""; img.src = d.i; img.alt = d.f; img.width = d.w; img.height = d.h;
        links.forEach((a) => { a.href = bookUrl(d.s); }); cover.dataset.slug = d.s;
        part("title").textContent = d.t; const sub = part("sub"); if (sub) { sub.textContent = d.u; sub.hidden = !d.u; }
        part("by").textContent = d.a; const blurb = part("blurb"); if (blurb) blurb.textContent = d.d;
        stage.style.setProperty("--tone", d.c);
        picks.forEach((p, n) => { p.classList.toggle("on", n === i); if (n === i) p.setAttribute("aria-current", "true"); else p.removeAttribute("aria-current"); });
        cur = i; let ended = false;
        const done = () => { if (ended) return; ended = true; stage.classList.remove("swap"); busy = false; };
        if (img.complete) requestAnimationFrame(done); else img.addEventListener("load", done, { once: true });
        setTimeout(done, 900);
      }, reduced ? 0 : 280);
    };
    picks.forEach((p, i) => p.addEventListener("click", (e) => { if (e.metaKey || e.ctrlKey || e.shiftKey || i === cur) return; e.preventDefault(); show(i, true); }));
    stage.addEventListener("keydown", (e) => { if (e.key === "ArrowRight") show(cur + 1, true); if (e.key === "ArrowLeft") show(cur - 1, true); });
    let x0 = null;
    stage.addEventListener("touchstart", (e) => { x0 = e.touches[0].clientX; stop(); }, { passive: true });
    stage.addEventListener("touchend", (e) => { if (x0 == null) return; const dx = e.changedTouches[0].clientX - x0; x0 = null; if (Math.abs(dx) > 48 && !e.target.closest(".stage-picks")) show(cur + (dx < 0 ? 1 : -1), true); }, { passive: true });
    if (matchMedia("(hover: hover) and (pointer: fine)").matches && !reduced) {
      // the cover leans a little toward the pointer
      cover.addEventListener("pointermove", (e) => { const r = cover.getBoundingClientRect(); img.style.setProperty("--ry", `${((e.clientX - r.left) / r.width - 0.5) * 14}deg`); img.style.setProperty("--rx", `${(0.5 - (e.clientY - r.top) / r.height) * 10}deg`); });
      cover.addEventListener("pointerleave", () => { img.style.setProperty("--ry", "0deg"); img.style.setProperty("--rx", "0deg"); });
    }
    if (!reduced && data.length > 1) {
      if ("IntersectionObserver" in window) new IntersectionObserver((en) => { seen = en[0].isIntersecting; }, { threshold: 0.35 }).observe(stage);
      timer = setInterval(() => { if (doc.hidden || !seen || stage.matches(":hover") || stage.contains(doc.activeElement)) return; show(cur + 1); }, 4000);
    }
  }

  /* ---------- author directory: one letter at a time ---------- */
  const az = $("[data-az]");
  if (az) {
    const groups = $$(".az-group"); const letters = $$("a[data-letter]", az); const input = $("#af");
    let active = groups[0] ? groups[0].id : "*";
    const pick = (l) => { active = l; groups.forEach((g) => { g.hidden = l !== "*" && g.id !== l; }); letters.forEach((a) => { if (a.dataset.letter === l) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current"); }); };
    letters.forEach((a) => a.addEventListener("click", (e) => { e.preventDefault(); pick(a.dataset.letter); }));
    const h = location.hash.slice(1); pick(groups.some((g) => g.id === h) ? h : active);
    input?.addEventListener("input", () => { if (!input.value.trim()) pick(active); });
  }

  /* ---------- for authors: send a manuscript ---------- */
  const ms = $("[data-ms]");
  if (ms) {
    const drop = $("[data-drop]", ms); const input = $(".drop-input", ms); const fileRow = $("[data-drop-file]", ms); const nameEl = $("[data-drop-name]", ms); const status = $("[data-ms-status]", ms);
    const max = (+ms.dataset.max || 5) * 1048576;
    const say = (t, bad) => { status.textContent = t; status.hidden = !t; status.classList.toggle("bad", !!bad); };
    const size = (n) => (n > 1048576 ? `${(n / 1048576).toFixed(1)} MB` : `${Math.max(1, Math.round(n / 1024))} KB`);
    const clear = () => { if (!input) return; input.value = ""; fileRow.hidden = true; drop.classList.remove("has-file"); };
    const check = () => {
      if (!input) return true; // no upload box: the author attaches the file in their email app
      const f = input.files[0]; say("");
      if (!f) { fileRow.hidden = true; drop.classList.remove("has-file"); return true; }
      if (!/\.docx?$/i.test(f.name)) { clear(); say("That file is not a Word document. Please choose a .doc or .docx file.", true); return false; }
      if (f.size > max) { const big = size(f.size); clear(); say(`That file is ${big}, more than this form can carry. Please email it to ${ms.dataset.email} instead.`, true); return false; }
      nameEl.textContent = `${f.name} (${size(f.size)})`; fileRow.hidden = false; drop.classList.add("has-file"); return true;
    };
    if (input) {
      input.addEventListener("change", check);
      ["dragenter", "dragover"].forEach((ev) => drop.addEventListener(ev, () => drop.classList.add("over")));
      ["dragleave", "drop"].forEach((ev) => drop.addEventListener(ev, () => drop.classList.remove("over")));
      $("[data-drop-clear]", ms).addEventListener("click", () => { clear(); say(""); });
    }
    ms.addEventListener("submit", async (e) => {
      e.preventDefault(); if (!check()) return;
      const v = (n) => String((ms.elements[n] && ms.elements[n].value) || "").trim();
      if (ms.dataset.mailto) {
        const f = input && input.files[0];
        const body = [`Title: ${v("title")}`, `Kind of book: ${v("kind")}`, "", v("about"), "", `Sales plan: ${v("sales_plan")}`, `Editing: ${v("editing")}`, "", v("name"), v("email"), v("phone"), v("address"), "", f ? `Manuscript: ${f.name} (please attach it to this email)` : "Please attach the manuscript to this email."].join("\n");
        location.href = `mailto:${ms.dataset.mailto}?subject=${encodeURIComponent(`Manuscript submission: ${v("title")}`)}&body=${encodeURIComponent(body)}`;
        return;
      }
      const btn = $('button[type="submit"]', ms); const label = btn.textContent; btn.disabled = true; btn.textContent = "Sending";
      say("Sending your manuscript. Please keep this page open.");
      try {
        const r = await fetch(ms.action, { method: "POST", body: new FormData(ms), headers: { Accept: "application/json" } });
        const j = await r.json().catch(() => ({}));
        if (!r.ok || j.success === false) throw new Error(j.message || "not sent");
        ms.classList.add("sent"); say(ms.dataset.sent); status.scrollIntoView({ block: "center", behavior: smooth });
      } catch (err) {
        say(`The manuscript could not be sent from this page. Please email it to ${ms.dataset.email} instead.`, true); btn.disabled = false; btn.textContent = label;
      }
    });
  }

  /* ---------- the Divine Mercy Chaplet, bead by bead ---------- */
  const chap = $("[data-chaplet]");
  if (chap) {
    const steps = $$("[data-prayer-list] li", chap).map((li) => ({ bead: li.dataset.beadFor, name: li.dataset.name, times: +li.dataset.times, text: $("span", li).textContent, decade: +li.dataset.decade || 0, n: +li.dataset.n || 0 }));
    const beads = $$("[data-bead]", chap); const byId = Object.fromEntries(beads.map((b) => [b.dataset.bead, b]));
    const first = {}; steps.forEach((s, n) => { if (!(s.bead in first)) first[s.bead] = n; });
    const el = (k) => $(`[data-${k}]`, chap); const nameEl = el("prayer-name"); const textEl = el("prayer-text"); const countEl = el("prayer-count"); const timesEl = el("prayer-times");
    const prev = el("prev"); const next = el("next"); const reset = el("reset"); let i = -1;
    const render = () => {
      beads.forEach((b) => b.classList.remove("on", "done"));
      steps.forEach((s, n) => { if (n < i && byId[s.bead]) byId[s.bead].classList.add("done"); });
      if (i < 0) { nameEl.textContent = "Begin"; textEl.textContent = "Press Begin, or tap the cross."; countEl.textContent = ""; timesEl.hidden = true; next.textContent = "Begin"; prev.disabled = true; reset.hidden = true; return; }
      if (i >= steps.length) { nameEl.textContent = "Amen."; textEl.textContent = "You have prayed the chaplet."; countEl.textContent = ""; timesEl.hidden = true; next.textContent = "Pray again"; prev.disabled = false; reset.hidden = true; return; }
      const s = steps[i]; const b = byId[s.bead]; if (b) { b.classList.remove("done"); b.classList.add("on"); }
      nameEl.textContent = s.name; textEl.textContent = s.text;
      countEl.textContent = s.decade ? `Decade ${s.decade} of 5${s.n ? `, bead ${s.n} of 10` : ""}` : (i < 5 ? "Opening" : "Closing");
      timesEl.hidden = s.times < 2; timesEl.textContent = s.times > 1 ? "Three times" : "";
      next.textContent = i === steps.length - 1 ? "Finish" : "Next"; prev.disabled = false; reset.hidden = false;
      try { sessionStorage.setItem("er-chaplet", String(i)); } catch (err) { /* private mode */ }
    };
    const go = (n) => { i = Math.max(-1, Math.min(steps.length, n)); render(); if (navigator.vibrate && i >= 0 && i < steps.length) navigator.vibrate(8); };
    next.addEventListener("click", () => go(i >= steps.length ? 0 : i + 1));
    prev.addEventListener("click", () => go(i - 1));
    reset.addEventListener("click", () => { try { sessionStorage.removeItem("er-chaplet"); } catch (err) { /* private mode */ } go(-1); });
    beads.forEach((b) => b.addEventListener("click", () => go(first[b.dataset.bead] || 0)));
    doc.addEventListener("keydown", (e) => { if (e.target.closest("input, textarea, select, button, a")) return; if (e.key === "ArrowRight" || e.key === " ") { e.preventDefault(); go(i + 1); } if (e.key === "ArrowLeft") go(i - 1); });
    chap.classList.add("live");
    let saved = -1; try { saved = +(sessionStorage.getItem("er-chaplet") || -1); } catch (err) { /* private mode */ }
    if (saved > 0 && saved < steps.length) i = saved;
    render();
  }

  /* ---------- the cover travels between a card and its book page (where the browser supports it) ---------- */
  const clearVT = () => { $$("[data-vt]").forEach((el) => { el.style.viewTransitionName = ""; el.removeAttribute("data-vt"); }); root.classList.remove("vt-card"); };
  doc.addEventListener("click", (e) => {
    const a = e.target.closest && e.target.closest("a[data-slug]"); if (!a || e.defaultPrevented || e.metaKey || e.ctrlKey || e.shiftKey || e.button) return;
    const img = $("img", a); if (!img) return;
    clearVT(); img.style.viewTransitionName = "cover"; img.setAttribute("data-vt", ""); root.classList.add("vt-card");
  });
  addEventListener("pageshow", (e) => { if (e.persisted && !("onpagereveal" in window)) clearVT(); });
})();

// Mailing list: subscribe in place through Mailchimp's own sign-up address, without leaving the page.
// Without JavaScript the form still posts to Mailchimp's page as before.
document.querySelectorAll('form[action*="list-manage.com/subscribe/post"]').forEach((f) => {
  f.removeAttribute("target");
  f.addEventListener("submit", (e) => {
    const email = f.querySelector('input[name="EMAIL"]'); const msg = f.querySelector(".news-msg"); const btn = f.querySelector('[type="submit"]');
    if (!email || !msg || !email.value) return;
    e.preventDefault();
    const cb = "mc" + Date.now(); const s = document.createElement("script");
    const done = (text) => { msg.textContent = text; msg.hidden = false; btn.disabled = false; delete window[cb]; s.remove(); };
    window[cb] = (r) => {
      if (r && r.result === "success") { done(/confirm/i.test(r.msg || "") ? "Thank you. Please confirm with the email we just sent you." : "Thank you. You are on the list."); email.value = ""; }
      else if (/already subscribed/i.test((r && r.msg) || "")) done("You are already on the list. Thank you.");
      else done("That did not go through. Please check the address and try again.");
    };
    const q = new URLSearchParams(new FormData(f)); q.set("c", cb);
    s.src = f.action.replace("/subscribe/post?", "/subscribe/post-json?") + "&" + q.toString();
    s.onerror = () => done("That did not go through. Please try again in a moment.");
    btn.disabled = true; document.body.append(s);
  });
});

// "Back to top" goes to the very top of the page (the header stays pinned, so a plain anchor would not move far enough).
document.querySelectorAll('a[href="#top"]').forEach((a) => a.addEventListener("click", (e) => {
  e.preventDefault(); window.scrollTo({ top: 0, behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
  const skip = document.querySelector(".skip"); if (skip) skip.focus({ preventScroll: true });
}));

// Required fields: say what is missing next to the button, and mark each empty field,
// so a submit with blanks never looks like the page just jumped (phones show no browser bubble).
document.querySelectorAll("form.form").forEach((f) => {
  const btn = f.querySelector('[type="submit"]'); if (!btn) return;
  const note = document.createElement("p"); note.className = "form-status bad form-check"; note.setAttribute("role", "alert"); note.hidden = true;
  btn.before(note);
  const nameOf = (el) => { const l = el.closest("label"); const t = l ? [...l.childNodes].filter((n) => n.nodeType === 3).map((n) => n.textContent).join(" ").trim() : el.name; return t.toLowerCase(); };
  const list = (a) => (a.length < 2 ? a[0] : `${a.slice(0, -1).join(", ")} and ${a[a.length - 1]}`);
  let queued = false;
  const refresh = () => {
    queued = false;
    const bad = [...f.elements].filter((el) => el.willValidate && !el.validity.valid);
    if (!bad.length) { note.hidden = true; return; }
    const empty = bad.filter((el) => el.validity.valueMissing).map(nameOf);
    const wrong = bad.filter((el) => !el.validity.valueMissing).map(nameOf);
    const parts = [];
    if (empty.length) parts.push(`Please fill in ${list(empty)}.`);
    if (wrong.length) parts.push(`Please check ${list(wrong)}.`);
    note.textContent = parts.join(" "); note.hidden = false;
  };
  f.addEventListener("invalid", (e) => {
    e.target.classList.add("is-invalid"); e.target.setAttribute("aria-invalid", "true");
    if (!queued) { queued = true; setTimeout(refresh, 0); }
  }, true);
  const clear = (e) => { const el = e.target; if (el.classList && el.classList.contains("is-invalid") && el.validity.valid) { el.classList.remove("is-invalid"); el.removeAttribute("aria-invalid"); } if (!note.hidden) refresh(); };
  f.addEventListener("input", clear); f.addEventListener("change", clear);
});
