"""Step 8. Rebuild the old site's standing pages (AI policy, courses, workshops and the like) as clean pages here.
Which pages, and their new addresses, are listed under "pages" in overrides.json. Writes src/_data/pages.json."""
import html
import json
import os
import re
import sys
import time
import urllib.request

import paths  # noqa: F401
from paths import WP
from bs4 import BeautifulSoup, Tag
from erparse import inline_html, leaf_blocks, plain, youtube_id, text_of
import cleanup

OV = json.load(open(paths.here("overrides.json")))
CFG = {k: v for k, v in OV.get("pages", {}).items() if isinstance(v, dict)}
OFFLINE = "--offline" in sys.argv
UA = {"User-Agent": "Mozilla/5.0 (catalog sync for En Route redesign)"}
SRC = {"page": {p["slug"]: p for p in json.load(open("raw/pages.json"))}, "post": {p["slug"]: p for p in json.load(open("raw/posts.json"))}}
out_dir = f"{paths.REPO}/src/_data"
books = json.load(open(f"{out_dir}/books.json"))
people = json.load(open(f"{out_dir}/people.json"))
legacy = json.load(open(f"{out_dir}/legacy.json"))
cats = json.load(open(f"{out_dir}/categories.json"))
known = {b["slug"] for b in books}
LINKS = cleanup.Links(known, legacy["books"], {k: v for k, v in OV.get("moved", {}).items() if not k.startswith("_")},
                      {k: "/" + v["route"].strip("/") + "/" for k, v in CFG.items()}, legacy["authors"],
                      [p["slug"] for p in people if p["listed"]], [c["slug"] for c in cats])
os.makedirs("raw/html_pages", exist_ok=True)


def fetch(slug, modified):
    fn = f"raw/html_pages/{slug}.html"; stamp = fn + ".mod"
    if os.path.exists(fn) and (OFFLINE or (os.path.exists(stamp) and open(stamp).read() == modified)):
        return open(fn, encoding="utf-8", errors="ignore").read()
    if OFFLINE:
        return None
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(f"{WP}/{slug}/", headers=UA), timeout=90) as r:
                b = r.read().decode("utf-8", "ignore")
            open(fn, "w", encoding="utf-8").write(b); open(stamp, "w").write(modified)
            return b
        except Exception as e:  # noqa: BLE001
            print("retry", slug, e, file=sys.stderr); time.sleep(2 + 2 * i)
    return open(fn, encoding="utf-8", errors="ignore").read() if os.path.exists(fn) else None


def root_for(slug, rec):
    raw = rec["content"]["rendered"]
    raw = re.split(r'<div[^>]*class="[^"]*et_pb_(?:blog_grid|posts)\b', raw)[0]      # a grid of the latest posts is not page content
    if "[et_pb_" in raw:                      # the API returns page-builder code; read the public page instead
        page = fetch(slug, rec["modified"])
        if page:
            s = BeautifulSoup(page, "lxml")
            for junk in s.select("header, footer, nav, #sidebar, .et_pb_blog_grid, script, style"):
                junk.decompose()
            return s.select_one(".et_builder_inner_content") or s.select_one(".entry-content") or s.select_one("#main-content") or s
        raw = re.sub(r"\[/?et_pb[^\]]*\]", " ", raw)
    doc = BeautifulSoup(raw, "lxml")
    return doc.body or doc


def site_url(u):
    """Files on the old hosts all live on the main domain now."""
    u = (u or "").strip()
    u = re.sub(r"^https?://(sst\.hgs\.mybluehost\.me|www\.enroutebooksandmedia\.com|enroutebooksandmedia\.com)", "https://enroutebooksandmedia.com", u)
    if u.startswith("//"):
        u = "https:" + u
    return u


def link_name(href):
    """A plain name for a link that holds only a picture: the file's name for a download, the site's name otherwise."""
    m = re.match(r"https?://([^/]+)(/[^?#]*)?", href or "")
    host = re.sub(r"^www\.", "", m.group(1)) if m else ""
    path = (m.group(2) or "") if m else ""
    ext = re.search(r"\.(pdf|docx?|pptx?|xlsx?|zip|mp3|epub)$", path, re.I)
    if ext:
        name = re.sub(r"[-_]+", " ", path.rsplit("/", 1)[-1][: -len(ext.group(0))]).strip()
        return f"{name} ({ext.group(1).upper()})" if name else f"Download ({ext.group(1).upper()})"
    if "amazon." in host:
        return "View on Amazon"
    return f"Open {host}" if host else "Open link"


def slugify(t):
    return re.sub(r"(^-|-$)", "", re.sub(r"[^a-z0-9]+", "-", t.lower()))[:60]


