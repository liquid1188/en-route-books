// Lookup tables built once per build from the synced catalog (books.json, people.json) and the editorial files.
import fs from "fs";
import path from "path";
const dir = path.dirname(new URL(import.meta.url).pathname);
const read = (f) => JSON.parse(fs.readFileSync(path.join(dir, f), "utf8"));
export default function () {
  const books = read("books.json");
  const people = read("people.json");
  const series = read("series.json").items;
  const collections = read("readinglists.json").collections;
  const authorsets = read("authorsets.json").collections;
  const subjects = read("categories.json");
  const bySlug = Object.fromEntries(books.map((b) => [b.slug, b]));
  const person = Object.fromEntries(people.map((p) => [p.slug, p]));
  const bySubject = {};
  for (const b of books) for (const s of b.subjects) (bySubject[s] ||= []).push(b.slug);
  const seriesOf = {};
  for (const s of series) for (const slug of s.books) seriesOf[slug] = s.slug;
  const collectionsOf = {};
  for (const c of collections) for (const slug of c.books) (collectionsOf[slug] ||= []).push({ slug: c.slug, name: c.name });
  const authorset = Object.fromEntries(authorsets.map((c) => [c.person, c]));
  const now = Date.now();
  const days = (iso) => (now - new Date(iso + "T12:00:00Z").getTime()) / 864e5;
  const recent = books.filter((b) => b.status !== "forthcoming" && days(b.added) <= 200);
  const forthcoming = books.filter((b) => b.status === "forthcoming");
  const free = books.filter((b) => [...b.formats, ...b.intl].some((f) => f.type === "free"));
  const withMedia = books.filter((b) => b.videos.some((v) => v.id) || b.audio.length);
  const newSlugs = new Set(books.filter((b) => days(b.added) <= 120).map((b) => b.slug));
  const subjectSlug = Object.fromEntries(subjects.map((s) => [s.name, s.slug]));
  return { bySlug, person, bySubject, seriesOf, collectionsOf, authorset, recent, forthcoming, free, withMedia, newSlugs: [...newSlugs], subjectSlug,
    series: Object.fromEntries(series.map((s) => [s.slug, s])) };
}
