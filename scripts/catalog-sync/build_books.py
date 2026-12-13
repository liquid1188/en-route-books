"""Step 4. Turn parsed posts into book records: titles, contributors, formats and prices, sections, media. Applies overrides.json."""
import pickle, json, re, html, collections, os, sys
from erparse import *
from erbook import build_praise, unwrap_all, fix_tags, AWARD_RX, SEAL_RX, JUNK_IMG
from erfinal import *

from paths import REPO, here
raw = pickle.load(open("parsed1.pkl", "rb"))
media = json.load(open("raw/media.json"))
midx = build_media_index(media)
old_books = {}        # the first draft once filled in missing authors; overrides.json covers those now
featured = json.load(open(f"{REPO}/src/_data/featured.json"))
curated_awards = {a["slug"]: a["award"] for a in featured["awards"]}

# Posts that are not books (hub pages, courses, author landing pages)
import datetime
RECENT = (datetime.date.today() - datetime.timedelta(days=150)).isoformat()
OV = json.load(open(here("overrides.json")))
NOT_BOOKS = set(OV["skip"])


def split_title(t):
    t = squash(t)
    m = re.match(r"^(.{2,}?[^\s])\s*:\s+(.+)$", t)
    if m and len(m.group(1)) >= 3:
        return m.group(1), m.group(2)
    m = re.match(r"^(.{6,}?)\s+[–—]\s+(.{6,})$", t)
    if m:
        return m.group(1), m.group(2)
    return t, ""


from build_common import render_blocks

# ---- photos on the old page that are not covers or headshots (author with the book, events, letters, pages) ----
_POSTS = {p["slug"]: (p["content"]["rendered"] if isinstance(p.get("content"), dict) else p.get("content") or "") for p in json.load(open("raw/posts.json"))}
_COVER_BASES = set()
for _r in raw.values():
    _c = _r.get("_cover")
    _src = _c.get("src") if isinstance(_c, dict) else _c
    if _src:
        _COVER_BASES.add(re.sub(r"-\d+x\d+(?=\.\w+$)|-scaled(?=\.\w+$)", "", _src.rsplit("/", 1)[-1]).rsplit(".", 1)[0].lower())
_DULL = re.compile(r"(?i)^(screenshot|unnamed|image|img[_ -]?\w*|dsc\w*|photo|\d[\w-]*|attachment.*)$")

def _base(src):
    return re.sub(r"-\d+x\d+(?=\.\w+$)|-scaled(?=\.\w+$)|-rotated(?=\.\w+$)", "", src.rsplit("/", 1)[-1]).rsplit(".", 1)[0].lower()

