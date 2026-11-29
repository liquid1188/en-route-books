// The Book Wheel: a reading wheel drawn after the engraving of Nicolas Grollier de Servière's wheel (Lyon, 1719),
// itself an improvement on Agostino Ramelli's (Paris, 1588). One great wooden wheel on a stand, seen from the side,
// with the shelves between its two faces. The shelves stay level as they go round.
// Drag or swipe up and down and the wheel turns through the whole catalog, one book after another: a book that
// goes over the top or under the bottom passes behind the wheel and the next one in line comes round in its place.
// Spin sends the wheel to a random place in the catalog.
(() => {
  const BASE = document.documentElement.dataset.base || "/";
  let dataP = null;
  const getData = () => (dataP ||= fetch(`${BASE}search.json`).then((r) => r.json()));
  const init = (root) => {
  if (root.dataset.ready) return; root.dataset.ready = "1";
  const scene = root.querySelector(".bw-scene");
  const rig = root.querySelector(".bw-rig");
  const card = root.querySelector(".bw-card");
  const live = root.querySelector(".bw-live");
  const hint = root.querySelector("[data-hint]");
  const spinBtn = root.querySelector("[data-spin]");
  const shelfSel = root.querySelector("[data-shelf]");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const N = 8, TWO = 2 * Math.PI, STEP = TWO / N, HIDE = -0.3;
  const esc = (s) => String(s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
  const mod = (n, m) => ((n % m) + m) % m;

  // seq is the catalog in the order the wheel goes through it; base moves when the wheel is spun
  let seq = [], all = [], rot = 0, vel = 0, dragging = false, snapping = null, last = 0, raf = 0, chosen = -1, R = 200, base = 0;

  // the thickness of the two faces: thin slices that show as a lit edge
  for (const side of ["near", "far"]) for (let k = 1; k <= 5; k++) {
    const e = document.createElement("div"); e.className = `bw-disc edge ${side}`; e.style.setProperty("--k", (side === "near" ? (k - 1) / 5 : k / 5).toFixed(2)); e.style.setProperty("--n", k); rig.appendChild(e);
  }
  const shelves = [];
  for (let i = 0; i < N; i++) {
    const el = document.createElement("div");
    el.className = "bw-shelf";
    el.innerHTML = `<div class="bw-plank-top"></div><div class="bw-plank-front"></div>
      <div class="bw-lectern"><div class="bw-cover"><img alt="" decoding="async" draggable="false"></div><div class="bw-lip"></div></div>`;
    rig.appendChild(el);
    const img = el.querySelector("img");
    img.addEventListener("load", () => img.classList.add("is-in"));
    shelves.push({ el, img, cover: el.querySelector(".bw-cover"), book: null, turns: null, off: 0 });
  }

  const bookAt = (k) => seq[mod(k, seq.length)];
  function fill(s, b) {
    if (!b || s.book === b) return;
    s.book = b; s.el.dataset.slug = b.s; s.cover.dataset.t = b.t;
    s.img.classList.remove("is-in"); s.img.src = b.c || b.m;
    if (s.img.complete && s.img.naturalWidth) s.img.classList.add("is-in");
  }
  const norm = (a) => Math.atan2(Math.sin(a), Math.cos(a)); // -π..π, 0 = front

  function size() {
    const w = scene.clientWidth, h = scene.clientHeight;
    if (!w) return;
    R = h * 0.212;
    scene.style.setProperty("--R", R + "px");
    scene.style.setProperty("--W", w * 0.36 + "px");
    scene.style.setProperty("--cw", R * 0.45 + "px");
  }

  function layout() {
    scene.style.setProperty("--spin", rot.toFixed(4) + "rad");
    shelves.forEach((s, j) => {
      const raw = rot + j * STEP, a = norm(raw), c = Math.cos(a);
      // each time a shelf passes behind the wheel it takes the next book in that direction
      const turns = Math.floor((raw + Math.PI) / TWO);
      if (turns !== s.turns) {
        if (s.turns !== null) s.off = base;
        s.turns = turns;
        if (seq.length) fill(s, bookAt(s.off - j + N * turns));
      }
      // painted back to front by hand: the further round the back a shelf is, the earlier it is drawn
      const st = s.el.style;
      st.setProperty("--y", (-R * Math.sin(a)).toFixed(2) + "px"); st.setProperty("--z", (R * c).toFixed(2) + "px");
      st.zIndex = 20 + Math.round((c + 1) * 50);
      st.visibility = c < HIDE ? "hidden" : "visible";
      st.setProperty("--lum", (0.5 + 0.5 * ((c + 1) / 2) ** 0.8).toFixed(3));
    });
  }

  const nearest = () => { let best = 0, bd = 9; shelves.forEach((s, i) => { const d = Math.abs(norm(rot + i * STEP)); if (d < bd) { bd = d; best = i; } }); return best; };

  function show(i) {
    chosen = i;
    shelves.forEach((s, j) => s.el.classList.toggle("is-chosen", j === i));
    const b = shelves[i].book; if (!b) return;
    const href = `${BASE}books/${b.s}/`;
    card.innerHTML = `<a class="bw-card-cover" href="${href}"><img src="${esc(b.m || b.c)}" alt="" width="200" height="300"></a>
      <div class="bw-text"><p class="bw-title"><a href="${href}">${esc(b.t)}</a></p>${b.u ? `<p class="bw-sub">${esc(b.u)}</p>` : ""}
      <p class="bw-author">${esc(b.a)}</p>${b.b ? `<p class="bw-blurb">${esc(b.b.replace(/\s+\S*$/, ""))}…</p>` : ""}
      <p class="bw-actions"><a class="btn" href="${href}">Open this book</a></p></div>`;
    card.hidden = false;
    live.textContent = `${b.t}, by ${b.a}`;
  }

  const snapTo = (to) => { snapping = { from: rot, to, t: 0 }; };
  const settle = () => snapTo(Math.round(rot / STEP) * STEP);

  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000 || 0); last = now;
    if (!dragging) {
      if (snapping) {
        snapping.t = Math.min(1, snapping.t + dt / 0.5);
        const e = 1 - Math.pow(1 - snapping.t, 3);
        rot = snapping.from + (snapping.to - snapping.from) * e;
        if (snapping.t >= 1) { snapping = null; vel = 0; layout(); show(nearest()); raf = 0; spinBtn.disabled = false; return; }
      } else if (vel) {
        rot += vel * dt;
        vel *= Math.exp(-1.05 * dt);
        if (Math.abs(vel) < 0.35) settle();
      }
    }
    layout();
    raf = requestAnimationFrame(frame);
  }
  const run = () => { if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); } };
  const clear = () => { card.hidden = true; shelves.forEach((s) => s.el.classList.remove("is-chosen")); };

  // a spin jumps to a random place in the catalog: the shelves behind the wheel take their new books at once,
  // the ones in view as they go behind
  function spin() {
    if (!seq.length) return;
    clear();
    base = Math.floor(Math.random() * seq.length);
    if (reduce) { shelves.forEach((s) => { s.off = base; s.turns = null; }); rot = Math.round(rot / STEP) * STEP; layout(); show(nearest()); return; }
    shelves.forEach((s, j) => { if (Math.cos(rot + j * STEP) < HIDE) { s.off = base; fill(s, bookAt(s.off - j + N * s.turns)); } });
    snapping = null; spinBtn.disabled = true;
    vel = (Math.random() < 0.5 ? -1 : 1) * (9.5 + Math.random() * 5);
    run();
  }

  // drag up and down: the front of the wheel follows the finger
  let lastY = 0, lastT = 0, moved = 0;
  scene.addEventListener("pointerdown", (e) => {
    if (!seq.length || e.button > 0) return;
    dragging = true; snapping = null; vel = 0; moved = 0; lastY = e.clientY; lastT = performance.now();
    scene.setPointerCapture(e.pointerId); scene.classList.add("is-dragging"); run();
  });
  scene.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    const now = performance.now(), dy = e.clientY - lastY, d = -dy / R;
    moved += Math.abs(dy); if (moved > 6) clear();
    rot += d; const dt = Math.max(0.008, (now - lastT) / 1000);
    vel = vel * 0.6 + (d / dt) * 0.4; lastY = e.clientY; lastT = now;
  });
  const release = () => {
    if (!dragging) return; dragging = false; scene.classList.remove("is-dragging");
    if (performance.now() - lastT > 90) vel = 0; // held still before letting go: no fling
    vel = Math.max(-16, Math.min(16, vel));
    if (reduce || Math.abs(vel) < 0.35 || moved <= 6) { vel = 0; settle(); }
    run();
  };
  scene.addEventListener("pointerup", release);
  scene.addEventListener("pointercancel", release);
  scene.addEventListener("click", (e) => { const sh = e.target.closest(".bw-shelf"); if (sh && sh.classList.contains("is-chosen") && moved <= 6) location.href = `${BASE}books/${sh.dataset.slug}/`; });
  scene.addEventListener("keydown", (e) => {
    if (!seq.length) return;
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault(); clear();
      const to = Math.round(rot / STEP) * STEP + (e.key === "ArrowDown" ? STEP : -STEP);
      if (reduce) { rot = to; layout(); show(nearest()); } else { snapTo(to); run(); }
    } else if (e.key === "Enter" && chosen >= 0) { location.href = `${BASE}books/${shelves[chosen].book.s}/`; }
    else if (e.key === " ") { e.preventDefault(); spin(); }
  });
  spinBtn.addEventListener("click", spin);
  addEventListener("resize", () => { size(); layout(); });

  const shuffle = (arr) => { const a = arr.slice(); for (let i = a.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [a[i], a[j]] = [a[j], a[i]]; } return a; };
  let recent = "";
  function setPool() {
    const k = shelfSel ? shelfSel.value : "";
    let pool = all.filter((b) => !k || (k === "_new" ? b.d >= recent : (b.k || []).includes(k)));
    if (pool.length < N) pool = all;
    // newest titles go round in date order; everything else in a fresh shuffle, each book once before any repeats
    seq = k === "_new" ? pool.slice().sort((x, y) => (y.d || "").localeCompare(x.d || "")) : shuffle(pool);
    base = 0; rot = 0; vel = 0; snapping = null;
    shelves.forEach((s) => { s.off = 0; s.turns = null; s.book = null; });
    if (hint) hint.textContent = `Drag or swipe to turn through ${seq.length === all.length ? "all " : ""}${seq.length.toLocaleString()} books, or give it a spin.`;
    layout(); show(nearest());
  }
  size(); layout();
  getData().then((d) => {
    all = d.books.filter((b) => b.c || b.m);
    const dates = all.map((b) => b.d || "").sort().reverse(); recent = dates[Math.min(40, dates.length - 1)] || "";
    if (shelfSel) {
      const count = {}; all.forEach((b) => (b.k || []).forEach((k) => (count[k] = (count[k] || 0) + 1)));
      Object.keys(count).filter((k) => count[k] >= 12).sort().forEach((k) => shelfSel.insertAdjacentHTML("beforeend", `<option value="${esc(k)}">${esc(k)}</option>`));
      shelfSel.addEventListener("change", setPool);
    }
    root.classList.add("is-ready"); spinBtn.disabled = false; setPool();
  }).catch(() => { live.textContent = "The wheel could not load its books."; });
  root.bwResize = () => { size(); layout(); };
  };
  // each wheel starts when it first comes into view (a dialog's wheel when the dialog opens)
  const io = "IntersectionObserver" in window ? new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { init(e.target); e.target.bwResize && e.target.bwResize(); } })) : null;
  document.querySelectorAll("[data-book-wheel]").forEach((r) => (io ? io.observe(r) : init(r)));
  // the Books page: the wheel button opens the wheel in a dialog
  document.querySelectorAll("[data-wheel-open]").forEach((btn) => {
    const dlg = document.getElementById(btn.getAttribute("aria-controls"));
    if (!dlg || !dlg.showModal) return;
    btn.addEventListener("click", (e) => { e.preventDefault(); dlg.showModal(); const w = dlg.querySelector("[data-book-wheel]"); init(w); requestAnimationFrame(() => w.bwResize && w.bwResize()); });
    dlg.addEventListener("click", (e) => { if (e.target === dlg || e.target.closest("[data-wheel-close]")) dlg.close(); });
  });
})();
