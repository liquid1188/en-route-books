"""Step 7. Write the site data: src/_data/books.json, people.json, categories.json, legacy.json, catalog.json, src/search.json, and author photos."""
import pickle, json, re, html, collections, os, sys, io, urllib.request, shutil, datetime, filecmp
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
from erparse import *
from erfinal import *
from build_common import render_blocks

from paths import REPO, here
OV = json.load(open(here("overrides.json")))
st = pickle.load(open("stage2.pkl", "rb"))
P, books, ROLE_LABEL, ROLE_NOUN = st["P"], st["books"], st["ROLE_LABEL"], st["ROLE_NOUN"]
featured = json.load(open(f"{REPO}/src/_data/featured.json"))
PHOTO_SKIP = set(OV.get("photoSkip", []))
PHOTO_KEEP = set(OV.get("photoKeep", []))   # photos supplied by hand, kept as they are    # people whose only picture on the old site is not reliably of them
UA = {"User-Agent": "Mozilla/5.0 (catalog sync for En Route redesign)"}

# ---------------- photos ----------------
os.makedirs(f"{REPO}/src/images/authors", exist_ok=True)
keep_files = set()
for k, p in P.items():
    photo = ""
    new = f"photos_new/{p['slug']}.jpg"; dst = f"{REPO}/src/images/authors/{p['slug']}.jpg"
    if p["slug"] in PHOTO_SKIP:
        photo = ""
    elif p["slug"] in PHOTO_KEEP and os.path.exists(dst):
        photo = f"/images/authors/{p['slug']}.jpg"   # chosen by hand, never replaced by the sync
    elif os.path.exists(new):
        if not (os.path.exists(dst) and filecmp.cmp(new, dst, shallow=False)):
            shutil.copy(new, dst)
        photo = f"/images/authors/{p['slug']}.jpg"
    elif os.path.exists(dst):               # a headshot cropped on an earlier run is kept even without the work folder
        photo = f"/images/authors/{p['slug']}.jpg"
    elif p["_oldPhoto"]:
        photo = p["_oldPhoto"]
    p["photo"] = photo
    if photo:
        keep_files.add(os.path.basename(photo))

# ---------------- cover tones ----------------
os.makedirs("covers_sm", exist_ok=True)


def fetch_small(b):
    c = b.get("cover")
    fn = "covers_sm/" + b["slug"][:80].replace("%", "_") + ".img"
    if not c:
        for f in (fn, fn + ".url"):         # a book that lost its cover loses its cached tint too
            if os.path.exists(f):
                os.remove(f)
        return
    url = None
    if c.get("set"):
        url = c["set"].split(",")[0].strip().split(" ")[0]      # smallest variant
    url = url or c.get("sm") or c["src"]
    # the cache is per book; a sidecar remembers which image it was made from, so a changed cover is fetched again
    known = open(fn + ".url").read().strip() if os.path.exists(fn + ".url") else None
    if os.path.exists(fn) and os.path.getsize(fn) > 300 and known in (None, c["src"]):
        if known is None:
            open(fn + ".url", "w").write(c["src"])
        return
    open(fn + ".url", "w").write(c["src"])
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
            open(fn, "wb").write(r.read())
    except Exception as e:
        try:
            with urllib.request.urlopen(urllib.request.Request(c["src"], headers=UA), timeout=60) as r:
                open(fn, "wb").write(r.read())
        except Exception as e2:
            print("cover fetch failed", b["slug"], e2)


with ThreadPoolExecutor(8) as ex:
    list(ex.map(fetch_small, books))


