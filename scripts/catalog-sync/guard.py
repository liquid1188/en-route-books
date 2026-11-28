"""Last step of an unattended sync. Compares the files just written with the last committed ones and
stops the run when the catalog shrank or lost content in a way one day of ordinary edits would not explain.

    python3 guard.py            exit 1 and say why when the change looks wrong
    python3 guard.py --allow    report the same numbers but always pass (for a large change made on purpose)

It also writes work/summary.txt, the message the automatic commit uses.
"""
import json, os, subprocess, sys
from paths import REPO

ALLOW = "--allow" in sys.argv or os.environ.get("SYNC_ALLOW_BIG_CHANGE") in ("1", "true", "yes")


def committed(path):
    try:
        out = subprocess.run(["git", "-C", REPO, "show", "HEAD:" + path], capture_output=True, check=True).stdout
        return json.loads(out)
    except Exception:
        return None


def current(path):
    with open(os.path.join(REPO, path), encoding="utf-8") as f:
        return json.load(f)


old_books, new_books = committed("src/_data/books.json"), current("src/_data/books.json")
old_people, new_people = committed("src/_data/people.json"), current("src/_data/people.json")
old_pages, new_pages = committed("src/_data/pages.json"), current("src/_data/pages.json")
old_cats, new_cats = committed("src/_data/categories.json"), current("src/_data/categories.json")

problems, notes = [], []


def stop(msg):
    problems.append(msg)


# rules that hold on any day
if len(new_books) < 100:
    stop(f"only {len(new_books)} books came through")
untitled = [b.get("slug", "?") for b in new_books if not (b.get("title") or "").strip()]
if untitled:
    stop(f"{len(untitled)} books have no title: {', '.join(untitled[:6])}")
slugs = [b["slug"] for b in new_books]
if len(set(slugs)) != len(slugs):
    stop("two books share one address")
thin = [p.get("route", "?") for p in new_pages if len(p.get("html") or "") < 200]
if thin:
    stop(f"rebuilt pages came through empty: {', '.join(thin)}")

added = removed = changed = []
if old_books is None:
    notes.append("no earlier catalog to compare with")
else:
    def count(rows, key):
        return sum(1 for r in rows if r.get(key))

    def praise(rows):
        return sum(len(r.get("praise") or []) for r in rows)

    ob = {b["slug"]: b for b in old_books}
    nb = {b["slug"]: b for b in new_books}
    added = [nb[s] for s in nb if s not in ob]
    removed = [ob[s] for s in ob if s not in nb]
    changed = [nb[s] for s in nb if s in ob and nb[s] != ob[s]]

    def drop(label, before, after, most):
        """Stop when a count fell by more than `most`."""
        if before - after > most:
            stop(f"{label} fell from {before} to {after}")

    n = len(old_books)
    drop("books", n, len(new_books), max(8, n // 100))
    if len(removed) > max(8, n // 100):
        stop(f"{len(removed)} books disappeared: {', '.join(b['slug'] for b in removed[:10])}")
    drop("books with a cover", count(old_books, "cover"), count(new_books, "cover"), 12)
    drop("books with a description", count(old_books, "desc"), count(new_books, "desc"), 12)
    drop("books with a way to buy", count(old_books, "formats"), count(new_books, "formats"), 20)
    drop("endorsements", praise(old_books), praise(new_books), max(40, praise(old_books) // 20))
    if old_people is not None:
        drop("people", len(old_people), len(new_people), max(10, len(old_people) // 33))
        drop("people with a biography", count(old_people, "bio"), count(new_people, "bio"), 15)
        drop("people with a photo", count(old_people, "photo"), count(new_people, "photo"), 10)
    if old_cats is not None:
        drop("subjects", len(old_cats), len(new_cats), 1)
    if old_pages is not None:
        gone = sorted({p["route"] for p in old_pages} - {p["route"] for p in new_pages})
        if gone:
            stop(f"rebuilt pages disappeared: {', '.join(gone)}")
    if len(changed) > max(150, n // 3):
        stop(f"{len(changed)} books changed at once")

# the commit message
def titles(rows, most=6):
    names = [r.get("title") or r["slug"] for r in rows[:most]]
    return "; ".join(names) + (f"; and {len(rows) - most} more" if len(rows) > most else "")

parts = []
if added:
    parts.append(f"{len(added)} new")
if changed:
    parts.append(f"{len(changed)} updated")
if removed:
    parts.append(f"{len(removed)} removed")
head = "Catalog sync: " + (", ".join(parts) if parts else "pages and people refreshed")
body = [f"{len(new_books)} books, {len(new_people)} people. Copied from WordPress by the scheduled sync."]
if added:
    body.append("New: " + titles(added))
if removed:
    body.append("Removed: " + titles(removed))
with open("summary.txt", "w", encoding="utf-8") as f:
    f.write(head + "\n\n" + "\n".join(body) + "\n")

print("guard:", head)
for line in body + notes:
    print("guard:", line)
if problems:
    print("guard: THE CHANGE LOOKS WRONG" + (" (allowed this once)" if ALLOW else ""))
    for p in problems:
        print("guard:  -", p)
    if not ALLOW:
        print("guard: nothing will be saved. If the change is real, run the sync again with the large-change box ticked.")
        sys.exit(1)
print("guard: passed")