def same_title(a, b):
    wa = set(re.findall(r"[a-z]{3,}", a.lower())) - {"the", "and", "for", "with"}; wb = set(re.findall(r"[a-z]{3,}", b.lower())) - {"the", "and", "for", "with"}
    wa = {w.replace("artificial", "ai").replace("intelligence", "ai") for w in wa} | ({"ai"} if re.search(r"\bai\b", a.lower()) else set())
    wb = {w.replace("artificial", "ai").replace("intelligence", "ai") for w in wb} | ({"ai"} if re.search(r"\bai\b", b.lower()) else set())
    return bool(wa and wb) and len(wa & wb) / min(len(wa), len(wb)) >= 0.6


def render(root, title):
    out = []; toc = []; used = set(); audio = []; listbuf = []; ordered = False

    def flush_list():
        nonlocal listbuf, ordered
        if listbuf:
            tag = "ol" if ordered else "ul"
            out.append(f"<{tag}>" + "".join(f"<li>{x}</li>" for x in listbuf) + f"</{tag}>")
        listbuf = []; ordered = False

    def flush_audio():
        nonlocal audio
        if audio:
            out.append('<ul class="tracks">' + "".join(
                f'<li><span class="track-name">{html.escape(t)}</span><audio controls preload="none" src="{html.escape(u, quote=True)}"></audio>'
                f'<a class="track-dl" href="{html.escape(u, quote=True)}" download>Download</a></li>' for t, u in audio) + "</ul>")
        audio = []

    for el, ctx in leaf_blocks(root):
        tag = ctx.get("tag", "p")
        # media first
        media = []
        for fr in el.find_all("iframe"):
            src = site_url(fr.get("src") or fr.get("data-src") or "")
            yid = youtube_id(src)
            if yid:
                # YouTube's own player, loaded as the reader nears it, so one tap plays it on a phone
                media.append(f'<figure class="video"><div class="yt"><iframe src="https://www.youtube-nocookie.com/embed/{yid}?rel=0" title="Video" loading="lazy" '
                             f'allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen referrerpolicy="strict-origin-when-cross-origin"></iframe></div></figure>')
            elif re.search(r"spreaker\.com|vimeo\.com|soundcloud\.com|podbean\.com|anchor\.fm", src):
                media.append(f'<iframe class="embed" src="{html.escape(src, quote=True)}" loading="lazy" title="Player" height="{fr.get("height") or 200}"></iframe>')
            elif src.startswith("http"):
                host = re.sub(r"^https?://(www\.)?", "", src).split("/")[0]
                media.append(f'<p><a href="{html.escape(src, quote=True)}" rel="noopener">Open {html.escape(host)}</a></p>')
        for im in el.find_all("img"):
            src = site_url(im.get("data-src") or im.get("src") or "")
            w = int(re.sub(r"\D", "", str(im.get("width") or "0")) or 0); h = int(re.sub(r"\D", "", str(im.get("height") or "0")) or 0)
            if not src.startswith("http") or (w and w < 60) or re.search(r"(spacer|pixel|emoji|gravatar)", src):
                continue
            alt = html.escape((im.get("alt") or "").replace("_", " ").strip(), quote=True)
            dims = f' width="{w}" height="{h}"' if w and h else ""
            a = im.find_parent("a"); href = site_url(a.get("href")) if a else ""
            linked = bool(href) and not re.search(r"\.(jpe?g|png|gif|webp)(\?|$)", href, re.I)
            if linked and not alt:
                alt = html.escape(link_name(href), quote=True)     # a picture that is a link needs a name to be read out
            img = f'<img src="{html.escape(src, quote=True)}" alt="{alt}" loading="lazy" decoding="async"{dims}>'
            if linked:
                img = f'<a href="{html.escape(href, quote=True)}">{img}</a>'
            cap = im.find_parent(class_=re.compile("wp-caption"))
            capt = text_of(cap.select_one(".wp-caption-text")) if cap and cap.select_one(".wp-caption-text") else ""
            media.append(f"<figure>{img}{'<figcaption>' + html.escape(capt) + '</figcaption>' if capt else ''}</figure>")
        t = inline_html(el, known)
        t = re.sub(r'href="(https?://sst\.hgs\.mybluehost\.me)', 'href="https://enroutebooksandmedia.com', t)
        txt = plain(t)
        # a list item that is just a link to a sound file becomes a player
        m = re.fullmatch(r'\s*(?:<strong>)?<a href="([^"]+\.(?:mp3|m4a|ogg|wav))"[^>]*>(.*?)</a>(?:</strong>)?\s*', t, flags=re.I | re.S)
        if m:
            flush_list(); audio.append((plain(m.group(2)) or "Listen", site_url(m.group(1)))); continue
        flush_audio()
        if ctx.get("li") and txt:
            ordered = ordered or (el.find_parent(["ol", "ul"]) is not None and el.find_parent(["ol", "ul"]).name == "ol")
            listbuf.append(t)
            if media:
                flush_list(); out.extend(media)
            continue
        flush_list()
        if re.fullmatch(r"h[1-6]", tag) and txt:
            if not out and not toc and same_title(txt, title):
                continue
            if txt.isupper() and len(txt) > 3:
                txt = re.sub(r"\b(Of|The|And|In|On|For|To|A|An|By|With|At|From)\b", lambda x: x.group(1).lower(), txt.title().replace("’S", "’s"))
                txt = txt[:1].upper() + txt[1:]
            lvl = 2 if tag in ("h1", "h2") else 3
            if lvl == 2:
                hid = slugify(txt) or "section"; n = 2
                while hid in used:
                    hid = f"{slugify(txt)}-{n}"; n += 1
                used.add(hid); toc.append({"id": hid, "text": txt}); out.append(f'<h2 id="{hid}">{html.escape(txt)}</h2>')
            else:
                out.append(f"<h3>{html.escape(txt)}</h3>")
            out.extend(media); continue
        if txt and not re.fullmatch(r"(?i)(x|close|learn more|read more|click here|\[.*?\])", txt):
            for part in re.split(r"(?:<br>\s*){2,}", t):
                if plain(part):
                    part = re.sub(r"^(<br>\s*)+|(\s*<br>)+$", "", part.strip())
                    out.append(f"<blockquote><p>{part}</p></blockquote>" if ctx.get("quote") else f"<p>{part}</p>")
        out.extend(media)
    flush_list(); flush_audio()
    h = "".join(out).replace("</blockquote><blockquote>", "")
    h = re.sub(r"<p>\s*(<strong>|<em>)?\s*(</strong>|</em>)?\s*</p>", "", h)
    return h, toc