def tone_of(fn):
    try:
        im = Image.open(fn).convert("RGB")
    except Exception:
        return None
    im.thumbnail((60, 90))
    q = im.quantize(colors=6, method=Image.MEDIANCUT)
    pal = q.getpalette()[:18]
    counts = sorted(q.getcolors(), reverse=True)
    best = None; best_score = -1
    total = sum(c for c, _ in counts)
    for cnt, idx in counts:
        r, g, b = pal[idx * 3: idx * 3 + 3]
        mx, mn = max(r, g, b), min(r, g, b)
        sat = (mx - mn) / (mx + 1)
        lum = (0.299 * r + 0.587 * g + 0.114 * b) / 255
        share = cnt / total
        # favour dominant, not-too-pale colours; a little credit for saturation
        score = share * (0.55 + 0.9 * sat) * (0.35 if lum > 0.9 else 1) * (0.8 if lum < 0.06 else 1)
        if score > best_score:
            best_score = score; best = (r, g, b)
    r, g, b = best
    # The tone sits behind the title on a spine, so the lettering has to pass 4.5:1 contrast.
    # Use dark ink on light tones and white on dark ones; a mid tone is darkened a little until white passes.
    def rel(c):
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    def lum_of(r, g, b):
        return 0.2126 * rel(r) + 0.7152 * rel(g) + 0.0722 * rel(b)
    INK = lum_of(0x1c, 0x1b, 0x18)
    L = lum_of(r, g, b)
    if (L + 0.05) / (INK + 0.05) >= 4.5 and (L + 0.05) / (INK + 0.05) >= 1.05 / (L + 0.05):
        return "#%02x%02x%02x" % (r, g, b), "d"
    while 1.05 / (lum_of(r, g, b) + 0.05) < 4.5:
        r, g, b = int(r * 0.93), int(g * 0.93), int(b * 0.93)
    return "#%02x%02x%02x" % (r, g, b), "l"


for b in books:
    fn = "covers_sm/" + b["slug"][:80].replace("%", "_") + ".img"
    t = tone_of(fn) if os.path.exists(fn) else None
    if t:
        b["tone"], b["ink"] = t

# ---------------- awards ----------------
awards = {a["slug"]: a["award"] for a in featured["awards"]}
awards.setdefault("sacredheart", "Bronze Medal, Family Life, Catholic Media Association")

# ---------------- final book records ----------------
slug_by_wp = {b["wpSlug"]: b["slug"] for b in books}
ORDER = ["author", "with", "editor", "compiler", "translator", "translation editor", "illustrator", "photographer", "introduction", "foreword", "preface", "afterword", "commentary", "narrator"]
LANG_RX = [(r"(?i)\b(english|ingl[eé]s)\b", "en"), (r"(?i)\b(spanish|espa[ñn]ol)\b", "es"), (r"(?i)\b(french|fran[cç]ais)\b", "fr"), (r"(?i)\b(italian|italiano)\b", "it"),
           (r"(?i)\b(polish|polsku|polski)\b", "pl"), (r"(?i)\b(german|deutsch)\b", "de"), (r"(?i)\b(portuguese|portugu[eê]s)\b", "pt"), (r"(?i)\b(russian|русск)", "ru"), (r"(?i)chinese|中文", "zh")]


SKIP_LINKS = OV.get("skipLinks", {})
# Fundraising and payment links are left out until the publisher confirms them for the new site. The words stay; the link goes.
MONEY_RX = re.compile(r"gofundme\.|paypal\.|py\.pl/|venmo\.|cash\.app|givebutter|donorbox|patreon\.", re.I)


def no_money_links(h):
    return re.sub(r'<a\b[^>]*href="([^"]*)"[^>]*>(.*?)</a>', lambda m: m.group(2) if MONEY_RX.search(m.group(1)) else m.group(0), h or "", flags=re.S)


def fix_internal(h):
    """Links between pages of the old site -> /books/<slug>/ (renamed slugs too). A link to a post that is not a
    book goes to its new home when overrides.json names one, and otherwise stays pointed at the current site."""
    def rep(m):
        s = m.group(1)
        if s in OV["skip"]:
            return f'href="{SKIP_LINKS.get(s) or "https://enroutebooksandmedia.com/" + s + "/"}"'
        return f'href="/books/{slug_by_wp.get(s, s)}/"'
    return re.sub(r'href="/books/([^"/]+)/"', rep, no_money_links(h))


import aswritten
RAW_POSTS = {p["slug"]: p for p in json.load(open("raw/posts.json"))} if any(v.get("asWritten") for v in OV["books"].values()) else {}
RAW_MEDIA = json.load(open("raw/media.json")) if RAW_POSTS and os.path.exists("raw/media.json") else {}
COVER_OF = {aswritten._base(b["cover"]["src"]): b["slug"] for b in books if b.get("cover") and b["cover"].get("src")}

