"""After a sync: list books that are new or changed in WordPress and are missing a description, a cover,
or any way to buy or open them. The workflow posts the list to a GitHub issue and notify.py emails it to En Route.
Books that were already missing these before stay quiet, so each problem is reported once."""
import json, re, subprocess
import paths  # noqa: F401  (moves into the work folder)

def load_head(path):
    try:
        return json.loads(subprocess.run(["git", "show", f"HEAD:{path}"], cwd=paths.REPO, capture_output=True, text=True, check=True).stdout)
    except Exception:
        return []

def plain(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h or "")).strip()

def gaps(b):
    out = []
    if not plain(b.get("desc")):
        out.append("no description")
    if not b.get("cover"):
        out.append("no cover")
    if b.get("status") == "available" and not b.get("formats") and not b.get("links"):
        out.append("no purchase link")
    return out

old = {b["slug"]: b for b in load_head("src/_data/books.json")}
new = json.load(open(f"{paths.REPO}/src/_data/books.json"))
lines = []
for b in new:
    o = old.get(b["slug"])
    if o and o.get("updated") == b.get("updated"):
        continue                      # not touched in WordPress since the last copy
    g = gaps(b)
    if g and (not o or set(g) - set(gaps(o))):
        lines.append(f"- [{b['title']}]({b.get('legacy') or ''}): {', '.join(g)}. New site page: /books/{b['slug']}/")
# Fields retain.py held on to. Each is reported once: retained-reported.txt (committed with the data)
# lists the ones already in the issue, and a book drops off it once WordPress has the field again.
try:
    held = [l.rstrip("\n") for l in open("retained.md") if l.strip()]
except FileNotFoundError:
    held = []
key = lambda l: re.search(r"<!-- (\S+) -->", l).group(1)
rep_f = paths.here("retained-reported.txt")
try:
    reported = set(open(rep_f).read().split())
except FileNotFoundError:
    reported = set()
lines += [re.sub(r" <!--.*-->", "", l) for l in held if key(l) not in reported]
open(rep_f, "w").write("".join(sorted(key(l) + "\n" for l in held)))
open("attention.md", "w").write(
    ("These books were added or changed in WordPress and are missing something the new site needs. "
     "Fix them in WordPress; the next hourly copy picks up the change.\n\n" + "\n".join(lines) + "\n") if lines else "")
print(f"attention: {len(lines)} book(s) need details")
