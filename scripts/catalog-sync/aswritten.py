"""A book page shown the way its author laid it out.

Most book pages are a description, endorsements and a bio, and the site sorts those into its own sections. A few
pages are a guide the author wrote by hand: a numbered table of contents, then each item in turn with its
recording, video, picture or link right where the text points to it ("click on the audio box below"). Sorting
such a page into Photos, Watch and Listen and Related Links pulls every one of those away from the sentence that
explains it. For a book marked `"asWritten": true` in overrides.json this module rebuilds the page body in its
original order, with the players and pictures in place, and turns each line of the table of contents into a link
that jumps to its item.
"""
import html
import json
import os
import re

from bs4 import BeautifulSoup, NavigableString, Tag

import divi
from erparse import inline_html, plain, text_of, norm_url, youtube_id, embed_provider, classify_button, squash, heading_kind


class EndOfGuide(Exception):
    """Raised at the first standing section (Testimonials, About the Author, other titles...). The guide stops
    there; what follows is ordinary page furniture and keeps its usual place on the page."""

OPEN, CLOSE = "", ""
_SIZES = None
_GONE = set()


def measure(src):
    """Width and height of a picture whose size WordPress did not record, read from the file itself (remembered in
    imgsize.json in the work folder). Knowing it lets the page hold the picture's space before it loads, so a jump
    from the table of contents lands where it should."""
    global _SIZES
    import io
    import urllib.error
    import urllib.request
    if _SIZES is None:
        try:
            _SIZES = json.load(open("imgsize.json"))
        except Exception:
            _SIZES = {}
    if src in _GONE:
        return (0, 0)
    if src not in _SIZES:
        try:
            from PIL import Image
            import paths
            url = re.sub(r"^https?://(?:www\.)?enroutebooksandmedia\.com/wp-content/", paths.WP + "/wp-content/", src)
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (catalog sync for En Route redesign)"})
            with urllib.request.urlopen(req, timeout=40) as r:
                im = Image.open(io.BytesIO(r.read()))
            _SIZES[src] = [im.width, im.height]
        except urllib.error.HTTPError as e:
            if e.code in (404, 410):
                _GONE.add(src)             # the file is no longer there, so the page leaves the picture out;
                return (0, 0)              # asked again each run, in case it is put back
            else:
                return (None, None)        # a passing fault: try again next run
        except Exception:
            return (None, None)
        try:
            json.dump(_SIZES, open("imgsize.json", "w"))
        except Exception:
            pass
    return tuple(_SIZES[src]) if _SIZES[src] else (None, None)
BLOCKS = {"p", "div", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "hr", "table", "tbody",
          "thead", "tr", "td", "th", "section", "article", "figure", "figcaption", "center", "pre", "dl", "dt", "dd"}
MEDIA = ["iframe", "audio", "video", "img"]
ITEM = re.compile(r"^\W{0,3}item\s*#?\s*(\d{1,2})(?!\d)", re.I)


def _key(s):
    return re.sub(r"[^a-z0-9]+", "", (s or "").lower())


def _base(u):
    return re.sub(r"-\d+x\d+(?=\.\w+$)", "", (u or "").split("?")[0].split("/")[-1]).lower()


def root_for(post):
    """The page's content as Divi would draw it (same choice parse.py makes)."""
    c = post["content"]["rendered"]
    fn = f"raw/html/{post['slug']}.html"
    saved = open(fn, encoding="utf-8", errors="ignore").read() if os.path.exists(fn) else ""
    if "et_pb_" in saved and ("[et_pb_" in c or "et_pb_" not in c):
        s = BeautifulSoup(saved, "lxml")
        return s.select_one(".et_builder_inner_content") or s.select_one(".entry-content") or s
    if divi.is_divi(c):
        return BeautifulSoup(divi.render(c), "lxml").select_one(".et_builder_inner_content")
    return BeautifulSoup(c, "lxml")