final = []
for b in books:
    cl = b["_cl"]
    # credits grouped by role
    credits = []
    for role in ORDER + sorted({c["role"] for c in cl} - set(ORDER)):
        ppl = []
        for c in cl:
            if c["role"] == role and not any(x["slug"] == P[c["key"]]["slug"] for x in ppl):
                ppl.append({"name": c["as"], "slug": P[c["key"]]["slug"]})
        if ppl:
            credits.append({"role": role, "label": ROLE_LABEL.get(role, role), "people": ppl})
    prim = [c for c in cl if c["role"] in ("author", "with")] or [c for c in cl if c["role"] == "editor"] or cl
    seen = []; names = []
    for c in prim:
        if c["key"] not in seen:
            seen.append(c["key"]); names.append(c["as"])
    author = names[0] if len(names) == 1 else (" and ".join(names) if len(names) == 2 else (", ".join(names[:-1]) + ", and " + names[-1] if names else ""))
    if len(names) > 3:
        author = f"{names[0]} and {len(names) - 1} others"
    edited = bool(prim) and all(c["role"] == "editor" for c in prim)
    rec = {
        "slug": b["slug"], "title": b["title"], "subtitle": b["subtitle"], "fullTitle": b["fullTitle"],
        "author": author, "authorNote": "ed." if edited and len(names) == 1 else ("eds." if edited else ""),
        "authorSlug": P[prim[0]["key"]]["slug"] if prim else "",
        "credits": credits,
        "people": list(dict.fromkeys(P[c["key"]]["slug"] for c in cl)),
        "cover": b["cover"], "tone": b.get("tone", ""), "ink": b.get("ink", "l"),
        "subjects": [x.replace("'", "’") for x in b["subjects"]], "groups": b["groups"], "lang": b["lang"], "langName": LANG_NAME.get(b["lang"], ""),
        "added": b["added"], "updated": b["updated"], "status": b["status"],
        "formats": [f for f in b["formats"] if not f.get("region")], "intl": [f for f in b["formats"] if f.get("region")],
        "price": b["price"], "desc": fix_internal(b["desc"]), "blurb": b["blurb"],
        "praise": [{"q": fix_internal(x["q"]), "by": fix_internal(x["by"])} for x in b["praise"]],
        "reviews": [{**x, "html": fix_internal(x["html"])} for x in b["reviews"]],
        "contents": b["contents"],
        "videos": b["videos"], "audio": b["audio"], "embeds": b["embeds"], "photos": b.get("photos", []),
        "honors": [fix_internal(h) for h in b["honors"]], "seals": b["seals"],
        "legacy": b["url"],
    }
    if b["slug"] in awards or b["wpSlug"] in awards:
        rec["award"] = awards.get(b["slug"]) or awards.get(b["wpSlug"])
    # about sections
    about = []
    for sec in b["_aboutOut"]:
        parts = []
        for part in sec["parts"]:
            pr = {"html": fix_internal(part["html"])}
            if part.get("person"):
                pp = P[part["person"]]
                pr["person"] = pp["slug"]; pr["name"] = pp["name"]
                if pp["photo"]:
                    pr["photo"] = pp["photo"]
            if not pr.get("photo") and part.get("_img") and pr.get("person") and P[part["person"]]["slug"] not in PHOTO_SKIP:
                pass   # no trustworthy crop: leave without a photo
            parts.append(pr)
        about.append({"label": sec["label"], "parts": parts})
    rec["about"] = about
    # other sections
    more = []
    for m in b["_more"]:
        hd = m["heading"]
        if hd.isupper():
            hd = hd.title().replace("’S", "’s").replace("'S", "'s")
            hd = re.sub(r"\b(Of|The|And|In|On|For|To|A|An|By|With|At|From)\b", lambda x: x.group(1).lower(), hd)
            hd = hd[:1].upper() + hd[1:]
        item = {"heading": hd, "html": fix_internal(m["html"])}
        if m.get("imgs"):
            item["imgs"] = m["imgs"][:12]
        more.append(item)
    rec["more"] = more
    # links & editions
    links = []; editions = []
    for l in b["links"]:
        if MONEY_RX.search(l["url"]) and "patreon.com/" not in l["url"]:   # an author's Patreon shows as a small link card (Nov 2026)
            continue
        url = fix_internal(f'href="{l["url"]}"')[6:-1]
        lab = l["label"]
        if lab.isupper() or sum(1 for ch in lab if ch.isupper()) > len(lab) * 0.6:
            lab = lab.capitalize()
            lab = re.sub(r"\b(wcat|tv|ewtn|u\.s\.|usa|uk|cmq|fr\.|dr\.|st\.)\b", lambda x: x.group(1).upper() if len(x.group(1)) <= 4 else x.group(1).title(), lab)
        m = re.match(r"^/books/([^/]+)/$", url)
        lang = next((code for rx, code in LANG_RX if re.search(rx, l["label"])), None)
        if m and lang and re.search(r"(?i)read it|ahora|now in|disponible|available in|edition|edici[oó]n|version|versi[oó]n|en espa|in english|l[eé]elo|lisez", l["label"]):
            editions.append({"slug": m.group(1), "lang": lang})
            continue
        links.append({"label": lab, "url": url, **({"img": l["img"]} if l.get("img") else {})})
    rec["links"] = links
    rec["_editions"] = editions
    rec["notes"] = [fix_internal(n["h"]) for n in b["_notes"] if len(plain(n["h"])) > 8][:8]
    # a photo's caption shows under its photo; under the description, with the photo far below, it makes no sense
    _caps = {plain(p.get("caption") or "").strip().lower() for p in rec["photos"] if p.get("caption")}
    rec["notes"] = [n for n in rec["notes"] if plain(n).strip().lower() not in _caps]
    # hand fixes for pages whose layout the parser reads wrongly (overrides.json books.<slug>)
    ovb = OV["books"].get(b["wpSlug"], {}) or OV["books"].get(b["slug"], {})
    for hd, who in (ovb.get("moreToAbout") or {}).items():
        hit = next((m for m in rec["more"] if m["heading"] == hd), None)
        key = who if who in P else next((k for k, v in P.items() if v["slug"] == who), None)
        if hit and key:
            pp = P[key]; part = {"html": hit["html"], "person": pp["slug"], "name": pp["name"]}
            if pp["photo"]:
                part["photo"] = pp["photo"]
            rec["about"].append({"label": "About the Author", "parts": [part]})
            rec["more"].remove(hit)
    for ins in (ovb.get("descInsert") or []):
        d = rec["desc"] or ""; i = d.find(ins["after"])
        if i >= 0 and ins["html"] not in d:
            j = d.find("</p>", i); j = (j + 4) if j >= 0 else i + len(ins["after"])
            rec["desc"] = d[:j] + ins["html"] + d[j:]
    if ovb.get("asWritten"):
        # a page its author laid out by hand as a numbered guide: keep it whole and in order (see aswritten.py)
        post = RAW_POSTS.get(b["wpSlug"])
        flow = aswritten.build(post, set(slug_by_wp), RAW_MEDIA, (b["cover"] or {}).get("src", ""), COVER_OF, b["title"]) if post else ""
        if plain(flow):
            rec["desc"] = fix_internal(flow); rec["flow"] = True
            # Whatever the guide already shows in place is not listed a second time lower down. Anything it does
            # not hold (a section after the guide, say) stays where the page normally puts it.
            low = html.unescape(rec["desc"]).lower(); ftext = plain(flow).lower()
            def _in(u):
                u = re.sub(r"^https?://(www\.|wp\.)?", "", (u or "").split("?")[0]).rstrip("/").lower()
                return bool(u) and u in low
            rec["flowRest"] = {
                "videos": [v for v in rec["videos"] if not ((v.get("id") and v["id"].lower() in low) or (v.get("list") and v["list"].lower() in low))],
                "audio": [a for a in rec["audio"] if not (((a.get("episode") or a.get("show")) and f'_id={a.get("episode") or a.get("show")}' in low) or _in(a.get("url")))],
                "embeds": [e for e in rec["embeds"] if not _in(e.get("src"))],
            }
            rec["photos"] = [p for p in rec["photos"] if aswritten._base(p["src"]).rsplit(".", 1)[0] not in low]
            def _book(u):      # a link to another book's page, which the guide already links in its own words
                m = re.match(r"^(?:https?://(?:www\.|wp\.)?enroutebooksandmedia\.com)?/(?:books/)?([^/?#]+)/?$", u or "")
                return bool(m) and any(f'/{pre}{s}/"' in low for s in {m.group(1), slug_by_wp.get(m.group(1), m.group(1))} for pre in ("books/", ""))
            rec["links"] = [l for l in rec["links"] if not _in(l["url"]) and l["url"].lower() not in low and not _book(l["url"])]
            rec["notes"] = [n for n in rec["notes"] if plain(n).lower()[:50] not in ftext]
            rec["more"] = [m for m in rec["more"] if m["heading"].lower() not in ftext and plain(m["html"]).lower()[:60] not in ftext]
    for part, label in (ovb.get("linkLabels") or {}).items():      # a clearer name for a link, matched by part of its address
        for l in rec["links"]:
            if part.lower() in l["url"].lower():
                l["label"] = label
    if ovb.get("blurb"):
        rec["blurb"] = ovb["blurb"]
    if ovb.get("descAppend"):
        rec["desc"] = (rec["desc"] or "") + ovb["descAppend"]
    if ovb.get("desc") and not plain(rec["desc"] or ""):
        rec["desc"] = ovb["desc"]
    final.append(rec)