def _caption(slug, src, title):
    c = _POSTS.get(slug, ""); i = c.find(src.rsplit("/", 1)[-1])
    if i < 0:
        return ""
    after = c[c.find(">", i) + 1:][:1500]
    after = re.split(r"<img|<h[1-6]|et_pb_image|et_pb_button", after)[0]
    after = re.sub(r"<[^>]*$", "", after)
    t = squash(html.unescape(re.sub(r"<[^>]+>", " ", after)))
    t = re.sub(r"\s+([!?.,;:])", r"\1", t)
    t = re.split(r"(?i)\bget your copy|\border (it|your)|\bavailable (now|on)", t)[0].strip()
    if not t or len(t) < 5 or re.match(r"(?i)(listen|click|watch|tap|see) ", t) or (title and t.lower().startswith(title.lower()[:25])):
        return ""
    if len(t) > 180:
        cut = t[:180]; t = cut[:max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? ")) + 1] or ""
    return t

# A picture that links to the author's Patreon or shop on most of the pages it appears on is a promo banner.
# It goes to the same place on every page, even where one page left the link off. Sizes are not always known,
# so this goes by how the picture is used, not by its shape.
_seen_n = collections.Counter(); _linked = {}
for _r in raw.values():
    for _im in _r.get("_images") or []:
        if not _im.get("src"):
            continue
        _k = _base(_im["src"]); _seen_n[_k] += 1
        _l = _im.get("link") or ""
        if re.match(r"(?i)https?://([\w-]+[.])*(patreon|threadless)[.]com/", _l):
            _linked.setdefault(_k, collections.Counter())[_l] += 1
_BANNER_LINK = {k: v.most_common(1)[0][0] for k, v in _linked.items() if sum(v.values()) * 2 >= _seen_n[k]}

MONEYISH = re.compile(r"gofundme\.|paypal\.|py\.pl/|venmo\.|cash\.app|givebutter|donorbox|printify\.", re.I)

def book_photos(slug, r, b):
    own = _base((b.get("cover") or {}).get("src", "")) if isinstance(b.get("cover"), dict) else ""
    shown = json.dumps({k: v for k, v in b.items() if k != "photos"}, default=str).lower()   # already on the page elsewhere
    out, seen = [], set()
    for im in r["_images"]:
        src = im.get("src") or ""; w = im.get("w") or 0
        if not src or src.endswith(".gif"):
            continue
        # a picture in the author's section is a portrait, unless it opens a file (a colouring page, an activity sheet)
        if im.get("where") == "about" and not re.search(r"(?i)\.pdf(\?|$)", im.get("link") or ""):
            continue
        base = _base(src)
        if base in seen or base == own or base in shown or base in _COVER_BASES or re.search(r"(?i)web-cover|cover\b|^default\._|pixel", base) or JUNK_IMG.search(base):
            continue
        if w and w < 200:
            continue
        if im.get("where") == "praise" and w and w < 320:   # small portraits beside endorsements
            continue
        seen.add(base)
        # a banner that only sends the reader to the author's Patreon or shop is a small link card, not a photo
        h = im.get("h") or 0
        link = im.get("link") or _BANNER_LINK.get(base, "")
        m = re.match(r"https?://([^/]+)", link)
        host = re.sub(r"^www[.]", "", m.group(1).lower()) if m else ""
        promo = "Patreon" if host.endswith("patreon.com") else ("Art shop" if host.endswith("threadless.com") and (base in _BANNER_LINK or (w and h and w >= 1.6 * h)) else "")
        if promo:
            if not any(l["url"].rstrip("/") == link.rstrip("/") for l in b["links"]):
                b["links"].append({"label": promo, "url": link, "img": {"src": src, "w": im.get("w"), "h": im.get("h")}})
            continue
        title = squash(html.unescape(im.get("alt") or im.get("title") or ""))
        alt = "" if _DULL.match(title or "x") or re.search(r"[_]|\d{4,}", title) else title
        rec = {"src": src, "w": im.get("w"), "h": im.get("h"), "alt": alt}
        cap = _caption(slug, src, b.get("title") or "")
        if cap:
            rec["caption"] = cap
        if im.get("link"):
            rec["link"] = im["link"]
        out.append(rec)
    out = out[:16]
    # A picture that was itself a link (the cover opening a free PDF, a clipping opening its article) and is not
    # shown as a photo would take its link with it. Keep the link, named for what it opens.
    def _k(u):
        return re.sub(r"^https?://(www\.|wp\.)?", "", html.unescape(u or "").split("#")[0].split("?")[0]).rstrip("/").lower()
    dump = json.dumps({k: v for k, v in b.items() if k != "photos"}, default=str, ensure_ascii=False).replace('\\"', '"')
    have = {_k(h) for h in re.findall(r'href="([^"]+)"', dump)}                       # links readers can already click
    have |= {_k(x.get("url")) for x in (b.get("links") or []) + (b.get("formats") or [])}
    have |= {_k(p.get("link")) for p in out if p.get("link")}
    for im in r["_images"]:
        link = (im.get("link") or "").strip(); src = im.get("src") or ""
        if not link.startswith("http") or re.search(r"(?i)\.(jpe?g|png|gif|webp)(\?|$)", link):
            continue
        key = _k(link)
        if not key or key in have or im.get("where") == "related":
            continue
        pdf = bool(re.search(r"(?i)\.pdf(\?|$)", link))
        fn = src.rsplit("/", 1)[-1]
        if not pdf and (JUNK_IMG.search(_base(src)) or SEAL_RX.search(fn) or store_of(link) or MONEYISH.search(link)
                        or re.search(r"(?i)enroutebooksandmedia\.com/?$|wcatradio\.com/?$|holyapostles\.edu/?$", link)):
            continue
        title = "" if pdf else squash(html.unescape(im.get("alt") or im.get("title") or ""))   # a file is best named by its own name
        if not title or _DULL.match(title) or re.search(r"[_]|\d{4,}", title):
            name = re.sub(r"(?i)\.pdf$", "", link.split("?")[0].rstrip("/").rsplit("/", 1)[-1]) if pdf else ""
            name = re.sub(r"[-_]+", " ", re.sub(r"(?i)[-_ ]?\d{6}\w?$", "", name)).strip()
            title = name or re.sub(r"^www\.", "", re.match(r"https?://([^/]+)", link).group(1))
        label = title + (" (PDF)" if pdf and "pdf" not in title.lower() else "")
        b["links"].append({"label": label, "url": link})
        have.add(key)
    return out



def tidy_review_links(h):
    """'… Click here to read.' with a link labelled 'here' -> '… <a>Read the review</a>'"""
    return h


books = []; skipped = []
for slug, r in raw.items():
    if slug in NOT_BOOKS:
        skipped.append(slug); continue
    old = old_books.get(slug)
    ov = OV["books"].get(slug, {})
    b = {"slug": ov.get("slug", slug), "wpSlug": slug, "wpId": r["wpId"], "url": r["url"], "added": r["added"], "updated": r["updated"]}
    full = ov.get("title") or r["title"]
    # author stuck in the title?
    byline = ov.get("byline") or r["byline"]
    if not byline:
        m = re.match(r"^(.{4,}?)\s+(by|por)\s+((?:Fr\.|Dr\.|Sr\.|Rev\.|Deacon|Bishop|Msgr\.)?\s*[A-Z][^:]{3,70})$", full)
        if m:
            full, byline = m.group(1), f"{m.group(2)} {m.group(3)}"
    if not byline:
        m = re.match(r"^(.*?)(?:,)?\s+((?:authored by|by|ed\. by|edited by|Ed\. by|por|written by)\s+.+)$", r["wpTitle"])
        if m and len(m.group(1)) > 3:
            byline = m.group(2)
    contribs = parse_byline(byline)
    # "Title by Author" where the author is already in the byline
    for n, _r in contribs[:1]:
        m = re.match(r"^(.{4,}?),?\s+(?:by|por)\s+" + re.escape(n.split(",")[0]) + r".{0,12}$", full)
        if m and not ov.get("title"):
            full = m.group(1)
    if not contribs and old and old.get("author") and not re.search(r"(?i)\bby\b|collection|workshop", old["author"]):
        contribs = parse_byline("by " + old["author"]); b["_authorFromOld"] = True
    b["fullTitle"] = full
    b["title"], b["subtitle"] = split_title(full)
    if ov.get("subtitle"):
        b["title"], b["subtitle"] = full, ov["subtitle"]
        full = b["fullTitle"] = full
    b["byline"] = byline
    b["_contribs"] = contribs
    subj = ov.get("subjects") or [s for s in r["subjects"] if s not in ("Uncategorized", "Catholic Special Interests")]
    b["groups"] = [s for s in subj if s in OV["subjectMoves"]]
    b["subjects"] = []
    for s in subj:
        s2 = OV["subjectMoves"].get(s, s)
        if s2 not in b["subjects"]:
            b["subjects"].append(s2)
    b["cover"] = None if ov.get("cover") is False else (ov["cover"] if isinstance(ov.get("cover"), dict) else cover_record(r["_cover"], media, midx))   # a dict = a hand-fixed cover hosted on the site   # "cover": false = the page's first image is not a cover
    # ---- description ----
    desc = [d for d in r["desc"] if plain(d["h"]) and plain(d["h"]).lower() not in (full.lower(), byline.lower(), "testimonials")]
    for s in r["_sections"]:
        if s["kind"] == "desc":
            desc += s["blocks"]
    first = plain(desc[0]["h"]) if desc else ""
    epi = bool(desc) and len(desc) >= 2 and len(first) < 300 and bool(re.match(r"^[“\"«]", first)) and not desc[0].get("li")
    b["desc"] = render_blocks(desc, epigraph=epi)
    # The short blurb is the first real paragraph: not the epigraph, and not a heading that is only a label.
    # A heading is a label when it is in capitals, names contributors, or is not a sentence.
    def label_line(d):
        t = plain(d["h"])
        return bool(re.match(r"h[1-6]$", d.get("tag") or "")) and (t.upper() == t or not re.search(r"[.?!…”\"]$", t)
               or bool(re.match(r"(?i)(contributing authors|contributors|assembled|edited|compiled|translated|by)\b", t)))
    body = [plain(d["h"]) for d in desc[(1 if epi else 0):] if len(plain(d["h"])) > 40 and not label_line(d)]
    blurb = body[0] if body else (first or "")
    if len(blurb) > 230:
        cut = blurb[:230]; cut = cut[:cut.rfind(" ")] if " " in cut else cut
        blurb = cut.rstrip(" ,;:–—-") + "…"
    b["blurb"] = blurb
    alltext = " ".join(plain(d["h"]) for d in desc)
    b["lang"] = ov.get("lang") or (detect_lang(alltext) if alltext else "en")
    b["_descRaw"] = b["desc"]
    if ov.get("dropDesc"):
        b["desc"] = ""; b["blurb"] = ""
    # ---- formats ----
    prices, price_items = parse_prices(r["priceLine"]) if r["priceLine"] else ({}, [])
    fmts = []; seen = set()
    flabels = ov.get("formatLabels", {})
    for f in r["_formats"]:
        if not f["url"]:
            continue
        k = (f["type"], f["url"].rstrip("/"))
        if k in seen:
            continue
        seen.add(k)
        lab = format_label(f["type"], f["url"], f["raw"])
        item = {"type": f["type"], "label": lab, "url": f["url"], "store": f["store"]}
        if f["region"] and f["region"] != "US":
            item["region"] = f["region"]
        if f["type"] in prices and not item.get("region"):
            item["price"] = prices[f["type"]]
        if f["type"] == "preorder":
            raw = squash(f["raw"])
            item["note"] = (raw[:1].upper() + raw[1:].lower().replace("barnes & noble", "Barnes & Noble").replace("amazon", "Amazon")) if len(raw) < 80 else ""
        else:
            q = qualifier(f["raw"], f["type"])
            if q:
                item["note"] = q
                if f["type"] == "free":
                    item["_q"] = q
        for kk, vv in flabels.items():
            if kk in f["url"]:
                item["label"] = vv
        fmts.append(item)
    if not fmts:
        # no purchase buttons: look for retail links in the description that are plainly "buy this book" links
        tkey = re.sub(r"[^a-z0-9]+", "", full.lower())[:18]
        for m in re.finditer(r'<a href="([^"]+)"[^>]*>(.*?)</a>', b["_descRaw"]):
            url, lab = html.unescape(m.group(1)), plain(m.group(2))
            if not re.search(r"amazon\.|amzn\.|a\.co/|barnesandnoble|audible\.|lulu\.com|pothi\.com", url, re.I):
                continue
            lk = re.sub(r"[^a-z0-9]+", "", lab.lower())
            generic = re.search(r"(?i)\b(order|buy|purchase|click here|here|amazon|kindle|paperback|hardback|hardcover|e-?book|get (it|your))\b|訂購|订购|购买|平裝|平装|電子書|电子书", lab)
            if not (generic or (tkey and lk.startswith(tkey[:12]))):
                continue
            typ = "ebook" if re.search(r"(?i)e-?book|kindle|電子書|电子书", lab + " " + url) else ("paperback" if re.search(r"(?i)paperback|平裝|平装", lab) else ("audiobook" if "audible" in url else "buy"))
            if any(f["url"].rstrip("/") == url.rstrip("/") for f in fmts):
                continue
            item = {"type": typ, "label": format_label(typ, url, lab) if typ != "buy" else "Buy", "url": url, "store": store_of(url)}
            for kk, vv in flabels.items():
                if kk in url:
                    item["label"] = vv
            fmts.append(item)
    if not fmts and r.get("paypal_form"):
        fmts.append({"type": "direct", "label": "Order direct", "url": r["url"], "store": "En Route"})
    # links that share a label, store and region need something to tell them apart: fall back to a name from the address
    groups = {}
    for it in fmts:
        groups.setdefault((it["label"], it["store"], it.get("region", "")), []).append(it)
    for g in groups.values():
        if len(g) > 1:
            for it in g:
                if not it.get("note"):
                    n = url_name(it["url"])
                    if n:
                        it["note"] = n
    # A file link whose button does not call it free (a press release, a media kit, a sample chapter, a poster) is an
    # extra, not the book itself. Extras leave the purchase list and join the page's links.
    extras = [it for it in fmts if it["type"] == "free" and it.get("_q")]
    fmts = [it for it in fmts if it not in extras]
    for it in fmts:
        it.pop("_q", None)
    b["_extras"] = [{"label": it["_q"], "url": it["url"]} for it in extras]
    fmts.sort(key=lambda x: (1 if x.get("region") else 0, FORMAT_ORDER.index(x["type"]) if x["type"] in FORMAT_ORDER else 9))
    b["formats"] = fmts
    b["price"] = r["priceLine"]
    types = {f["type"] for f in fmts}
    empty_buttons = [f for f in r["_formats"] if not f["url"]]
    if types and types <= {"free"}:
        b["status"] = "free"
    elif "preorder" in types and not (types - {"preorder"}):
        b["status"] = "forthcoming"
    elif not fmts and (r["forthcoming_img"] or (empty_buttons and r["added"] >= RECENT)):
        b["status"] = "forthcoming"
    elif not fmts:
        b["status"] = "inquire"
    else:
        b["status"] = "available"
    # ---- sections ----
    praise = []; about = []; reviews = []; more = []; contents = ""
    for si, s in enumerate(r["_sections"]):
        k = s["kind"]
        if k in ("related", "desc", "blank"):
            continue
        simgs = [im for im in r["_images"] if im.get("sec") == si and im.get("src")]
        if k == "praise":
            praise += build_praise(s["blocks"])
        elif k == "about":
            about.append({"heading": s["heading"], "blocks": s["blocks"], "imgs": simgs})
        elif k == "reviews":
            for bl in s["blocks"]:
                reviews.append({"html": bl["h"]})
        elif k == "review_by":
            h = render_blocks(s["blocks"])
            if plain(h):
                reviews.append({"title": squash(s["heading"]).title().replace(" By ", " by ").replace("Testimonio Por", "Testimonio por"), "html": h, "long": True})
        elif k == "contents":
            contents += render_blocks(s["blocks"])
        else:
            h = render_blocks(s["blocks"])
            imgs = [{"src": im["src"], "w": im.get("w"), "h": im.get("h"), "alt": im.get("alt", "")} for im in simgs if not JUNK_IMG.search(im["src"].split("/")[-1])]
            if plain(h) or imgs or k == "toggle":
                more.append({"kind": k, "heading": squash(s["heading"]), "html": h, **({"imgs": imgs} if imgs else {}), "_si": si})
    b["praise"] = praise
    b["_about"] = about
    b["reviews"] = reviews
    b["contents"] = contents
    b["_more"] = more
    # ---- embeds ----
    vids = []; audio = []; embeds = []; elinks = []
    for raw_html, where, heading in r["_embeds_raw"]:
        if where == "related":
            continue
        v, a, e, l = extract_embeds(raw_html, where, heading)
        for x in v:
            if where == "toggle" and heading:
                x["title"] = heading
            if x not in vids and not any(y.get("id") and y.get("id") == x.get("id") for y in vids):
                vids.append(x)
        for x in a:
            if not any(y.get("url") == x.get("url") for y in audio):
                audio.append(x)
        for x in e:
            if x not in embeds:
                embeds.append(x)
        elinks += l
    b["videos"] = vids; b["audio"] = audio; b["embeds"] = embeds
    # ---- links (non-purchase buttons) ----
    links = []
    # A link gathered from a block that also holds a player is nearly always already in the page's text, where
    # its words make sense ("To see all of Tony's books, click here"). Listing it again under Related Links, cut
    # loose from that sentence, leaves readers a row of "Click here" lines. Keep only links the text does not have.
    def _u(u):
        return re.sub(r"^https?://(www\.)?", "", (u or "").split("#")[0]).rstrip("/").lower()
    in_text = {_u(html.unescape(h)) for h in re.findall(r'href="([^"]+)"', json.dumps(
        [b.get("desc"), b.get("_descRaw"), praise, [x["blocks"] for x in about], reviews, contents, more, r["notes"], r["desc"]], ensure_ascii=False).replace('\\"', '"'))}
    elinks = [x for x in elinks if _u(norm_url(x["url"], set(raw))) not in in_text and _u(x["url"]) not in in_text]
    for l in b.pop("_extras", []) + r["links"] + [{"label": x["label"], "url": norm_url(x["url"], set(raw))} for x in elinks]:
        if not l.get("url") or any(l["url"] == y["url"] for y in links):
            continue
        if re.search(r"(?i)enroutebooksandmedia\.com/(ordering|contact)", l["url"]):
            continue
        links.append({"label": squash(l["label"]), "url": l["url"]})
    b["links"] = links
    # ---- notes / honours ----
    notes = []; honors = []
    for nt in r["notes"]:
        t = plain(nt["h"])
        if not t or t.lower() == full.lower():
            continue
        if AWARD_RX.search(t) and len(t) < 260:
            honors.append(nt["h"])
        else:
            notes.append(nt)
    b["_notes"] = notes
    b["honors"] = honors
    b["seals"] = r["seals"][:3]
    if slug in curated_awards:
        b["award"] = curated_awards[slug]
    b["photos"] = book_photos(slug, r, b)
    for ph in b["photos"]:      # a caption that is only a web address (often a recording's file) is not a caption
        if re.match(r"^\s*https?://\S+(\s|$)", ph.get("caption") or ""):
            ph["caption"] = ""
    b["_old"] = bool(old)
    books.append(b)

pickle.dump(books, open("books1.pkl", "wb"))
print("books:", len(books), "skipped:", skipped)
st = collections.Counter()
for b in books:
    st["status:" + b["status"]] += 1; st["lang:" + b["lang"]] += 1
    st["has_contribs"] += bool(b["_contribs"]); st["has_cover"] += bool(b["cover"]); st["cover_set"] += bool(b["cover"] and b["cover"].get("set"))
    st["praise"] += bool(b["praise"]); st["about"] += bool(b["_about"]); st["reviews"] += bool(b["reviews"]); st["videos"] += bool(b["videos"]); st["audio"] += bool(b["audio"])
    st["more"] += bool(b["_more"]); st["contents"] += bool(b["contents"]); st["notes"] += bool(b["_notes"]); st["honors"] += bool(b["honors"]); st["seals"] += bool(b["seals"])
    st["price"] += bool(b["price"]); st["subtitle"] += bool(b["subtitle"]); st["new"] += (not b["_old"])
print(dict(sorted(st.items())))
