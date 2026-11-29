// The Book Wheel: a reading wheel after Agostino Ramelli (1588). Each shelf carries a real En Route title.
// Drag or swipe it, or press Spin; it slows and stops with one book at the reading desk.
(() => {
  const root = document.querySelector("[data-book-wheel]");
  if (!root) return;
  const BASE = document.documentElement.dataset.base || "/";
  const stage = root.querySelector(".bw-stage");
  const disc = root.querySelector(".bw-disc");
  const card = root.querySelector(".bw-card");
  const live = root.querySelector(".bw-live");
  const spinBtn = root.querySelector("[data-spin]");
  const shelfSel = root.querySelector("[data-shelf]");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const N = 8, STEP = (2 * Math.PI) / N, DESK = Math.PI / 2; // the reading desk sits at the bottom of the wheel
  const esc = (s) => String(s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  let pool = [], all = [], rot = 0, vel = 0, dragging = false, snapping = null, last = 0, raf = 0, chosen = -1;
  const shelves = [];
  for (let i = 0; i < N; i++) {
    const el = document.createElement("div");
    el.className = "bw-shelf";
    el.innerHTML = `<span class="bw-book"><img alt="" decoding="async"></span><span class="bw-plank"></span>`;
    stage.appendChild(el);
    shelves.push({ el, img: el.querySelector("img"), book: null, prev: 0 });
  }

  const pick = () => pool[Math.floor(Math.random() * pool.length)];
  const fill = (s, b) => { s.book = b; s.img.src = b.m || b.c; s.el.dataset.slug = b.s; };
  const norm = (a) => ((a % (2 * Math.PI)) + 2 * Math.PI) % (2 * Math.PI);

  function layout() {
    const size = stage.clientWidth, R = size * 0.355, cx = size / 2, cy = size / 2;
    disc.style.transform = `rotate(${rot}rad)`;
    shelves.forEach((s, i) => {
      const a = rot + i * STEP;
      const x = cx + R * Math.cos(a), y = cy + R * Math.sin(a);
      s.el.style.transform = `translate(${x}px, ${y}px)`;
      // a shelf passing over the top of the wheel takes a new book, so a spin goes through more than eight
      const n = norm(a), wasTop = s.prev > Math.PI * 1.35 && s.prev < Math.PI * 1.5, isPast = n >= Math.PI * 1.5 && n < Math.PI * 1.65;
      if (Math.abs(vel) > 0.6 && pool.length > N && wasTop && isPast) fill(s, pick());
      s.prev = n;
    });
  }

  function nearestToDesk() {
    let best = 0, bd = 9;
    shelves.forEach((s, i) => { const d = Math.abs(Math.atan2(Math.sin(rot + i * STEP - DESK), Math.cos(rot + i * STEP - DESK))); if (d < bd) { bd = d; best = i; } });
    return best;
  }

  function show(i) {
    chosen = i;
    shelves.forEach((s, j) => s.el.classList.toggle("is-chosen", j === i));
    const b = shelves[i].book; if (!b) return;
    const href = `${BASE}books/${b.s}/`;
    card.innerHTML = `<a class="bw-cover" href="${href}"><img src="${esc(b.m || b.c)}" alt="" width="200" height="300"></a>
      <div class="bw-text"><p class="bw-title"><a href="${href}">${esc(b.t)}</a></p>${b.u ? `<p class="bw-sub">${esc(b.u)}</p>` : ""}
      <p class="bw-author">${esc(b.a)}</p>${b.b ? `<p class="bw-blurb">${esc(b.b.replace(/\s+\S*$/, ""))}…</p>` : ""}
      <p class="bw-actions"><a class="btn" href="${href}">Open this book</a></p></div>`;
    card.hidden = false;
    live.textContent = `${b.t}, by ${b.a}`;
  }

  function settle() {
    const i = nearestToDesk();
    const off = Math.atan2(Math.sin(rot + i * STEP - DESK), Math.cos(rot + i * STEP - DESK));
    snapping = { from: rot, to: rot - off, t: 0, i };
  }

  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000 || 0); last = now;
    if (!dragging) {
      if (snapping) {
        snapping.t = Math.min(1, snapping.t + dt / 0.45);
        const e = 1 - Math.pow(1 - snapping.t, 3);
        rot = snapping.from + (snapping.to - snapping.from) * e;
        if (snapping.t >= 1) { const i = snapping.i; snapping = null; vel = 0; layout(); show(i); raf = 0; spinBtn.disabled = false; return; }
      } else if (Math.abs(vel) > 0) {
        rot += vel * dt;
        vel *= Math.exp(-1.15 * dt);
        if (Math.abs(vel) < 0.35) settle();
      }
    }
    layout();
    raf = requestAnimationFrame(frame);
  }
  const run = () => { if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); } };

  function spin() {
    if (!pool.length) return;
    card.hidden = true; shelves.forEach((s) => s.el.classList.remove("is-chosen"));
    if (reduce) { const i = Math.floor(Math.random() * N); fill(shelves[i], pick()); rot = DESK - i * STEP; layout(); show(i); return; }
    snapping = null; spinBtn.disabled = true;
    vel = (Math.random() < 0.5 ? -1 : 1) * (7 + Math.random() * 5);
    run();
  }

  // dragging: the wheel follows the pointer around its centre
  const angleAt = (e) => { const r = stage.getBoundingClientRect(); return Math.atan2(e.clientY - (r.top + r.height / 2), e.clientX - (r.left + r.width / 2)); };
  let lastA = 0, lastT = 0;
  stage.addEventListener("pointerdown", (e) => {
    if (!pool.length || e.button > 0) return;
    dragging = true; snapping = null; vel = 0; lastA = angleAt(e); lastT = performance.now();
    stage.setPointerCapture(e.pointerId); stage.classList.add("is-dragging"); card.hidden = true;
    shelves.forEach((s) => s.el.classList.remove("is-chosen")); run();
  });
  stage.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    const a = angleAt(e), now = performance.now();
    const d = Math.atan2(Math.sin(a - lastA), Math.cos(a - lastA));
    rot += d; const dt = Math.max(0.008, (now - lastT) / 1000);
    vel = vel * 0.6 + (d / dt) * 0.4; lastA = a; lastT = now;
  });
  const release = () => {
    if (!dragging) return; dragging = false; stage.classList.remove("is-dragging");
    vel = Math.max(-16, Math.min(16, vel));
    if (reduce || Math.abs(vel) < 0.35) settle();
    run();
  };
  stage.addEventListener("pointerup", release);
  stage.addEventListener("pointercancel", release);
  stage.addEventListener("click", (e) => { const sh = e.target.closest(".bw-shelf"); if (sh && sh.classList.contains("is-chosen")) location.href = `${BASE}books/${sh.dataset.slug}/`; });
  stage.addEventListener("keydown", (e) => {
    if (!pool.length) return;
    if (e.key === "ArrowLeft" || e.key === "ArrowRight") {
      e.preventDefault(); card.hidden = true;
      const i = (nearestToDesk() + (e.key === "ArrowRight" ? 1 : -1) + N) % N;
      const off = Math.atan2(Math.sin(rot + i * STEP - DESK), Math.cos(rot + i * STEP - DESK));
      if (reduce) { rot -= off; layout(); show(i); } else { snapping = { from: rot, to: rot - off, t: 0, i }; run(); }
    } else if (e.key === "Enter" && chosen >= 0) { location.href = `${BASE}books/${shelves[chosen].book.s}/`; }
    else if (e.key === " ") { e.preventDefault(); spin(); }
  });
  spinBtn.addEventListener("click", spin);
  addEventListener("resize", layout);

  function setPool() {
    const k = shelfSel ? shelfSel.value : "";
    pool = all.filter((b) => (!k || (k === "_new" ? b.d >= recent : (b.k || []).includes(k))));
    if (pool.length < N) pool = all;
    shelves.forEach((s) => fill(s, pick()));
    rot = DESK; layout(); show(0);
  }
  let recent = "";
  fetch(`${BASE}search.json`).then((r) => r.json()).then((d) => {
    all = d.books.filter((b) => b.c || b.m);
    const dates = all.map((b) => b.d || "").sort().reverse(); recent = dates[Math.min(40, dates.length - 1)] || "";
    if (shelfSel) {
      const count = {}; all.forEach((b) => (b.k || []).forEach((k) => (count[k] = (count[k] || 0) + 1)));
      Object.keys(count).filter((k) => count[k] >= 12).sort().forEach((k) => shelfSel.insertAdjacentHTML("beforeend", `<option value="${esc(k)}">${esc(k)}</option>`));
      shelfSel.addEventListener("change", setPool);
    }
    root.classList.add("is-ready"); spinBtn.disabled = false; setPool();
  }).catch(() => { live.textContent = "The wheel could not load its books."; });
})();