# symmetric edition links
by_slug = {r["slug"]: r for r in final}
ed = collections.defaultdict(set)
for r in final:
    for e in r.pop("_editions"):
        if e["slug"] in by_slug and e["slug"] != r["slug"]:
            ed[r["slug"]].add(e["slug"]); ed[e["slug"]].add(r["slug"])
changed = True
while changed:                       # transitive closure (en <-> es <-> fr)
    changed = False
    for s, others in list(ed.items()):
        for o in list(others):
            for o2 in ed.get(o, ()):
                if o2 != s and o2 not in others:
                    others.add(o2); changed = True
for r in final:
    r["editions"] = [{"slug": s, "lang": by_slug[s]["lang"], "langName": by_slug[s]["langName"], "title": by_slug[s]["fullTitle"]} for s in sorted(ed.get(r["slug"], ()), key=lambda s: by_slug[s]["lang"])]

final.sort(key=lambda r: (r["added"], r["slug"]), reverse=True)

# ---------------- people ----------------
people = []
for k, p in P.items():
    blist = []
    seenb = set()
    for slug, role, added in sorted(p["books"], key=lambda x: x[2], reverse=True):
        if (slug, role) in seenb:
            continue
        seenb.add((slug, role)); blist.append({"slug": slug, "role": role})
    roles = collections.Counter(x["role"] for x in blist)
    primary_n = len({x["slug"] for x in blist if x["role"] in ("author", "with", "editor", "translator", "illustrator", "compiler")})
    people.append({
        "slug": p["slug"], "name": p["name"], "plain": p["plain"], "honorific": p["honorific"], "credentials": p["credentials"],
        "sort": p["sort"], "letter": p["letter"], "aliases": p["aliases"], "org": p["org"], "photo": p["photo"],
        "bio": fix_internal(p["bio"]), "links": [{**l, "url": fix_internal(f'href="{l["url"]}"')[6:-1]} for l in p["links"]],
        "books": blist, "count": len({x["slug"] for x in blist}),
        "roles": [ROLE_NOUN.get(r, r.title()) for r, _ in roles.most_common()],
        "listed": primary_n > 0,
    })
