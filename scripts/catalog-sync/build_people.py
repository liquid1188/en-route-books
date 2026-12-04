"""Step 5. One record per person across the whole catalog: display name, roles, bio, links, and the books they worked on."""
import pickle, json, re, html, collections, os, sys
from erparse import *
from erfinal import *
from build_common import render_blocks
from erbook import JUNK_IMG as JUNK

from paths import REPO, here
OV = json.load(open(here("overrides.json")))
books = pickle.load(open("books1.pkl", "rb"))
# The first draft of the site: its author addresses, photo files and links. Old addresses redirect; photos and links carry over.
old_authors = json.load(open(here("first-draft-authors.json")))
FIRST_NAMES = OV["people"].get("firstNames", {})   # names a bio uses that the byline does not, by person slug
ALIAS = OV["people"]["aliases"]; DISPLAY = OV["people"]["display"]; ORGS = set(OV["people"]["orgs"]); DROP = set(OV["people"]["drop"])
PRIMARY = ("author", "editor", "with", "translator", "illustrator", "compiler")
ROLE_LABEL = {"author": "by", "editor": "edited by", "illustrator": "illustrated by", "translator": "translated by", "foreword": "foreword by", "preface": "preface by",
              "afterword": "afterword by", "introduction": "introduction by", "commentary": "commentary by", "with": "with", "compiler": "compiled by",
              "translation editor": "translation edited by", "narrator": "narrated by", "photographer": "photographs by"}
ROLE_NOUN = {"author": "Author", "editor": "Editor", "illustrator": "Illustrator", "translator": "Translator", "foreword": "Foreword", "preface": "Preface", "afterword": "Afterword",
             "introduction": "Introduction", "commentary": "Commentary", "with": "Co-author", "compiler": "Compiler", "translation editor": "Translation editor", "narrator": "Narrator", "photographer": "Photographer"}


def canon(name):
    k = person_key(name)
    return ALIAS.get(k, k)


def slugify(s):
    s = strip_accents(s).lower()
    return re.sub(r"(^-|-$)", "", re.sub(r"[^a-z0-9]+", "-", s))


# ---------- gather ----------
P = {}
for b in books:
    cl = []
    for n, r in b["_contribs"]:
        k = canon(n)
        if k in DROP or not k:
            continue
        p = P.setdefault(k, {"key": k, "names": collections.Counter(), "books": [], "latest": {}})
        p["names"][n] += 1
        p["latest"][n] = max(p["latest"].get(n, ""), b["added"])
        p["books"].append((b["slug"], r, b["added"]))
        cl.append({"key": k, "as": n, "role": r})
    b["_cl"] = cl

# ---------- display names ----------
def strip_title(n):
    base = re.sub(r"\([^)]*\)", "", n)
    parts = [x.strip() for x in base.split(",")]
    core = parts[0]
    hon = ""
    for _ in range(4):
        m = HONORIFIC_RX.match(core)
        if m and len(core[m.end():].split()) >= 1:
            hon += core[:m.end()]; core = core[m.end():]
        else:
            break
    post = [x for x in parts[1:] if x]
    return hon.strip(), core.strip(), post


for k, p in P.items():
    if k in DISPLAY:
        disp = DISPLAY[k]
    else:
        # most used form; ties -> most recent
        disp = sorted(p["names"].items(), key=lambda kv: (-kv[1], -len(kv[0]) if False else 0, [-ord(c) for c in p["latest"][kv[0]]]))[0][0]
        best = max(p["names"].values())
        tied = [n for n, c in p["names"].items() if c == best]
        if len(tied) > 1:
            disp = sorted(tied, key=lambda n: (p["latest"][n], len(n)), reverse=True)[0]
        # if the house usually credits a title (Fr., Dr., Sr.) prefer the commonest titled form
        titled = {n: c for n, c in p["names"].items() if HONORIFIC_RX.match(n)}
        if titled and not HONORIFIC_RX.match(disp) and sum(titled.values()) >= best:
            disp = sorted(titled, key=lambda n: (titled[n], p["latest"][n], len(n)), reverse=True)[0]
        # trim very long credential tails
        hon, core, post = strip_title(disp)
        if len(post) > 3:
            disp = (hon + " " + core).strip()
    hon, core, post = strip_title(disp)
    p["name"] = disp
    p["plain"] = core
    p["honorific"] = hon
    p["credentials"] = ", ".join(post)
    p["sort"] = last_name(disp)
    if re.match(r"^(O|Mc|Mac|De|Di|Van|Von|La|Le)$", core.split()[-2] if len(core.split()) >= 2 else ""):
        p["sort"] = " ".join(core.split()[-2:])
    p["org"] = k in ORGS
    if p["org"]:
        p["sort"] = re.sub(r"^The\s+", "", disp)
    p["aliases"] = sorted(n for n in p["names"] if n != disp)
    L = strip_accents(p["sort"])[:1].upper()
    p["letter"] = L if L.isalpha() else "#"

