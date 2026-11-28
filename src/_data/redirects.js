// Old web addresses that should keep working: the current WordPress site's book and page slugs,
// author addresses from the first draft of this site, and a few pages that have moved.
// Each entry becomes a small redirect page (see src/redirects.njk).
import fs from "fs";
import path from "path";
const dir = path.dirname(new URL(import.meta.url).pathname);
const read = (f) => JSON.parse(fs.readFileSync(path.join(dir, f), "utf8"));

// Top-level addresses this site uses itself. A legacy slug that matches one is skipped.
const RESERVED = new Set(["books", "authors", "category", "collections", "series", "new", "awards", "free", "media", "radio", "about", "contact", "submissions", "institutions", "list", "admin", "css", "js", "images", "404.html", "sitemap.xml", "robots.txt", "search.json"]);

// Pages on the current WordPress site that have a new home here.
const PAGES = {
  "wholesale": "/institutions/",
  "ordering": "/institutions/",
  "contact-us": "/contact/",
  "free-downloads": "/free/",
  "lastfling": "/free/#chervin",
  "godalone": "/free/#chervin",
  "spiritual-friendship": "/free/#chervin",
  "called-by-name": "/free/#chervin",
  "sixtoes": "/free/#chervin",
  "spirituality": "/category/spirituality/",
  "faith-morals": "/category/faith-and-morals/",
  "faith-science": "/category/faith-and-science/",
  "practicaltheology": "/category/practical-theology/",
  "philosophy": "/category/philosophy/",
  "whybecatholic": "/category/why-be-catholic/",
  "mary-our-blessed-mother": "/category/mary-our-blessed-mother/",
  "literary": "/category/literary-works/",
  "poetry": "/category/poetry/",
  "young-adult-fiction": "/category/young-adult-fiction/",
  "childrens-books": "/category/childrens-books/",
  "memoirs": "/category/biography-and-memoirs/",
  "business-and-education": "/category/business-and-education/",
  "category/children-s-books": "/category/childrens-books/",
  "keating": "/authors/james-keating/",
  "kucer": "/authors/peter-samuel-kucer/",
  "francisetheredge": "/authors/francis-etheredge/",
  "verschuuren": "/authors/gerard-verschuuren/",
  "rondachervin": "/authors/ronda-chervin/",
  "itest": "/about/#itest",
  "fritsalbers": "/authors/frits-albers/",
  "boland": "/authors/donald-boland/",
  "billy": "/authors/dennis-billy/",
  "dianneahern": "/authors/dianne-ahern/",
  "rondachervincollection": "/authors/ronda-chervin/",
  "other-titles-by-chervin": "/authors/ronda-chervin/",
  "collections/frits-albers": "/authors/frits-albers/",
  "collections/donald-boland": "/authors/donald-boland/",
};

export default function () {
  const legacy = read("legacy.json");
  const books = new Set(read("books.json").map((b) => b.slug));
  const people = read("people.json");
  const listed = new Set(people.filter((p) => p.listed).map((p) => p.slug));
  const subjects = new Set(read("categories.json").map((c) => c.slug));
  const out = [];
  const seen = new Set();
  const skipped = [];
  const exists = (to) => {
    const m = /^\/(books|authors|category)\/([^/]+)\/$/.exec(to);
    if (!m) return true;
    return m[1] === "books" ? books.has(m[2]) : m[1] === "authors" ? listed.has(m[2]) : subjects.has(m[2]);
  };
  const add = (from, to) => {
    let f = String(from).replace(/^\/+|\/+$/g, "");
    try { f = decodeURIComponent(f); } catch (e) { /* keep as written */ }
    if (!f || seen.has(f) || !exists(to)) { if (f && !seen.has(f)) skipped.push(f); return; }
    seen.add(f);
    // "rel" is the same target written relative to the old address, so the redirect also works when the site is served from a sub-folder.
    out.push({ from: f, to, rel: "../".repeat(f.split("/").length) + to.slice(1) });
  };
  for (const [from, to] of Object.entries(PAGES)) add(from, to);
  for (const [old, slug] of Object.entries(legacy.books)) {
    if (RESERVED.has(old.split("/")[0])) { skipped.push(old); continue; }
    add(old, `/books/${slug}/`);
  }
  for (const [old, slug] of Object.entries(legacy.authors)) {
    if (old === slug || listed.has(old)) continue;
    add(`authors/${old}`, `/authors/${slug}/`);
  }
  if (skipped.length) console.warn(`[redirects] skipped ${skipped.length}: ${skipped.slice(0, 12).join(", ")}`);
  return out;
}