people.sort(key=lambda p: (strip_accents(p["sort"]).lower(), strip_accents(p["plain"]).lower()))

# ---------------- subjects ----------------
SUBJECT_BLURB = {}
counts = collections.Counter(s for r in final for s in r["subjects"])
subjects = [{"name": n, "slug": re.sub(r"(^-|-$)", "", re.sub(r"[^a-z0-9]+", "-", re.sub(r"[’']", "", n.lower()))), "count": c} for n, c in sorted(counts.items())]

# ---------------- last tidy-up ----------------
import cleanup  # noqa: E402
LINKS = cleanup.Links([r["slug"] for r in final], slug_by_wp, {k: v for k, v in OV.get("moved", {}).items() if not k.startswith("_")},
                      {k: "/" + v["route"].strip("/") + "/" for k, v in OV.get("pages", {}).items() if isinstance(v, dict)},
                      json.load(open("old_author_slugs.json")), [p["slug"] for p in people if p["listed"]], [s["slug"] for s in subjects])
cleanup.run(final, people, LINKS)

# ---------------- search index ----------------
def fmt_codes(r):
    t = {f["type"] for f in r["formats"] + r["intl"]}
    out = []
    for code, types in (("p", {"paperback"}), ("h", {"hardcover"}), ("e", {"ebook"}), ("a", {"audiobook"}), ("f", {"free"})):
        if t & types:
            out.append(code)
    return "".join(out)