# ---------- slugs ----------
used = {}
for k, p in sorted(P.items()):
    s = slugify(k if not p["org"] else p["name"]) or slugify(p["plain"])
    n = 2
    base = s
    while s in used:
        s = f"{base}-{n}"; n += 1
    used[s] = k; p["slug"] = s

# ---------- old photos / links ----------
old_photo = {}; old_links = {}; old_slug_map = {}
for a in old_authors:
    names = parse_byline("by " + a["name"])
    keys = [canon(n) for n, r in names]
    keys = [k for k in keys if k in P]
    if len(names) == 1 and keys:
        k = keys[0]
        old_slug_map[a["slug"]] = P[k]["slug"]
        if a.get("photo"):
            old_photo.setdefault(k, []).append(a["photo"])
        for l in a.get("links") or []:
            old_links.setdefault(k, [])
            if l not in old_links[k]:
                old_links[k].append(l)
    elif keys:
        old_slug_map[a["slug"]] = P[keys[0]]["slug"]
json.dump(old_slug_map, open("old_author_slugs.json", "w"), indent=0)

# ---------- about sections -> per-person bios ----------
def name_tokens(p):
    t = strip_accents(p["plain"]).lower().replace(".", " ").split()
    t = [x for x in t if len(x) > 1 and x not in ("ii", "iii", "iv", "jr", "sr")]
    return (t[0] if t else ""), (t[-1] if t else "")


bio_cands = collections.defaultdict(list)   # key -> [(updated, primary, html, photo_src)]
for b in books:
    cl = b["_cl"]
    keys = []
    for c in cl:
        if c["key"] not in keys:
            keys.append(c["key"])
    about_out = []
    for a in b["_about"]:
        hd = squash(a["heading"])
        hu = hd.upper()
        role = None
        for rx, r in ((r"ILLUSTRAT|ILUSTRADOR|ARTIST|COVER ART", "illustrator"), (r"EDITOR", "editor"), (r"TRANSLAT|TRADUTTORE|TRADUCTOR|TRADUCCI", "translator"), (r"CONTRIBUT", "contributor"), (r"AUTHOR|AUTOR|AUTEUR|AUTORE|AUTORCE", "author")):
            if re.search(rx, hu):
                role = r; break
        owners_all = [k for k in keys]
        named = None
        hk = canon(re.sub(r"(?i)^about\s+|,\s*(editor|author|illustrator|translator|co-author|co-editor|scultore|sculptor)s?$|^(edited by|cover art by|illustrated by|translated by|foreword by)\s+", "", hd))
        if hk in P and hk in keys:
            named = hk
        role_keys = [c["key"] for c in cl if (c["role"] == role or (role == "author" and c["role"] in ("author", "with")))] if role else []
        role_keys = list(dict.fromkeys(role_keys))
        cap = {squash(im.get("alt", "")).lower() for im in a["imgs"]} | {squash(im.get("title", "")).lower() for im in a["imgs"]} | {"screenshot"}
        blocks = [bl for bl in a["blocks"] if plain(bl["h"]).lower() not in cap or len(plain(bl["h"])) > 60]
        owner = [None] * len(blocks)
        OTHER_RX = re.compile(r"^(?:(?:The |Very |Most |Rt\. )?(?:Rev|Fr|Dr|Sr|Dcn|Deacon|Msgr|Bishop|Archbishop|Cardinal|Prof|Mr|Mrs|Ms|Sister|Brother|Br|Father)\.? )*([A-ZÀ-Ý][\w’'.-]+(?: [A-Z]\.)*(?: (?:de |di |van |von |del |la |le )?[A-ZÀ-Ý][\w’'-]+){1,3}),? (?:[A-Za-z.]{2,10},? ){0,4}(?:\([^)]*\),? )?(?:is|was|has|holds|serves|served|earned|received|currently|teaches|taught|lives|works|writes|grew|studied|entered|joined)\b")
        def other_person(t, k):
            m = OTHER_RX.match(t)
            if not m:
                return False
            nm = strip_accents(m.group(1)).lower()
            f, l = name_tokens(P[k])
            return bool(l) and l not in nm
        if named:
            owner = [named] * len(blocks)
        elif role == "contributor":
            owner = [None] * len(blocks)
        else:
            cur = None
            cand = role_keys or keys
            if len(cand) == 1:
                cur = cand[0]
            for i, bl in enumerate(blocks):
                traw = plain(bl["h"])
                t = strip_accents(traw).lower()[:140]
                hit = None
                for k in keys:
                    f, l = name_tokens(P[k])
                    if l and re.search(r"\b" + re.escape(l) + r"\b", t[:110]) and (not f or f in t[:110] or any(x in t[:110] for x in FIRST_NAMES.get(P[k]["slug"], [])) or len([kk for kk in keys if name_tokens(P[kk])[1] == l]) == 1):
                        # people who share a surname (father and son) are told apart by whose first name comes first
                        fp = t.find(f) if f and re.search(r"\b" + re.escape(f) + r"\b", t[:110]) else -1
                        pos = fp if 0 <= fp < t.find(l) else t.find(l)
                        if hit is None or pos < hit[0]:
                            hit = (pos, k)
                # a paragraph that opens with "He" or "She" goes on about the person before it, even when it names someone else
                cont = cur is not None and i > 0 and re.match(r"(he|she|his|her)\b", t)
                # a paragraph that still names the person it is about, and mentions someone else mid-sentence ("the eldest daughter of Dr. Randy Colver, Cathy writes"), stays with that person
                kin = hit and cur and hit[1] != cur and not re.fullmatch(r"(?:(?:the|very|most|rt|rev|fr|dr|sr|dcn|deacon|msgr|bishop|archbishop|cardinal|prof|mr|mrs|ms|sister|brother|br|father)\.?\s+)*", t[:hit[0]]) and any(x and re.search(r"\b" + re.escape(x) + r"\b", t) for x in name_tokens(P[cur]))
                if hit and hit[0] < 70 and not cont and not kin:
                    cur = hit[1]
                elif cur and other_person(traw, cur):
                    cur = None
                owner[i] = cur
        # images -> owners
        photos = {}
        for im in a["imgs"]:
            if JUNK.search(im["src"].split("/")[-1]):
                continue
            bi = im.get("blk")
            ow = None
            if bi is not None and len(blocks):
                ow = owner[min(bi, len(blocks) - 1)]
            if ow is None and len(set(o for o in owner if o)) == 1:
                ow = next(o for o in owner if o)
            photos.setdefault(ow, im)
        # group consecutive blocks by owner
        groups = []
        for i, bl in enumerate(blocks):
            if groups and groups[-1][0] == owner[i]:
                groups[-1][1].append(bl)
            else:
                groups.append([owner[i], [bl]])
        label = hd.title() if hd.isupper() else hd
        label = re.sub(r"\bThe\b", "the", label); label = label[:1].upper() + label[1:]
        label = label.replace("’S", "’s")
        sec = {"label": label, "parts": []}
        for ow, bls in groups:
            h = render_blocks(bls)
            if not plain(h):
                continue
            part = {"html": h}
            if ow:
                part["person"] = ow
                im = photos.get(ow)
                if im:
                    part["_img"] = im
                primary = any(c["key"] == ow and c["role"] in ("author", "editor", "with") for c in cl)
                solo = len([c for c in cl if c["role"] in ("author", "editor", "with")]) == 1
                f_, l_ = name_tokens(P[ow])
                head = strip_accents(plain(h)).lower()[:160]
                hit = bool(l_) and l_ in head
                bio_cands[ow].append((b["updated"], primary, solo, len(plain(h)), h, (im or {}).get("src"), b["slug"], hit))
            elif None in photos:
                part["_img"] = photos[None]
            sec["parts"].append(part)
        if not sec["parts"] and a["imgs"]:
            pass
        if sec["parts"]:
            about_out.append(sec)
    b["_aboutOut"] = about_out