res = []
for old, cfg in CFG.items():
    kind = cfg.get("kind", "page")
    rec = SRC[kind].get(old)
    if not rec:
        print("pages: not found on the old site:", old); continue
    title = cfg.get("title") or html.unescape(rec["title"]["rendered"])
    body, toc = render(root_for(old, rec), title)
    body = LINKS.html(body, "page:" + old)
    route = "/" + cfg["route"].strip("/") + "/"
    words = len(plain(body).split())
    lede = cfg.get("lede", "")
    res.append({"old": old, "route": route, "title": title, "group": cfg.get("group", ""), "back": cfg.get("back", ""), "book": cfg.get("book", ""),
                "lede": lede, "updated": rec["modified"][:10], "words": words, "toc": toc if len(toc) >= 3 else [], "html": body,
                "source": f"https://enroutebooksandmedia.com/{old}/"})
    print(f"pages: {old:32} -> {route:48} {words:5d} words, {len(toc)} sections, {body.count('<figure')} figures, {body.count('<audio')} tracks")
# New pages: any page Sebastian publishes in WordPress after the launch comes over by itself at the same address
# (enroutebooksandmedia.com/<slug>/), unless that address is already taken here, then under /pages/<slug>/.
# Pages from before the launch are only brought over when listed under "pages" in overrides.json.
LAUNCH = OV.get("pagesAutoSince", "2026-11-28")
SKIP = set(OV.get("pagesAutoSkip", []))
taken = {r["route"] for r in res}
for name in os.listdir(f"{paths.REPO}/src"):
    if not name.startswith(("_", ".")):
        taken.add("/" + re.sub(r"\.(njk|md|html|11ty\.js)$", "", name).replace("index", "").strip("/") + "/")
taken |= {"/books/", "/authors/", "/admin/", "/refresh/", "/series/", "/subjects/", "/collections/"}
for slug, rec in SRC["page"].items():
    if slug in CFG or slug in SKIP or rec.get("status", "publish") != "publish" or (rec.get("date") or "") < LAUNCH:
        continue
    title = html.unescape(rec["title"]["rendered"])
    body, toc = render(root_for(slug, rec), title)
    body = LINKS.html(body, "page:" + slug)
    route = f"/{slug}/" if f"/{slug}/" not in taken else f"/pages/{slug}/"
    taken.add(route)
    res.append({"old": slug, "route": route, "title": title, "group": "", "back": "", "book": "", "lede": "",
                "updated": rec["modified"][:10], "words": len(plain(body).split()), "toc": toc if len(toc) >= 3 else [],
                "html": body, "source": f"{WP}/{slug}/", "new": True})
    print(f"pages: new page {slug} -> {route}")
res.sort(key=lambda r: r["route"])
json.dump(res, open(f"{out_dir}/pages.json", "w"), ensure_ascii=False, indent=1)
if LINKS.unplaced:
    print("pages: old links not placed:", list(LINKS.unplaced.items())[:20])
print("pages written:", len(res))