def smallest(c):
    """The narrowest uncropped variant in a cover's srcset, for thumbnails. None when nothing under 260px wide exists."""
    best = None
    for part in (c.get("set") or "").split(","):
        bits = part.strip().split(" ")
        if len(bits) == 2 and bits[1].endswith("w"):
            w = int(bits[1][:-1])
            if w <= 260 and (best is None or w < best[0]):
                best = (w, bits[0])
    return best[1] if best else None


listed_people = [p for p in people if p["listed"]]
pidx = {p["slug"]: i for i, p in enumerate(listed_people)}
index = []
for r in final:
    c = r["cover"] or {}
    item = {"s": r["slug"], "t": r["title"], "a": r["author"], "c": c.get("sm") or c.get("src") or "", "k": r["subjects"], "d": r["added"], "f": fmt_codes(r)}
    m = smallest(c)
    if m and m != item["c"]:
        item["m"] = m
    pp_idx = [pidx[s] for s in r["people"] if s in pidx]
    if pp_idx:
        item["p"] = pp_idx
    if any(v.get("id") for v in r["videos"]) or r["audio"]:
        item["v"] = 1
    if r["subtitle"]:
        item["u"] = r["subtitle"]
    if r["authorNote"]:
        item["n"] = r["authorNote"]
    others = [pp["name"] for cr in r["credits"] for pp in cr["people"] if pp["name"] not in r["author"]]
    if others:
        item["o"] = "; ".join(dict.fromkeys(others))
    if r["blurb"]:
        item["b"] = r["blurb"][:150]
    if r.get("award"):
        item["w"] = 1
    if r["lang"] != "en":
        item["l"] = r["lang"]
    if r["status"] != "available":
        item["x"] = r["status"][:1]       # f(orthcoming|ree), i(nquire)
        if r["status"] == "free":
            item["x"] = "r"
    if r.get("tone"):
        item["h"] = r["tone"][1:] + r["ink"]
    if c.get("w") and c.get("h"):
        item["r"] = round(c["w"] / c["h"], 3)
    index.append(item)

# ---------------- legacy map ----------------
old_author_slugs = json.load(open("old_author_slugs.json"))
legacy = {
    "books": {r["legacy"].rstrip("/").split("/")[-1]: r["slug"] for r in final},
    "authors": {o: n for o, n in old_author_slugs.items() if o != n},
}

# ---------------- stats ----------------
stats = {
    "titles": len(final), "people": len([p for p in people if p["listed"]]), "subjects": len(subjects),
    "languages": len({r["lang"] for r in final}),
    "withInterviews": len([r for r in final if r["videos"] or r["audio"]]),
    "videos": sum(len(r["videos"]) for r in final), "audio": sum(len(r["audio"]) for r in final),
    "endorsements": sum(len(r["praise"]) for r in final),
    "awards": len([r for r in final if r.get("award")]),
    "newest": final[0]["added"],
    # the day the catalog last changed in WordPress, not the day this ran, so a quiet day writes nothing new
    "synced": max(r["updated"] for r in final)[:10],
}

# hand-set bios (overrides.json people.bio) stand in for the text copied from WordPress. With a people.bioReplaces
# entry (the older WordPress texts the hand-set bio replaced) the WordPress text is used again only when it is
# plainly an edit of the hand-set bio itself: most of the same words, and closer to it than to any older text.
# An older text, or an edit of one, never replaces the hand-set bio, so nobody working from an old copy can undo it.
import difflib as _dl, html as _html
BIO_OV = OV["people"].get("bio", {})
BIO_OLD = OV["people"].get("bioReplaces", {})
def _bio_words(h):
    return re.sub(r"\s+", " ", _html.unescape(re.sub(r"<[^>]+>", " ", h or ""))).strip().lower().split()
def _bio_sim(a, b):
    return _dl.SequenceMatcher(None, a, b, autojunk=False).ratio()