for k, p in P.items():
    c = bio_cands.get(k) or []
    # prefer books where the person is the sole primary contributor, then most recently updated, then longer text
    ok = [x for x in c if x[3] <= 4200] or c
    named_ok = [x for x in ok if x[7]]
    pool = named_ok or [x for x in ok if x[2] and x[1]]          # name appears up front, else sole primary contributor
    c2 = sorted(pool, key=lambda x: (x[7], x[2], x[1], x[0], x[3]), reverse=True)
    pin = OV["people"].get("bioFrom", {}).get(k)   # book whose About the Author text this person's bio must come from
    if pin and any(x[6] == pin for x in c2): c2 = [x for x in c2 if x[6] == pin] + [x for x in c2 if x[6] != pin]
    p["bio"] = c2[0][4] if c2 else ""
    p["bioFrom"] = c2[0][6] if c2 else ""
    c2 = c2 + [x for x in sorted(c, key=lambda x: (x[2], x[1], x[0]), reverse=True) if x not in c2]
    p["_photoSrcs"] = [x[5] for x in c2 if x[5]]
    p["_oldPhoto"] = (old_photo.get(k) or [None])[0]
    p["links"] = old_links.get(k, [])

pickle.dump({"P": P, "books": books, "ROLE_LABEL": ROLE_LABEL, "ROLE_NOUN": ROLE_NOUN}, open("stage2.pkl", "wb"))
st = collections.Counter()
for p in P.values():
    st["people"] += 1; st["bio"] += bool(p["bio"]); st["oldPhoto"] += bool(p["_oldPhoto"]); st["newPhotoCand"] += (not p["_oldPhoto"] and bool(p["_photoSrcs"])); st["noPhoto"] += (not p["_oldPhoto"] and not p["_photoSrcs"]); st["org"] += p["org"]
print(dict(st))
print("old author slugs mapped:", len(old_slug_map), "of", len(old_authors))
multi = sorted(P.values(), key=lambda p: -len(p["books"]))[:25]
for p in multi:
    print(f"  {p['name']:38} slug={p['slug']:28} books={len(set(s for s,_,_ in p['books'])):3} aliases={p['aliases'][:4]}")
