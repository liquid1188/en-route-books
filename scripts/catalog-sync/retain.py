"""Last step of the rebuild. When a book that was already on the site comes back from WordPress with a
field emptied (its description, cover, purchase links, praise or credits), keep the last good value
from the committed copy instead of publishing a blank. A slip in WordPress then never takes a book's
details off the new site.

Each kept field is listed in work/retained.md. attention.py adds that list to the "Books missing
details" issue, so the gap still gets fixed in WordPress.

To clear a field on purpose, empty it in WordPress and list the book under "allowEmpty" in
overrides.json, e.g. "allowEmpty": {"slug": ["praise"]}.
"""
import json, os, re, subprocess
import paths  # noqa: F401  (moves into the work folder)

FIELDS = ["desc", "cover", "formats", "links", "praise", "people", "blurb"]
BF = f"{paths.REPO}/src/_data/books.json"


def head(path):
    try:
        return json.loads(subprocess.run(["git", "show", f"HEAD:{path}"], cwd=paths.REPO,
                                         capture_output=True, text=True, check=True).stdout)
    except Exception:
        return []


def empty(v):
    if v is None:
        return True
    if isinstance(v, str):
        return not re.sub(r"<[^>]+>|\s", "", v)
    if isinstance(v, (list, dict)):
        return len(v) == 0
    return False


try:
    allow = json.load(open(f"{paths.HERE}/overrides.json")).get("allowEmpty", {})
except Exception:
    allow = {}

old = {b["slug"]: b for b in head("src/_data/books.json")}
books = json.load(open(BF))
kept = []
for b in books:
    o = old.get(b["slug"])
    if not o:
        continue
    for f in FIELDS:
        if empty(b.get(f)) and not empty(o.get(f)) and f not in allow.get(b["slug"], []):
            b[f] = o[f]
            kept.append((b, f))

if kept:
    json.dump(books, open(BF, "w"), ensure_ascii=False, separators=(",", ":"))
names = {"desc": "description", "cover": "cover", "formats": "purchase links", "links": "links",
         "praise": "praise", "people": "author credits", "blurb": "short description"}
open("retained.md", "w").write("".join(
    f"- [{b['title']}]({b.get('legacy') or ''}): WordPress now has no {names[f]}. The new site keeps the "
    f"last good version until this is fixed. Page: /books/{b['slug']}/ <!-- {b['slug']}:{f} -->\n" for b, f in kept))
print(f"retain: kept {len(kept)} field(s) on {len({b['slug'] for b, _ in kept})} book(s)")