_bio_said = set()
def _hand_bio(slug, cur, where):
    if slug not in BIO_OV:
        return cur
    if slug in BIO_OLD:
        w = _bio_words(cur)
        if w:
            to_new = _bio_sim(w, _bio_words(BIO_OV[slug]))
            to_old = max([_bio_sim(w, _bio_words(o)) for o in BIO_OLD[slug]] or [0])
            if 0.8 <= to_new < 0.97 and to_new > to_old + 0.05:
                print(f"people.json: the bio for {slug} was edited in WordPress from the current version ({where}); using the WordPress text")
                return cur
            if to_new < 0.97 and to_old < 0.995 and (slug, where) not in _bio_said:
                _bio_said.add((slug, where))
                print(f"people.json: WordPress has a different bio for {slug} that is not based on the current version ({where}); kept the hand-set bio")
    return BIO_OV[slug]
for _p in people:
    _p["bio"] = _hand_bio(_p.get("slug"), _p.get("bio"), "author page")
for _b in final:
    for _sec in _b.get("about") or []:
        for _pt in _sec.get("parts", []):
            if _pt.get("person"):
                _pt["html"] = _hand_bio(_pt["person"], _pt.get("html"), _b["slug"])

out = f"{REPO}/src/_data"
json.dump(final, open(f"{out}/books.json", "w"), ensure_ascii=False, separators=(",", ":"))
json.dump(people, open(f"{out}/people.json", "w"), ensure_ascii=False, separators=(",", ":"))
json.dump(subjects, open(f"{out}/categories.json", "w"), ensure_ascii=False, indent=1)
json.dump(legacy, open(f"{out}/legacy.json", "w"), ensure_ascii=False, indent=0)
json.dump(stats, open(f"{out}/catalog.json", "w"), ensure_ascii=False, indent=1)
# picker.json feeds the search boxes in the editor at /admin/: every book and author, by a label a person would recognise.
picker = {"books": [{"slug": r["slug"], "label": r["title"] + (", by " + r["author"] if r["author"] else "") + ("" if r["lang"] == "en" else f" ({r['langName']})")} for r in sorted(final, key=lambda r: strip_accents(r["title"]).lower())],
          "people": [{"slug": p["slug"], "label": p["name"]} for p in people if p["listed"]],
          "subjects": [{"name": s["name"]} for s in subjects]}
json.dump(picker, open(f"{out}/picker.json", "w"), ensure_ascii=False, indent=0)
# search.json: people is [slug, name, sort key, title count, photo path]; a book's "p" lists positions in that array.
search = {"v": 2, "people": [[p["slug"], p["name"], p["sort"], p["count"], p["photo"] or ""] for p in listed_people], "books": index}
json.dump(search, open(f"{REPO}/src/search.json", "w"), ensure_ascii=False, separators=(",", ":"))
for f in ("books.json", "people.json"):
    print(f, round(os.path.getsize(f"{out}/{f}") / 1e6, 2), "MB")
print("search.json", round(os.path.getsize(f"{REPO}/src/search.json") / 1e3), "KB")
print(stats)
print("subjects:", [(s["name"], s["count"]) for s in subjects])
print("with editions:", len([r for r in final if r["editions"]]), "| with tone:", len([r for r in final if r["tone"]]))
# small square thumbnails for the author directory and search suggestions (shown at 34 to 36px)
from PIL import Image
tdir = f"{REPO}/src/images/authors/thumbs"
os.makedirs(tdir, exist_ok=True)
made = 0
for fn in sorted(keep_files):
    src = f"{REPO}/src/images/authors/{fn}"; dst = f"{tdir}/{fn}"
    if not os.path.isfile(src) or (os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src)):
        continue
    im = Image.open(src).convert("RGB"); side = min(im.size)
    box = ((im.width - side) // 2, 0 if im.height > im.width else (im.height - side) // 2)
    im = im.crop((box[0], box[1], box[0] + side, box[1] + side)).resize((96, 96), Image.LANCZOS)
    im.save(dst, quality=82, optimize=True); made += 1
for fn in set(os.listdir(tdir)) - keep_files:
    os.remove(f"{tdir}/{fn}")
print("thumbnails written:", made)

# orphan photo files
allf = {f for f in os.listdir(f"{REPO}/src/images/authors") if os.path.isfile(f"{REPO}/src/images/authors/{f}")}
print("author photo files:", len(allf), "used:", len(keep_files), "unused:", len(allf - keep_files))
json.dump(sorted(allf - keep_files), open("unused_photos.json", "w"))
