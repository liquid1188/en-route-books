import fs from "node:fs";
import crypto from "node:crypto";
import markdownIt from "markdown-it";
import { HtmlBasePlugin } from "@11ty/eleventy";
const mdlib = markdownIt({ html: true, typographer: true });
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const strip = (s) => String(s || "").replace(/<[^>]+>/g, " ").replace(/&nbsp;/g, " ").replace(/&amp;/g, "&").replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/\s+/g, " ").trim();

export default function (eleventyConfig) {
  eleventyConfig.addPlugin(HtmlBasePlugin);
  eleventyConfig.addPassthroughCopy({ "src/css": "css", "src/js": "js", "src/admin": "admin", "src/images": "images", "src/search.json": "search.json", "src/favicon.ico": "favicon.ico", "src/apple-touch-icon.png": "apple-touch-icon.png" });
  eleventyConfig.addGlobalData("buildId", () => Date.now().toString(36));
  // WordPress moves to its own address at launch (site.json "wpOrigin"). Files it serves, such as covers, photos and
  // free PDFs, are then linked there, wherever they appear on a page; book pages keep the main domain.
  eleventyConfig.addTransform("wpOrigin", function (content) {
    const wp = (process.env.WP_ORIGIN || JSON.parse(fs.readFileSync("src/_data/site.json", "utf8")).wpOrigin || "").replace(/\/$/, "");
    if (!wp || wp === "https://enroutebooksandmedia.com" || !(this.page.outputPath || "").match(/\.(html|json|xml)$/)) return content;
    return content.replace(/https?:\/\/(?:www\.)?enroutebooksandmedia\.com\/wp-content\//g, wp + "/wp-content/");
  });
  // search.json is copied as is rather than built, so the transform above never sees it. Rewrite it after the build.
  eleventyConfig.on("eleventy.after", ({ dir }) => {
    const wp = (process.env.WP_ORIGIN || JSON.parse(fs.readFileSync("src/_data/site.json", "utf8")).wpOrigin || "").replace(/\/$/, "");
    const file = `${dir.output}/search.json`;
    if (!wp || wp === "https://enroutebooksandmedia.com" || !fs.existsSync(file)) return;
    const t = fs.readFileSync(file, "utf8");
    fs.writeFileSync(file, t.replace(/https?:\/\/(?:www\.)?enroutebooksandmedia\.com\/wp-content\//g, wp + "/wp-content/"));
  });
  // An author photo keeps its address when the photo is replaced, and browsers hold pictures for four hours, so a new
  // photo looked unchanged to anyone who had seen the old one. Each photo address gets a short fingerprint of its file
  // (?v=...), which changes only when the picture does.
  const photoVer = new Map();
  const verOf = (p) => {
    if (!photoVer.has(p)) { let v = ""; try { v = crypto.createHash("sha1").update(fs.readFileSync("src" + p)).digest("hex").slice(0, 8); } catch {} photoVer.set(p, v); }
    return photoVer.get(p);
  };
  eleventyConfig.addTransform("photoVersion", function (content) {
    if (!(this.page.outputPath || "").endsWith(".html")) return content;
    return content.replace(/(\bsrc="[^"?#]*?(\/images\/authors\/[^"?#]+\.(?:jpe?g|png|webp)))"/g, (m, head, p) => { const v = verOf(p); return v ? `${head}?v=${v}"` : m; });
  });
  // search.json is copied as is, so its photo addresses get the same fingerprint after the build.
  eleventyConfig.on("eleventy.after", ({ dir }) => {
    const file = `${dir.output}/search.json`;
    if (!fs.existsSync(file)) return;
    const t = fs.readFileSync(file, "utf8");
    fs.writeFileSync(file, t.replace(/"(\/images\/authors\/[^"?#]+\.(?:jpe?g|png|webp))"/g, (m, p) => { const v = verOf(p); return v ? `"${p}?v=${v}"` : m; }));
  });
  eleventyConfig.addGlobalData("today", () => new Date().toISOString().slice(0, 10));

  eleventyConfig.addFilter("md", (t) => mdlib.render(t || ""));
  eleventyConfig.addFilter("mdi", (t) => mdlib.renderInline(t || ""));
  eleventyConfig.addFilter("year", (iso) => String(iso).slice(0, 4));
  eleventyConfig.addFilter("monthYear", (iso) => { const [y, m] = String(iso).split("-"); return `${MONTHS[+m - 1]} ${y}`; });
  eleventyConfig.addFilter("slugify2", (s) => String(s).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, ""));
  eleventyConfig.addFilter("strip", strip);
  const clipText = (s, n = 155) => { const t = strip(s); if (t.length <= n) return t; const c = t.slice(0, n); return c.slice(0, c.lastIndexOf(" ")).replace(/[\s,;:–—-]+$/, "") + "…"; };
  eleventyConfig.addFilter("clip", clipText);
  // pick books by slug, keeping the order of the slug list
  eleventyConfig.addFilter("pick", (slugs, bySlug) => (slugs || []).map((s) => bySlug[typeof s === "string" ? s : s.slug]).filter(Boolean));
  // hand-picked covers for a subject or shelf (featured.json subjectCovers), or nothing
  eleventyConfig.addFilter("byKey", (arr, key, val) => (val == null ? null : (arr || []).find((x) => x && x[key] === val) || null));
  eleventyConfig.addFilter("coversFor", (list, name, bySlug) => { const g = (list || []).find((x) => x.name === name); return g ? (g.books || []).map((k) => bySlug[k]).filter((b) => b && b.cover && b.cover.src) : []; });
  // A video's own title without the channel's stock opening ("WCAT TV presents . . .").
  eleventyConfig.addFilter("epTitle", (t) => String(t || "").replace(/^\s*WCAT TV(?:\s+presents)?\s*[.\s…-]*/i, "").replace(/^[\s.…:-]+/, "").trim());
  eleventyConfig.addFilter("limit", (arr, n) => (arr || []).slice(0, n));
  eleventyConfig.addFilter("inSubjects", (books, list) => books.filter((b) => b.subjects.some((s) => list.includes(s))));
  eleventyConfig.addFilter("without", (arr, slug) => (arr || []).filter((b) => b.slug !== slug));
  eleventyConfig.addFilter("hasCover", (arr) => (arr || []).filter((b) => b.cover && b.cover.src));
  eleventyConfig.addFilter("fill", (s, map) => String(s || "").replace(/\{(\w+)\}/g, (m, k) => (map && map[k] != null ? map[k] : m)));
  // "more than 800" from the live count, so About copy never falls behind the hourly catalog copy
  eleventyConfig.addFilter("approx", (n) => { const r = Math.floor(n / 100) * 100; return n > r ? `more than ${r}` : String(n); });
  eleventyConfig.addFilter("roundDown", (n, step = 10) => `${Math.floor(n / step) * step}+`);
  eleventyConfig.addFilter("jsonld", (o) => JSON.stringify(o).replace(/</g, "\\u003c"));
  eleventyConfig.addFilter("abs", (u, base) => (/^https?:/.test(u || "") ? u : (base || "") + (u || "")));
  eleventyConfig.addFilter("sum", (arr, key) => (arr || []).reduce((n, x) => n + (x[key] || 0), 0));
  eleventyConfig.addFilter("groupRoles", (list) => { const out = {}; for (const x of list || []) (out[x.role] ||= []).push(x.slug); return Object.entries(out).map(([role, slugs]) => ({ role, slugs })); });
  eleventyConfig.addFilter("isbn", (formats) => {
    // An Amazon /dp/ id made only of digits (or ending in X) is the ISBN-10 of that edition. Convert to ISBN-13 where the check digit is valid.
    const out = [];
    for (const f of formats || []) {
      let isbn = null;
      const m = /\/dp\/(\d{9}[\dX])(?:[/?]|$)/.exec(f.url) || /\/(?:gp\/product|product)\/(\d{9}[\dX])(?:[/?]|$)/.exec(f.url);
      const e = /[?&]ean=(97[89]\d{10})/.exec(f.url);
      if (e) isbn = e[1];
      else if (m) {
        const d = m[1]; let s = 0;
        for (let i = 0; i < 9; i++) s += (10 - i) * +d[i];
        s += d[9] === "X" ? 10 : +d[9];
        if (s % 11 === 0) { const core = "978" + d.slice(0, 9); let t = 0; for (let i = 0; i < 12; i++) t += +core[i] * (i % 2 ? 3 : 1); isbn = core + ((10 - (t % 10)) % 10); }
      }
      if (isbn && !out.some((x) => x.isbn === isbn)) out.push({ label: f.label, isbn });
    }
    return out;
  });
  // A shelf of backlist spines: a seeded shuffle spread across subjects, with a height and width for each spine.
  // Only short titles (20 letters or fewer) go on the shelf, so every spine shows its whole title, and longer titles get taller spines.
  eleventyConfig.addFilter("backlist", (books, n, seed) => {
    let h = 2166136261; for (const ch of String(seed)) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); }
    const rnd = () => { h ^= h << 13; h ^= h >>> 17; h ^= h << 5; return ((h >>> 0) % 100000) / 100000; };
    const cutoff = new Date(Date.now() - 365 * 864e5).toISOString().slice(0, 10);     // the backlist: on the list for a year or more
    const pool = books.filter((b) => b.tone && b.lang === "en" && b.status === "available" && b.cover && b.title.length <= 20 && b.added < cutoff).map((b) => [rnd(), b]).sort((a, b) => a[0] - b[0]).map((x) => x[1]);
    const out = []; const per = {};
    for (const b of pool) { const k = b.subjects[0] || "x"; if ((per[k] || 0) >= Math.ceil(n / 7)) continue; per[k] = (per[k] || 0) + 1; out.push(b); if (out.length >= n) break; }
    // the two end spines are strong colours, so the row does not fade into the pale shelf at either end
    const lum = (t) => { const m = /^#?([0-9a-f]{6})/i.exec(t || ""); if (!m) return 1; const v = parseInt(m[1], 16); return (0.299 * (v >> 16) + 0.587 * ((v >> 8) & 255) + 0.114 * (v & 255)) / 255; };
    for (const end of [0, out.length - 1]) { if (out.length > 2 && lum(out[end].tone) > 0.5) { const j = out.findIndex((b, i) => i > 0 && i < out.length - 1 && lum(b.tone) < 0.4); if (j > 0) [out[end], out[j]] = [out[j], out[end]]; } }
    return out.map((b) => { let x = 0; for (const ch of b.slug) x = (x * 31 + ch.charCodeAt(0)) >>> 0; return { ...b, sh: Math.max(80 + (x % 21), 62 + b.title.length * 2), sw: 30 + ((x >>> 5) % 17) }; });
  });
  // one book per lead author, skipping any slug in `skip`
  eleventyConfig.addFilter("distinctAuthors", (arr, skip = []) => { const seen = new Set(); return (arr || []).filter((b) => { const k = b.authorSlug || b.author || b.slug; if (skip.includes(b.slug) || seen.has(k)) return false; seen.add(k); return true; }); });
  eleventyConfig.addFilter("pairs", (arr, a, b) => (arr || []).map((x) => [x[a], x[b]]));
  eleventyConfig.addFilter("notIn", (arr, slugs = []) => (arr || []).filter((b) => !slugs.includes(b.slug)));
  // covers of ordinary upright proportions, so a group of them stands at one height
  eleventyConfig.addFilter("upright", (arr) => (arr || []).filter((b) => b.cover && b.cover.w && b.cover.h && b.cover.h / b.cover.w >= 1.36 && b.cover.h / b.cover.w <= 1.72));
  // the first n books that each have a different lead author
  eleventyConfig.addFilter("spread", (arr, n = 3) => { const seen = new Set(); const out = []; for (const b of arr || []) { const k = b.authorSlug || b.author || b.slug; if (seen.has(k)) continue; seen.add(k); out.push(b); if (out.length >= n) break; } return out; });
  // Start a list at a different place each day, so a long row of featured names does not always lead with the same faces.
  // A different starting point each day, so everyone on a long list gets a turn near the front. The first `keep` stay where they are.
  eleventyConfig.addFilter("rotate", (arr, date, keep = 0) => { const all = arr || []; const head = all.slice(0, keep); const a = all.slice(keep); if (!a.length) return all; const d = new Date(date || Date.now()); const day = Math.floor((d - new Date(d.getFullYear(), 0, 0)) / 864e5); const k = (day * 3) % a.length; return head.concat(a.slice(k), a.slice(0, k)); });
  // What the homepage stage needs to show a book.
  eleventyConfig.addFilter("stage", (b) => ({ s: b.slug, t: b.title, u: b.subtitle || "", a: b.author + (b.authorNote ? `, ${b.authorNote}` : ""), d: clipText(b.blurb, 190), c: b.tone || "#123047", k: b.ink === "d" ? 1 : 0, i: b.cover.src, r: b.cover.set || "", w: b.cover.w, h: b.cover.h, f: b.fullTitle }));
  // Books that belong to a section built from subjects (see imprints.json).
  // A hand-curated section (cfg.groups) holds exactly the books listed in its groups.
  eleventyConfig.addFilter("inSection", (books, cfg) => { const inc = new Set((cfg.include || []).concat(...(cfg.groups || []).map((g) => g.books || []))); const exc = new Set(cfg.exclude || []); return (books || []).filter((b) => !exc.has(b.slug) && (inc.has(b.slug) || b.subjects.some((s) => (cfg.subjects || []).includes(s)))); });
  // How one person relates to a set of their books: "by", "edited by", or both.
  eleventyConfig.addFilter("roleHeading", (person, exceptSlug) => {
    const roles = new Set((person.books || []).filter((x) => x.slug !== exceptSlug).map((x) => x.role));
    const wrote = roles.has("author") || roles.has("with"); const other = [...roles].some((r) => r !== "author" && r !== "with");
    const name = person.plain || person.name;
    if (wrote && !other) return `More by ${name}`;
    if (!wrote && roles.size === 1 && roles.has("editor")) return `More Edited by ${name}`;
    if (!wrote && roles.size === 1 && roles.has("translator")) return `More Translated by ${name}`;
    if (!wrote && roles.size === 1 && roles.has("illustrator")) return `More Illustrated by ${name}`;
    return `More Books and Editorial Work from ${name}`;
  });
  // Headings inside text that came from WordPress start at the level the page needs (2 under the page title, 3 under a section heading).
  eleventyConfig.addFilter("hl", (html, start = 2) => {
    if (!html || !/<h[1-6]\b/i.test(html)) return html;
    const min = Math.min(...[...html.matchAll(/<h([1-6])\b/gi)].map((m) => +m[1]));
    return html.replace(/<(\/?)h([1-6])\b/gi, (m, slash, l) => `<${slash}h${Math.min(6, +l - min + start)}`);
  });
  // Homepage "Just published" queue: newest first by date added. A pinned book keeps a place in the queue until its date
  // passes, but sits where its own date puts it rather than in front, so new releases still lead.
  eleventyConfig.addFilter("heroQueue", (recent, pinned, n = 6) => {
    const pin = new Set((pinned || []).map((b) => b.slug));
    const byDate = (a, b) => (b.added || "").localeCompare(a.added || "");
    const rest = (recent || []).filter((b) => !pin.has(b.slug)).sort(byDate).slice(0, Math.max(0, n - pin.size));
    return rest.concat(pinned || []).sort(byDate).slice(0, n);
  });
  eleventyConfig.addFilter("slugs", (arr) => (arr || []).map((b) => b.slug));
  // Purchase links for the buy box. Four or more links that share a label and store fold into one group.
  eleventyConfig.addFilter("fmtRows", (formats) => {
    const key = (f) => `${f.label}|${f.store || ""}`;
    const counts = {}; for (const f of formats || []) counts[key(f)] = (counts[key(f)] || 0) + 1;
    const rows = []; const groups = {};
    for (const f of formats || []) {
      const k = key(f);
      if (counts[k] < 4) { rows.push({ f }); continue; }
      if (!groups[k]) { groups[k] = { group: true, type: f.type, label: f.label, store: f.store, items: [] }; rows.push(groups[k]); }
      groups[k].items.push(f);
    }
    for (const g of Object.values(groups)) {
      if (g.items.every((f) => /^Personalized for /.test(f.note || ""))) { g.label = "Personalized editions"; g.items = g.items.map((f) => ({ ...f, note: f.note.replace(/^Personalized for /, "") })); }
      else if (g.type === "buy") g.label = "Buy the individual titles";
    }
    return rows;
  });
  eleventyConfig.addFilter("formatNames", (formats) => [...new Set((formats || []).filter((f) => ["hardcover", "paperback", "ebook", "audiobook", "braille", "free"].includes(f.type)).map((f) => f.label))]);
  eleventyConfig.addFilter("textlen", (s) => strip(s).length);
  eleventyConfig.addFilter("ytOnly", (arr) => (arr || []).filter((v) => v.id));
  // sorting key for a title: lower case, without a leading article or punctuation
  eleventyConfig.addFilter("sortKey", (t) => String(t || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replace(/^(the|a|an)\s+/, "").replace(/[^a-z0-9 ]/g, "").trim() || String(t || "").toLowerCase());
  eleventyConfig.addFilter("firstYt", (html) => { const m = /data-yt="([^"]+)"/.exec(html || ""); return m ? m[1] : ""; });
  eleventyConfig.addFilter("firstImg", (html) => { const m = /<img[^>]+src="([^"]+)"/.exec(html || ""); return m ? m[1] : ""; });
  // The chaplet as one ordered list of steps, each with a place on the string of beads (an SVG 400 wide by 560 tall).
  eleventyConfig.addFilter("chapletSteps", (c) => {
    const steps = []; const beads = []; const cx = 200; const cy = 196; const R = 168;
    const add = (kind, name, text, times, bead) => steps.push({ kind, name, text, times: times || 1, bead });
    // the cross and the three beads below the ring
    beads.push({ id: "cross", kind: "cross", x: cx, y: 520 });
    c.opening.forEach((o) => add("open", o.name, o.text, o.times, "cross"));
    [["ourfather", 472], ["hailmary", 444], ["creed", 416]].forEach(([k, y]) => { beads.push({ id: k, kind: "small", x: cx, y }); add(k, c.prayers[k].name, c.prayers[k].text, 1, k); });
    beads.push({ id: "medal", kind: "medal", x: cx, y: cy + R });
    // five decades around the ring, starting just right of the medal and going round
    const slots = 60; let slot = 1;
    for (let d = 1; d <= 5; d++) {
      for (let i = 0; i <= 10; i++) {
        const ang = Math.PI / 2 - (slot / slots) * Math.PI * 2;      // SVG angles: start at the bottom, go anticlockwise on screen
        const id = `d${d}b${i}`;
        beads.push({ id, kind: i === 0 ? "large" : "small", x: +(cx + R * Math.cos(ang)).toFixed(1), y: +(cy + R * Math.sin(ang)).toFixed(1) });
        if (i === 0) add("eternal", c.prayers.eternal.name, c.prayers.eternal.text, 1, id); else add("sake", c.prayers.sake.name, c.prayers.sake.text, 1, id);
        steps[steps.length - 1].decade = d; steps[steps.length - 1].n = i;
        slot += 1;
      }
      slot += d < 5 ? 0.8 : 0;                                     // a small gap between decades
    }
    c.closing.forEach((o) => add("close", o.name, o.text, o.times, "medal"));
    return { steps, beads, cx, cy, R };
  });
  eleventyConfig.addFilter("priceNum", (s) => { const m = /\$\s?(\d+(?:\.\d{2})?)/.exec(s || ""); return m ? m[1] : ""; });
  eleventyConfig.addFilter("firstName", (s) => String(s || "").replace(/^(?:Fr|Dr|Sr|Rev|Msgr|Deacon|Dcn|Bishop|Archbishop|Very Rev|Most Rev|Prof|Sister|Brother|Br)\.?\s+/i, ""));
  return { dir: { input: "src", includes: "_includes", output: "_site" } };
}