class Flow:
    def __init__(self, known_slugs, sizes, cover_src, covers, title):
        self.known = known_slugs
        self.sizes = sizes                 # image address -> (w, h)
        self.cover = _base(cover_src)
        self.covers = covers               # cover file name -> slug of the book it belongs to
        self.title = _key(title)
        self.out = []
        self.title_at = None               # where in `out` the page's own title stood

    # ---- pictures and players ----
    def media_html(self, m, link=""):
        name = m.name.lower()
        if name == "img":
            src = (m.get("src") or m.get("data-src") or "").strip()
            if not src or src.startswith("data:"):
                return ""
            base = _base(src)
            w, h = self.sizes.get(src.split("?")[0], (None, None))
            try:
                w = w or int(m.get("width") or 0) or None; h = h or int(m.get("height") or 0) or None
            except ValueError:
                pass
            if src.startswith("http://") and measure("https://" + src[7:])[0]:
                src = "https://" + src[7:]     # the secure address works, and browsers hold back the other
            mw, mh = measure(src)              # looks at the file itself, once (remembered between runs)
            if (mw, mh) == (0, 0):
                return ""                      # the picture's file is gone
            if not (w and h):
                w, h = mw, mh
            if w and h and (w < 40 or h < 40):
                return ""                      # spacers and tracking dots
            other = self.covers.get(base)
            if other and not link:
                link = f"/books/{other}/"
            # with its size known, the picture's space is held before it loads, so a jump from the table of
            # contents lands where it should (shown at most 380px tall)
            dims = f' width="{w}" height="{h}" style="width:min(100%,{round(min(w, 380 * w / h))}px)"' if w and h else ""
            small = " small" if (other or (w and w <= 320)) else ""
            img = f'<img src="{html.escape(src, quote=True)}" alt="{html.escape(squash(m.get("alt") or ""), quote=True)}" loading="{'lazy' if dims else 'eager'}" decoding="async"{dims}>'
            if not link and not (w and w <= 320):
                link = src                  # a picture with no link of its own opens at full size
            if link:
                ext = "" if link.startswith("/") else ' rel="noopener"'
                img = f'<a href="{html.escape(link, quote=True)}"{ext}>{img}</a>'
            return f'<figure class="flow-img{small}">{img}</figure>'
        if name == "iframe":
            src = m.get("src") or m.get("data-src") or ""
            if src.startswith("//"):
                src = "https:" + src
            yid = youtube_id(src)
            if yid:
                return (f'<div class="yt"><iframe src="https://www.youtube-nocookie.com/embed/{yid}?rel=0" title="Video" loading="lazy" '
                        'allow="accelerometer; encrypted-media; gyroscope; picture-in-picture; web-share" allowfullscreen '
                        'referrerpolicy="strict-origin-when-cross-origin"></iframe></div>')
            prov = embed_provider(src)
            if not prov or prov in ("facebook", "linkedin"):
                return ""
            if prov == "spreaker":
                mm = re.search(r"(episode_id|show_id)=(\d+)", src)
                return self.spreaker(mm.group(1), mm.group(2), m.get("title") or "") if mm else ""
            return f'<div class="flow-embed"><iframe class="embed {prov}" src="{html.escape(src, quote=True)}" title="{prov.capitalize()} player" loading="lazy" allow="encrypted-media; fullscreen"></iframe></div>'
        if name in ("audio", "video"):
            src = m.get("src") or ""
            if not src:
                s = m.find("source")
                src = (s.get("src") if s else "") or ""
            src = re.sub(r"\?_=\d+$", "", src)
            if not src:
                return ""
            tag = "audio" if name == "audio" or re.search(r"\.(mp3|m4a|wav|ogg)$", src, re.I) else "video"
            return f'<div class="flow-audio"><{tag} controls preload="none" src="{html.escape(src, quote=True)}"></{tag}></div>'
        return ""

    def spreaker(self, kind, num, title):
        if kind == "show_id":
            src = f"https://widget.spreaker.com/player?show_id={num}&amp;theme=light&amp;playlist=show&amp;hide-logo=true"; h = 350
        else:
            src = f"https://widget.spreaker.com/player?episode_id={num}&amp;theme=light&amp;playlist=false&amp;chapters-image=true&amp;hide-logo=true"; h = 200
        return f'<div class="flow-audio"><iframe src="{src}" title="{html.escape(squash(title) or "Audio", quote=True)}" loading="lazy" height="{h}"></iframe></div>'

    # ---- one paragraph-level block, split around anything that plays or shows ----
    def leaf(self, el, tag="p"):
        medias = []

        def swap(target, htm):
            if not htm:
                target.decompose(); return
            medias.append(htm)
            target.replace_with(NavigableString(f"{OPEN}{len(medias) - 1}{CLOSE}"))

        for a in list(el.select("a.spreaker-player")):
            res = a.get("data-resource") or ""
            mm = re.search(r"(episode_id|show_id)=(\d+)", res) or re.search(r"/(episode|show)/(?:[^/]*-)?(\d+)", a.get("href") or "")
            if mm:
                kind = "show_id" if mm.group(1).startswith("show") else "episode_id"
                swap(a, self.spreaker(kind, mm.group(2), a.get("data-title") or text_of(a)))
        for m in list(el.find_all(MEDIA)):
            if m.find_parent(["audio", "video"]) or not m.parent:
                continue
            target, link = m, ""
            if m.name == "img":
                a = m.find_parent("a")
                if a is not None and a is not el and not text_of(a):
                    target, link = a, norm_url(a.get("href"), self.known)
                    if re.search(r"\.(jpe?g|png|gif|webp)(\?|$)", link or "", re.I):
                        link = ""          # a picture that only opens itself larger
            swap(target, self.media_html(m, link))
        h = inline_html(el, self.known)
        stack = []                          # inline tags open at a split, reopened on the far side
        for i, part in enumerate(re.split(f"{OPEN}(\\d+){CLOSE}", h)):
            if i % 2:
                self.out.append(medias[int(part)]); continue
            piece = "".join(stack) + part
            for t in re.finditer(r"<(/?)(em|strong|a|sup|sub)\b[^>]*>", part):
                if t.group(1):
                    for j in range(len(stack) - 1, -1, -1):
                        if stack[j].startswith("<" + t.group(2)):
                            del stack[j]; break
                else:
                    stack.append(t.group(0))
            piece += "".join("</" + re.match(r"<(\w+)", s).group(1) + ">" for s in reversed(stack))
            piece = re.sub(r"^(\s|<br>)+|(\s|<br>)+$", "", piece)
            if plain(piece):
                self.out.append(f"<{tag}>{piece}</{tag}>")

    def heading(self, el):
        t = text_of(el)
        if not t:
            return
        name = el.name.lower()
        if name in ("h1", "h2") or (name in ("h3", "h4") and len(t) < 70 and t.upper() == t and re.search(r"[A-Z]{4}", t)):
            if heading_kind(t)[0] in ("related", "praise", "reviews", "review_by", "about", "media", "awards"):
                raise EndOfGuide(t)
        k = _key(t)
        if self.title and k and (k.startswith(self.title[:max(10, len(self.title) // 2)]) or self.title.startswith(k)):
            if self.title_at is None:
                self.title_at = len(self.out)
            return                              # the page's own title, already at the top of the page
        if len(t) > 90 or ITEM.match(t):
            self.leaf(el, "p")
            if self.out and self.out[-1].startswith("<p>") and "<strong>" not in self.out[-1]:
                self.out[-1] = "<p><strong>" + self.out[-1][3:-4] + "</strong></p>"
            return
        self.leaf(el, "h3" if el.name.lower() in ("h1", "h2", "h3") else "h4")

    def blocks(self, el):
        buf = []

        def flush():
            if buf:
                w = BeautifulSoup("<p></p>", "lxml").p
                for n in buf:
                    w.append(n.extract() if isinstance(n, Tag) else NavigableString(str(n)))
                if text_of(w) or w.find(MEDIA) or w.select("a.spreaker-player"):
                    self.leaf(w)
                buf.clear()

        for c in list(el.children):
            if isinstance(c, NavigableString):
                if type(c) is NavigableString and str(c).strip():
                    buf.append(c)
                continue
            if not isinstance(c, Tag):
                continue
            name = c.name.lower()
            if name in ("script", "style", "noscript", "form", "svg"):
                continue
            if name not in BLOCKS:
                if name == "br" and not buf:
                    continue
                buf.append(c); continue
            flush()
            if name == "hr":
                self.out.append("<hr>")
            elif name in ("ul", "ol"):
                self.out.append(f"<{name}>")
                for li in c.find_all("li", recursive=False):
                    n = len(self.out)
                    self.leaf(li, "li")
                    # pictures and players that sat inside the item stay inside it
                    got = self.out[n:]; del self.out[n:]
                    body = "".join(g[4:-5] if g.startswith("<li>") else g for g in got)
                    if body:
                        self.out.append(f"<li>{body}</li>")
                self.out.append(f"</{name}>")
            elif name in ("h1", "h2", "h3", "h4", "h5", "h6"):
                self.heading(c)
            elif name == "blockquote":
                self.out.append("<blockquote>"); self.blocks(c); self.out.append("</blockquote>")
            elif any(isinstance(d, Tag) and d.name.lower() in BLOCKS for d in c.descendants):
                self.blocks(c)
            else:
                self.leaf(c)
        flush()


def _jump_links(h):
    """Make "Item 04 ..." lines in the opening list jump to the paragraph where item 4 starts."""
    # an item that starts part-way through a paragraph (after a line break) gets a paragraph of its own
    h = re.sub(r"<br>\s*((?:<strong>\s*)?(?:<em>\s*)?Item\s*#?\s*\d{1,2}(?!\d))", r"</p><p>\1", h, flags=re.I)
    m = re.search(r"<(ul|ol)>(?:(?!</\1>).)*?<li>\W{0,3}(?:<strong>)?\s*Item\s*#?\s*\d", h, flags=re.I | re.S)
    if not m:
        return h
    start = m.start(); end = h.find(f"</{m.group(1)}>", start)
    toc, rest = h[start:end], h[end:]
    ids = {}

    def target(mm):
        t = plain(mm.group(3))
        it = ITEM.match(t)
        if not it:
            return mm.group(0)
        n = int(it.group(1))
        if n in ids:
            return mm.group(0)
        ids[n] = f"item-{n:02d}"
        back = '<p class="flow-top"><a href="#flow-toc">Back to the table of contents</a></p>' if len(ids) > 1 else ""
        return f'{back}<{mm.group(1)} id="{ids[n]}" class="flow-item">{mm.group(3)}</{mm.group(1)}>'
    rest = re.sub(r"<(p|h3|h4)(\s[^>]*)?>((?:(?!</\1>).)*)</\1>", target, rest, flags=re.S)
    if len(ids) < 3:
        return h

    def entry(mm):
        body = mm.group(1)
        it = re.match(r"(\s*(?:<strong>\s*)?)(Item\s*#?\s*(\d{1,2}))(?!\d)", body, flags=re.I)
        if not it or int(it.group(3)) not in ids:
            return mm.group(0)
        return f'<li>{it.group(1)}<a class="flow-jump" href="#{ids[int(it.group(3))]}">{it.group(2)}</a>{body[it.end():]}</li>'
    toc = re.sub(r"<li>((?:(?!</li>).)*)</li>", entry, toc, flags=re.S)
    toc = re.sub(r"^<(ul|ol)>", r'<\1 id="flow-toc" class="flow-toc">', toc)
    if rest.count('id="item-'):
        rest += '<p class="flow-top"><a href="#flow-toc">Back to the table of contents</a></p>'
    return h[:start] + toc + rest


def build(post, known_slugs, media, cover_src, covers, title):
    """The page body as one piece of HTML, in the order the author wrote it."""
    root = root_for(post)
    # the grid of other books at the foot of the page, and the line that introduces it, are the site's own rows now
    for g in root.select(".et_pb_blog_grid_wrapper, .et_pb_posts, .et_pb_blog_grid, .et_pb_shop"):
        prev = g.find_previous_sibling(class_="et_pb_module")
        if prev is None and g.parent is not None:
            prev = g.parent.find_previous(class_="et_pb_text")
        if prev is not None and len(text_of(prev)) < 90 and not prev.find(MEDIA):
            prev.decompose()
        g.decompose()
    for g in root.select("style, noscript"):
        g.decompose()
    for g in root.find_all("script"):
        g.decompose()
    sizes = {}
    for m in (media or {}).values():
        if m.get("src"):
            sizes[m["src"].split("?")[0]] = (m.get("w"), m.get("h"))
        for s in (m.get("sizes") or {}).values():
            sizes[s[0].split("?")[0]] = (s[1], s[2])
    f = Flow(known_slugs, sizes, cover_src, covers, title)
    mods = [m for m in root.select(".et_pb_module") if not m.find_parent(class_="et_pb_module")] or [root]
    for m in mods:
        cls = " ".join(m.get("class") or [])
        if "et_pb_toggle" in cls or "et_pb_accordion" in cls:
            break                           # fold-out sections are not part of the guide
        if "et_pb_image" in cls:
            img = m.find("img")
            if img is None or _base(img.get("src")) == f.cover:
                continue                    # this book's own cover is already beside the text
            a = img.find_parent("a")
            f.out.append(f.media_html(img, norm_url(a.get("href"), known_slugs) if a else ""))
        elif "et_pb_button" in cls:
            a = m.find("a")
            if a is None:
                continue
            kind, _ = classify_button(text_of(a), (a.get("href") or "").strip())
            url = "/institutions/" if kind == "bulk" else norm_url(a.get("href"), known_slugs)
            if url:
                ext = "" if url.startswith("/") else ' rel="noopener"'
                f.out.append(f'<p><a class="btn ghost small" href="{html.escape(url, quote=True)}"{ext}>{html.escape(text_of(a).capitalize() if text_of(a).isupper() else text_of(a))}</a></p>')
        elif "et_pb_divider" in cls:
            continue
        else:
            try:
                f.blocks(m.select_one(".et_pb_text_inner") or m.select_one(".et_pb_code_inner") or m)
            except EndOfGuide:
                break
    # What stood before the title (on these pages, a side column of notes, the other volume's cover and links to
    # translations) is kept together as a box. With a table of contents, the box follows it, so the contents are
    # the first thing a visitor sees, as they were beside that column on the original page.
    pre = "".join(x for x in f.out[:f.title_at or 0] if x)
    h = "".join(x for x in f.out[f.title_at or 0:] if x)
    h = _tidy(h); pre = _tidy(pre)
    h = _jump_links(h)
    if pre:
        # the other volume's cover floats beside the notes, so it leads the box
        figs = re.findall(r'<figure class="flow-img small">.*?</figure>', pre, flags=re.S)
        pre = "".join(figs) + re.sub(r'<figure class="flow-img small">.*?</figure>', "", pre, flags=re.S)
        box = f'<aside class="flow-pre">{pre}</aside>'
        cut = h.find("</ul>", h.find('id="flow-toc"')) if 'id="flow-toc"' in h else -1
        h = h[:cut + 5] + box + h[cut + 5:] if cut >= 0 else box + h
    return h


def _tidy(h):
    h = re.sub(r"<a\b[^>]*>(\s|<br>)*</a>", "", h)
    h = re.sub(r"(?:\s|<br>)+((?:</(?:strong|em|a)>)+)(?=</(?:p|li|h3|h4)>)", r"\1", h)
    h = re.sub(r"<(ul|ol)></\1>", "", h)
    h = re.sub(r"(<hr>)+", "<hr>", h)
    # "For more, click here." written once with its link and once without: the bare one gets the same link
    linked = {}
    for m in re.finditer(r"([A-Z][^<>.!?]{2,40}?,? click )(<a\b[^>]*>)here</a>", h):
        linked.setdefault(m.group(1), m.group(2))
    for lead, a in linked.items():
        h = re.sub(re.escape(lead) + r"here(?!</a>)\b", lambda m, lead=lead, a=a: lead + a + "here</a>", h)
    return h
