// The Book Wheel: a reading wheel after Agostino Ramelli (1588), drawn as a walnut drum seen from the front.
// Eight shelves turn on a horizontal axle and stay level as they go round, as Ramelli's gearing kept them.
// Drag or swipe up and down, or press Spin; the wheel slows and stops with one book at the front, at reading height.
(() => {
  const BASE = document.documentElement.dataset.base || "/";
  let dataP = null;
  const getData = () => (dataP ||= fetch(`${BASE}search.json`).then((r) => r.json()));
  const init = (root) => {
  if (root.dataset.ready) return; root.dataset.ready = "1";
  const scene = root.querySelector(".bw-scene");
  const rig = root.querySelector(".bw-rig");
  const discs = root.querySelectorAll(".bw-disc");
  const card = root.querySelector(".bw-card");
  const live = root.querySelector(".bw-live");
  const spinBtn = root.querySelector("[data-spin]");
  const shelfSel = root.querySelector("[data-shelf]");
  const reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const N = 8, STEP = (2 * Math.PI) / N;
  const esc = (s) => String(s || "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  let pool = [], all = [], rot = 0, vel = 0, dragging = false, snapping = null, last = 0, raf = 0, chosen = -1, R = 200;
  const shelves = [];
  for (let i = 0; i < N; i++) {
    const el = document.createElement("div");
    el.className = "bw-shelf";
    el.innerHTML = `<div class="bw-plank-top"></div><div class="bw-plank-front"></div>
      <div class="bw-lectern"><div class="bw-cover"><img alt="" decoding="async" draggable="false"></div><div class="bw-lip"></div></div>`;
    rig.appendChild(el);
    shelves.push({ el, img: el.querySelector("img"), book: null, prev: 0 });
  }

  const pick = () => pool[Math.floor(Math.random() * pool.length)];
  const fill = (s, b) => { s.book = b; s.img.src = b.c || b.m; s.el.dataset.slug = b.s; };
  const norm = (a) => Math.atan2(Math.sin(a), Math.cos(a)); // -π..π, 0 = front

  function size() {
    const w = scene.clientWidth, h = scene.clientHeight;
    R = h * 0.245;
    scene.style.setProperty("--R", R + "px");
    scene.style.setProperty("--W", w * 0.44 + "px");
    scene.style.setProperty("--cw", R * 0.42 + "px");
  }

  function layout() {
    discs.forEach((d) => (d.style.setProperty("--spin", rot + "rad")));
    shelves.forEach((s, i) => {
      const a = norm(rot + i * STEP);
      const y = -R * Math.sin(a), z = R * Math.cos(a);
      s.el.style.transform = `translate3d(0, ${y}px, ${z}px)`;
      const light = 0.42 + 0.58 * ((Math.cos(a) + 1) / 2);
      s.el.style.filter = `brightness(${light.toFixed(3)})`;
      // a shelf going over the back of the wheel takes a new book, so one spin goes through many titles
      if (Math.abs(vel) > 0.6 && pool.length > N && Math.abs(s.prev) < Math.PI * 0.9 && Math.abs(a) >= Math.PI * 0.9) fill(s, pick());
      s.prev = a;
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

  const settle = () => { const i = nearest(); snapping = { from: rot, to: rot - norm(rot + i * STEP), t: 0, i }; };

  function frame(now) {
    const dt = Math.min(0.05, (now - last) / 1000 || 0); last = now;
    if (!dragging) {
      if (snapping) {
        snapping.t = Math.min(1, snapping.t + dt / 0.5);
        const e = 1 - Math.pow(1 - snapping.t, 3);
        rot = snapping.from + (snapping.to - snapping.from) * e;
        if (snapping.t >= 1) { const i = snapping.i; snapping = null; vel = 0; layout(); show(i); raf = 0; spinBtn.disabled = false; return; }
      } else if (vel) {
        rot += vel * dt;
        vel *= Math.exp(-1.1 * dt);
        if (Math.abs(vel) < 0.35) settle();
      }
    }
    layout();
    raf = requestAnimationFrame(frame);
  }
  const run = () => { if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); } };
  const clear = () => { card.hidden = true; shelves.forEach((s) => s.el.classList.remove("is-chosen")); };

  function spin() {
    if (!pool.length) return;
    clear();
    if (reduce) { const i = Math.floor(Math.random() * N); fill(shelves[i], pick()); rot = -i * STEP; layout(); show(i); return; }
    snapping = null; spinBtn.disabled = true;
    vel = (Math.random() < 0.5 ? -1 : 1) * (7 + Math.random() * 5);
    run();
  }

  // drag up and down: the front of the wheel follows the finger
  let lastY = 0, lastT = 0, moved = 0;
  scene.addEventListener("pointerdown", (e) => {
    if (!pool.length || e.button > 0) return;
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
    vel = Math.max(-16, Math.min(16, vel));
    if (reduce || Math.abs(vel) < 0.35 || moved <= 6) { vel = 0; settle(); }
    run();
  };
  scene.addEventListener("pointerup", release);
  scene.addEventListener("pointercancel", release);
  scene.addEventListener("click", (e) => { const sh = e.target.closest(".bw-shelf"); if (sh && sh.classList.contains("is-chosen") && moved <= 6) location.href = `${BASE}books/${sh.dataset.slug}/`; });
  scene.addEventListener("keydown", (e) => {
    if (!pool.length) return;
    if (e.key === "ArrowUp" || e.key === "ArrowDown") {
      e.preventDefault(); clear();
      const i = (nearest() + (e.key === "ArrowDown" ? 1 : -1) + N) % N;
      const off = norm(rot + i * STEP);
      if (reduce) { rot -= off; layout(); show(i); } else { snapping = { from: rot, to: rot - off, t: 0, i }; run(); }
    } else if (e.key === "Enter" && chosen >= 0) { location.href = `${BASE}books/${shelves[chosen].book.s}/`; }
    else if (e.key === " ") { e.preventDefault(); spin(); }
  });
  spinBtn.addEventListener("click", spin);
  addEventListener("resize", () => { size(); layout(); });

  let recent = "";
  function setPool() {
    const k = shelfSel ? shelfSel.value : "";
    pool = all.filter((b) => !k || (k === "_new" ? b.d >= recent : (b.k || []).includes(k)));
    if (pool.length < N) pool = all;
    shelves.forEach((s) => fill(s, pick()));
    rot = 0; layout(); show(0);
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
  // the Books page: "Spin the book wheel" opens the small wheel in a dialog
  document.querySelectorAll("[data-wheel-open]").forEach((btn) => {
    const dlg = document.getElementById(btn.getAttribute("aria-controls"));
    if (!dlg || !dlg.showModal) return;
    btn.addEventListener("click", (e) => { e.preventDefault(); dlg.showModal(); const w = dlg.querySelector("[data-book-wheel]"); init(w); requestAnimationFrame(() => w.bwResize && w.bwResize()); });
    dlg.addEventListener("click", (e) => { if (e.target === dlg || e.target.closest("[data-wheel-close]")) dlg.close(); });
  });
})();
