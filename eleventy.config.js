import markdownIt from "markdown-it";
import { HtmlBasePlugin } from "@11ty/eleventy";
const mdlib = markdownIt({ html: true, typographer: true });
const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const strip = (s) => String(s || "").replace(/<[^>]+>/g, " ").replace(/&nbsp;/g, " ").replace(/&amp;/g, "&").replace(/&quot;/g, '"').replace(/&#39;/g, "'").replace(/&lt;/g, "<").replace(/&gt;/g, ">").replace(/\s+/g, " ").trim();

export default function (eleventyConfig) {
  eleventyConfig.addPlugin(HtmlBasePlugin);
  eleventyConfig.addPassthroughCopy({ "src/css": "css", "src/js": "js", "src/admin": "admin", "src/images": "images", "src/search.json": "search.json" });
  eleventyConfig.addGlobalData("buildId", () => Date.now().toString(36));
  eleventyConfig.addGlobalData("today", () => new Date().toISOString().slice(0, 10));

  eleventyConfig.addFilter("md", (t) => mdlib.render(t || ""));
  eleventyConfig.addFilter("mdi", (t) => mdlib.renderInline(t || ""));
  eleventyConfig.addFilter("year", (iso) => String(iso).slice(0, 4));
  eleventyConfig.addFilter("monthYear", (iso) => { const [y, m] = String(iso).split("-"); return `${MONTHS[+m - 1]} ${y}`; });
  eleventyConfig.addFilter("slugify2", (s) => String(s).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/(^-|-$)/g, ""));
  eleventyConfig.addFilter("strip", strip);
  eleventyConfig.addFilter("clip", (s, n = 155) => { const t = strip(s); if (t.length <= n) return t; const c = t.slice(0, n); return c.slice(0, c.lastIndexOf(" ")).replace(/[\s,;:–—-]+$/, "") + "…"; });
  // pick books by slug, keeping the order of the slug list
  eleventyConfig.addFilter("pick", (slugs, bySlug) => (slugs || []).map((s) => bySlug[typeof s === "string" ? s : s.slug]).filter(Boolean));
  eleventyConfig.addFilter("limit", (arr, n) => (arr || []).slice(0, n));
  eleventyConfig.addFilter("inSubjects", (books, list) => books.filter((b) => b.subjects.some((s) => list.includes(s))));
  eleventyConfig.addFilter("without", (arr, slug) => (arr || []).filter((b) => b.slug !== slug));
  eleventyConfig.addFilter("hasCover", (arr) => (arr || []).filter((b) => b.cover && b.cover.src));
  eleventyConfig.addFilter("fill", (s, map) => String(s || "").replace(/\{(\w+)\}/g, (m, k) => (map && map[k] != null ? map[k] : m)));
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
  eleventyConfig.addFilter("backlist", (books, n, seed) => {
    let h = 2166136261; for (const ch of String(seed)) { h ^= ch.charCodeAt(0); h = Math.imul(h, 16777619); }
    const rnd = () => { h ^= h << 13; h ^= h >>> 17; h ^= h << 5; return ((h >>> 0) % 100000) / 100000; };
    const cutoff = new Date(Date.now() - 365 * 864e5).toISOString().slice(0, 10);     // the backlist: on the list for a year or more
    const pool = books.filter((b) => b.tone && b.lang === "en" && b.status === "available" && b.title.length <= 60 && b.added < cutoff).map((b) => [rnd(), b]).sort((a, b) => a[0] - b[0]).map((x) => x[1]);
    const out = []; const per = {};
    for (const b of pool) { const k = b.subjects[0] || "x"; if ((per[k] || 0) >= Math.ceil(n / 7)) continue; per[k] = (per[k] || 0) + 1; out.push(b); if (out.length >= n) break; }
    return out.map((b) => { let x = 0; for (const ch of b.slug) x = (x * 31 + ch.charCodeAt(0)) >>> 0; return { ...b, sh: 74 + (x % 27), sw: 30 + ((x >>> 5) % 17) }; });
  });
  // one book per lead author, skipping any slug in `skip`
  eleventyConfig.addFilter("distinctAuthors", (arr, skip = []) => { const seen = new Set(); return (arr || []).filter((b) => { const k = b.authorSlug || b.author || b.slug; if (skip.includes(b.slug) || seen.has(k)) return false; seen.add(k); return true; }); });
  eleventyConfig.addFilter("pairs", (arr, a, b) => (arr || []).map((x) => [x[a], x[b]]));
  eleventyConfig.addFilter("notIn", (arr, slugs = []) => (arr || []).filter((b) => !slugs.includes(b.slug)));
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
  eleventyConfig.addFilter("priceNum", (s) => { const m = /\$\s?(\d+(?:\.\d{2})?)/.exec(s || ""); return m ? m[1] : ""; });
  eleventyConfig.addFilter("firstName", (s) => String(s || "").replace(/^(?:Fr|Dr|Sr|Rev|Msgr|Deacon|Dcn|Bishop|Archbishop|Very Rev|Most Rev|Prof|Sister|Brother|Br)\.?\s+/i, ""));
  return { dir: { input: "src", includes: "_includes", output: "_site" } };
}
