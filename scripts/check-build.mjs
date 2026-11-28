// Checks the built site without a browser. Fast enough to run after every catalog sync.
//   node scripts/check-build.mjs                              the normal build in _site
//   node scripts/check-build.mjs <folder> /en-route-books     a build made with --pathprefix (the GitHub Pages copy)
// Fails (exit 1) when a page links to something that is not there, when a page shows template
// leftovers, or when the catalog pages do not match the catalog data.
import fs from "fs";
import path from "path";

const root = path.resolve(process.argv[2] || "_site");
const prefix = (process.argv[3] || "").replace(/\/$/, "");      // "" for the normal build
if (!fs.existsSync(root)) { console.error(`No ${root} folder. Build first: npx @11ty/eleventy`); process.exit(1); }

const problems = [];
const fail = (kind, where, detail = "") => problems.push({ kind, where, detail });

// every html file
const pages = [];
(function walk(dir) {
  for (const e of fs.readdirSync(dir, { withFileTypes: true })) {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) walk(p);
    else if (e.name.endsWith(".html")) pages.push(p);
  }
})(root);

const exists = new Map();
function there(urlPath) {
  if (exists.has(urlPath)) return exists.get(urlPath);
  let ok = false;
  try {
    if (prefix && urlPath !== prefix && !urlPath.startsWith(prefix + "/")) { exists.set(urlPath, false); return false; }   // a link that forgot the prefix
    const clean = decodeURIComponent(prefix ? urlPath.slice(prefix.length) || "/" : urlPath);
    const f = path.join(root, clean);
    if (f.startsWith(root) && fs.existsSync(f)) {
      ok = fs.statSync(f).isDirectory() ? fs.existsSync(path.join(f, "index.html")) : true;
    }
  } catch { ok = false; }
  exists.set(urlPath, ok);
  return ok;
}

let links = 0, stubs = 0, scanned = 0;
const unescape = (s) => s.replace(/&amp;/g, "&").replace(/&#x2F;/gi, "/").replace(/&#39;/g, "'").replace(/&quot;/g, '"');
for (const file of pages) {
  const rel = "/" + path.relative(root, file).split(path.sep).join("/").replace(/index\.html$/, "");
  const html = fs.readFileSync(file, "utf8");
  if (rel.startsWith("/admin/")) continue;                       // the editor's own pages
  const stub = /http-equiv="refresh"/i.test(html.slice(0, 1500));
  if (stub) {
    stubs++;
    const m = html.match(/http-equiv="refresh"\s+content="\d+;\s*url=([^"]+)"/i);
    const to = m && unescape(m[1]);
    if (to && to.startsWith("/") && !there(to.split(/[?#]/)[0])) fail("redirect goes nowhere", rel, to);
    continue;
  }
  scanned++;
  // links, images, scripts and styles that point inside the site
  for (const m of html.matchAll(/\b(?:href|src)="([^"]*)"/g)) {
    const raw = unescape(m[1]);
    if (!raw) { fail("empty link", rel); continue; }
    if (/(^|[/=])(undefined|null|NaN)([/?#]|$)/.test(raw)) fail("link holds a missing value", rel, raw);
    if (!raw.startsWith("/") || raw.startsWith("//")) continue;
    links++;
    const target = raw.split(/[?#]/)[0];
    if (!there(target)) fail("broken link", rel, raw);
  }
  for (const m of html.matchAll(/\bsrcset="([^"]*)"/g)) {
    for (const part of unescape(m[1]).split(",")) {
      const u = part.trim().split(/\s+/)[0];
      if (u && u.startsWith("/") && !u.startsWith("//")) { links++; if (!there(u.split(/[?#]/)[0])) fail("broken image", rel, u); }
    }
  }
  // template leftovers in what a reader sees
  const body = html.replace(/<script\b[\s\S]*?<\/script>|<style\b[\s\S]*?<\/style>|<!--[\s\S]*?-->/g, " ");
  const text = body.replace(/<[^>]+>/g, " ");
  if (/\[object Object\]/.test(text)) fail("[object Object] on the page", rel);
  if (/\{\{|\}\}|\{%|%\}/.test(text)) fail("template braces on the page", rel);
  if (/>\s*(undefined|NaN)\s*</.test(body)) fail("missing value on the page", rel);
  if ((body.match(/<h1\b/g) || []).length !== 1) fail("page should have exactly one main heading", rel);
  if (!/<title>[^<]+<\/title>/.test(html)) fail("page has no title", rel);
}

// the catalog pages match the catalog data
const data = (name) => JSON.parse(fs.readFileSync(path.join("src/_data", name), "utf8"));
const books = data("books.json"), people = data("people.json");
const missingBooks = books.filter((b) => !there(`${prefix}/books/${b.slug}/`));
if (missingBooks.length) fail("books without a page", "/books/", missingBooks.slice(0, 8).map((b) => b.slug).join(", "));
const missingPeople = people.filter((p) => p.listed !== false && !there(`${prefix}/authors/${p.slug}/`));
if (missingPeople.length) fail("authors without a page", "/authors/", missingPeople.slice(0, 8).map((p) => p.slug).join(", "));
for (const must of ["/", "/books/", "/authors/", "/new/", "/about/", "/contact/", "/list/", "/search.json", "/404.html", "/admin/", "/admin/guide/", "/admin/history/", "/admin/config.yml"]) {
  if (!there(prefix + must)) fail("page missing", must);
}

// the homepage has its main parts
const home = fs.readFileSync(path.join(root, "index.html"), "utf8");
const picks = (home.match(/data-pick=/g) || []).length;
if (picks < 4) fail("homepage has too few new releases in the top section", "/", String(picks));
if ((home.match(/<img\b/g) || []).length < 20) fail("homepage has too few pictures", "/");

const byKind = {};
for (const p of problems) (byKind[p.kind] ||= []).push(p);
console.log(`${scanned} pages, ${stubs} redirects, ${links} internal links, ${books.length} books, ${people.length} people`);
if (!problems.length) { console.log("Build check passed."); process.exit(0); }
for (const [kind, list] of Object.entries(byKind)) {
  console.log(`\n${kind}: ${list.length}`);
  for (const p of list.slice(0, 12)) console.log(`   ${p.where}  ${p.detail}`);
}
console.log(`\nBuild check failed: ${problems.length} problem(s).`);
process.exit(1);
