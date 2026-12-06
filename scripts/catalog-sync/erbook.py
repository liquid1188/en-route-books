"""Turn one En Route post (rendered Divi HTML) into a structured book record."""
import re, html, json
from bs4 import BeautifulSoup, Tag
from erparse import *

DASH = "–—―‒-"
CLOSEQ = "”\"»’'"
AWARD_RX = re.compile(r"(?i)\b(award|winner|medal|finalist|honou?rable mention|first place|second place|third place|seal of approval|book of the year|best[- ]seller|bestseller|#1 new release|#1 best|imprimatur|nihil obstat)\b")
SEAL_RX = re.compile(r"(?i)(seal|award|winner|medal|finalist|badge|cma|cwg|firebird|bookfest|christlit)")
JUNK_IMG = re.compile(r"(?i)(spinningglobe|comingsoon|coming-soon|divider|spacer|arrow|icon|button|paypal|logo|banner|swag|amazon|audible|kindle|qr|placeholder)")
HARD_JUNK = re.compile(r"(?i)(spinningglobe|comingsoon|coming-soon|divider|spacer|arrow|icon|button|paypal|logo|banner|swag|qr|placeholder)")


def module_kind(m):
    cl = " ".join(m.get("class", []))
    for k in ("et_pb_image", "et_pb_button", "et_pb_code", "et_pb_video", "et_pb_toggle", "et_pb_accordion", "et_pb_text", "et_pb_promo",
              "et_pb_blurb", "et_pb_fullwidth_header", "et_pb_heading", "et_pb_divider", "et_pb_audio", "et_pb_social_media_follow",
              "et_pb_newsletter", "et_pb_countdown", "et_pb_fullwidth_menu", "et_pb_space", "et_pb_search", "et_pb_testimonial", "et_pb_cta", "et_pb_gallery", "et_pb_slider"):
        if k in cl:
            return k[6:]
    return "other"


def img_info(img, media_by_url=None):
    src = img.get("src") or img.get("data-src") or ""
    if src.startswith("data:"):
        src = img.get("data-src") or img.get("data-lazy-src") or ""
    m = re.search(r"wp-image-(\d+)", " ".join(img.get("class", [])))
    def num(v):
        try:
            return int(v)
        except Exception:
            return None
    return {"src": src, "w": num(img.get("width")), "h": num(img.get("height")), "id": int(m.group(1)) if m else None,
            "alt": squash(img.get("alt") or ""), "title": squash(img.get("title") or "")}


ABBR = r"(?:Dr|Fr|Sr|St|Sts|Rev|Msgr|Mr|Mrs|Ms|Prof|Ph|Jr|Bp|Abp|Card|Dcn|Br|Mt|vs|No|Vol|Inc|Ltd|Co|Th|Ed|Univ|Dept|Hon|Gen|Col|Capt|Lt|Sgt|Rt|Ven|Most|Very|Mons|Hno|Hna|Pbro|Dra|Lic|Ing|ed|eds|op|cit|[A-Z])"


def looks_sentence(t):
    """True if text reads like prose (has a real sentence break), not like a name/credential line."""
    for m in re.finditer(r"([A-Za-zÀ-ÿ]+)[.!?]\s+[A-ZÀ-Ý“\"]", t):
        if not re.fullmatch(ABBR, m.group(1)):
            # a sentence break followed by a good amount of further text
            if len(t) - m.end() > 45:
                return True
    return False


def split_attribution(h):
    """Split '“quote” – Name, role' into (quote_html, by_html|None)."""
    tagrun = r"(?:\s*</?(?:em|strong|a)(?: [^>]*)?>\s*)*"
    # 1) closing quote followed by a dash
    rx1 = re.compile(r"[" + re.escape(CLOSEQ) + r"]" + tagrun + r"\s*[" + re.escape(DASH) + r"]{1,3}" + tagrun)
    cands = [m for m in rx1.finditer(h)]
    for m in reversed(cands):
        by = h[m.end():]
        if 2 < len(plain(by)) <= 900 and not re.match(r"^\s*[“\"«]", plain(by)):
            q = h[:m.start() + 1]
            q = q + "".join(re.findall(r"</(?:em|strong|a)>", h[m.start() + 1:m.end()]))
            return fix_tags(q), fix_tags(by)
    # 2) sentence end followed by en/em dash (not hyphen)
    rx2 = re.compile(r"[.!?…)\]]" + tagrun + r"\s*[–—―‒]{1,2}" + tagrun)
    cands = [m for m in rx2.finditer(h)]
    for m in reversed(cands):
        by = h[m.end():]
        if 2 < len(plain(by)) <= 420 and not looks_sentence(plain(by)):
            q = h[:m.start() + 1] + "".join(re.findall(r"</(?:em|strong|a)>", h[m.start() + 1:m.end()]))
            return fix_tags(q), fix_tags(by)
    # 3) sentence end followed by spaced hyphen(s)
    rx3 = re.compile(r"[.!?…”\"]" + tagrun + r"\s+-{1,2}\s*" + tagrun + r"(?=[A-Z])")
    cands = [m for m in rx3.finditer(h)]
    for m in reversed(cands):
        by = h[m.end():]
        if 2 < len(plain(by)) <= 260:
            q = h[:m.start() + 1] + "".join(re.findall(r"</(?:em|strong|a)>", h[m.start() + 1:m.end()]))
            return fix_tags(q), fix_tags(by)
    # 4) closing quote followed directly by a short name/credential line (no dash)
    rx4 = re.compile(r"[”»]" + tagrun + r"\s+" + tagrun + r"(?=[A-ZÀ-Ý])")
    cands = [m for m in rx4.finditer(h)]
    for m in reversed(cands):
        by = h[m.end():]; pb = plain(by)
        if 4 < len(pb) <= 420 and not looks_sentence(pb) and not re.search(r"[“”«»]", pb) and len(plain(h[:m.start()])) > 40 and re.match(r"^[“«\"]", plain(h)):
            q = h[:m.start() + 1] + "".join(re.findall(r"</(?:em|strong|a)>", h[m.start() + 1:m.end()]))
            return fix_tags(q), fix_tags(by)
    return h, None


def fix_tags(s):
    """Balance simple inline tags after slicing."""
    s = s.strip()
    out = []
    stack = []
    for tok in re.split(r"(<[^>]+>)", s):
        if not tok:
            continue
        m = re.match(r"<(/?)(em|strong|a|sup|sub)\b[^>]*>", tok)
        if m:
            if m.group(1):
                if m.group(2) in stack:
                    while stack:
                        t = stack.pop()
                        out.append(f"</{t}>")
                        if t == m.group(2):
                            break
                # stray close: drop
            else:
                stack.append(m.group(2)); out.append(tok)
        else:
            out.append(tok)
    while stack:
        out.append(f"</{stack.pop()}>")
    s = "".join(out)
    for _ in range(3):
        s = re.sub(r"<(em|strong|a)(?: [^>]*)?>(\s*)</\1>", r"\2", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def unwrap_all(s):
    """If the whole string is wrapped in em/strong, unwrap it (used for attributions)."""
    s = s.strip()
    for _ in range(3):
        m = re.match(r"^<(em|strong)>(.*)</\1>$", s, re.S)
        if m and f"<{m.group(1)}>" not in m.group(2):
            s = m.group(2).strip()
        else:
            break
    s = re.sub(r"^[\s" + re.escape(DASH) + r",;:]+", "", s)
    s = re.sub(r"^(<(?:em|strong)>)[\s" + re.escape(DASH) + r",;:]+", r"\1", s)
    return fix_tags(s)


# a price that ends a paragraph of description: "… Paperback $7.95| Kindle $5.99"
PRICE_TAIL = re.compile(r"((?:Paperback|Hardcover|Hardback|Kindle|eBook|e-Book|Audible|Audiobook|Nook)\s*:?\s*\$\s?\d+(?:[.,]\d\d)?(?:\s*(?:\||,|/|and)?\s*(?:Paperback|Hardcover|Hardback|Kindle|eBook|e-Book|Audible|Audiobook|Nook)\s*:?\s*\$\s?\d+(?:[.,]\d\d)?)*)\s*$", re.I)


def parse_post(post, root, media, known_slugs, cats):
    """root: BeautifulSoup node holding the Divi content."""
    for g in root.select(".et_pb_blog_grid_wrapper, .et_pb_posts, .et_pb_blog_grid, .et_pb_shop, script, style, noscript"):
        if g.name == "script" and "spreaker" in (g.get("src") or ""):
            continue
        g.decompose()
    for f in root.select("form"):
        if not f.find(["input", "select", "textarea", "button"]):
            f.unwrap()          # a form with no fields is a leftover wrapper; its text is ordinary page text
    paypal_form = bool(root.select('form[action*="paypal"]'))
    wp_title = squash(html.unescape(post["title"]["rendered"]))
    b = {"slug": post["slug"], "wpId": post["id"], "url": f"https://enroutebooksandmedia.com/{post['slug']}/",
         "added": post["date"][:10], "updated": post["modified"][:10], "wpTitle": wp_title,
         "subjects": [cats[c] for c in post["categories"] if c in cats]}
    mods = [m for m in root.select(".et_pb_module") if not m.find_parent(class_="et_pb_module")]
    events = []
    for m in mods:
        k = module_kind(m)
        if k == "image":
            img = m.find("img")
            if img:
                a = img.find_parent("a")
                events.append(("image", {**img_info(img), "link": (a.get("href") if a else "")}))
        elif k == "button":
            a = m.find("a")
            if a:
                events.append(("button", {"label": text_of(a), "url": (a.get("href") or "").strip()}))
        elif k in ("code", "video", "audio"):
            events.append(("embed", m))
        elif k in ("toggle", "accordion"):
            for t in (m.select(".et_pb_toggle") if k == "accordion" else [m]):
                ttl = text_of(t.select_one(".et_pb_toggle_title"))
                body = t.select_one(".et_pb_toggle_content")
                events.append(("toggle", {"title": ttl, "node": body}))
        elif k in ("text", "promo", "blurb", "fullwidth_header", "heading", "cta", "testimonial", "other"):
            inner = m.select_one(".et_pb_text_inner") or m
            events.append(("text", inner))
            # videos and audio players pasted into a text block are part of the page too
            if m.find("iframe") or m.select("a.spreaker-player, audio, video"):
                events.append(("embed", m))
            for a in m.select("a.et_pb_button"):
                events.append(("button", {"label": text_of(a), "url": (a.get("href") or "").strip()}))
        # dividers, menus, etc. ignored
    b["_events"] = len(events)
    b["paypal_form"] = paypal_form

    # ---- locate the title ----
    title_idx = None; title_el = None
    for i, (k, v) in enumerate(events):
        if k == "text":
            h = v.select_one("h1.entry-title") or v.select_one(".entry-title")
            if h is not None:
                title_idx, title_el = i, h
                break
    def key(s):
        return re.sub(r"[^a-z0-9]+", "", unicodedata.normalize("NFKD", s.lower()))
    if title_idx is None:
        wk = key(wp_title)
        for i, (k, v) in enumerate(events):
            if k != "text":
                continue
            for h in v.find_all(["h1", "h2"]):
                hk = key(text_of(h))
                if hk and len(hk) > 3 and (wk.startswith(hk) or hk.startswith(wk[:max(8, len(wk) // 2)])) and heading_kind(text_of(h))[0] == "other":
                    title_idx, title_el = i, h
                    break
            if title_idx is not None:
                break
    b["_titleFound"] = title_idx is not None

    # ---- walk ----
    pre_notes = []; desc = []; price_line = ""; byline = ""; title = ""
    buttons = []; images = []; embeds_nodes = []
    sections = []  # each: {kind, heading, blocks:[(html, ctx)], imgs:[]}
    cur = None
    state = "pre" if title_idx is not None else "main"
    desc_open = True

    def add_block_to(target_list, el, ctx):
        h = inline_html(el, known_slugs)
        if not plain(h):
            return
        target_list.append({"h": h, "tag": ctx.get("tag", "p"), "quote": bool(ctx.get("quote")), "li": bool(ctx.get("li"))})

    for i, (k, v) in enumerate(events):
        if k == "text":
            blocks = leaf_blocks(v)
            for el, ctx in blocks:
                tag = ctx.get("tag", "p")
                t = text_of(el)
                # images inside text
                for im in el.find_all("img"):
                    info = img_info(im)
                    info["where"] = cur["kind"] if cur else state
                    info["sec"] = len(sections) - 1 if cur else None
                    info["blk"] = len(cur["blocks"]) if cur else None
                    images.append(info)
                if i == title_idx and title_el is not None and (el is title_el or title_el in el.descendants or el in title_el.descendants):
                    title = text_of(title_el); state = "main"; desc_open = True
                    continue
                if not t:
                    continue
                is_heading = tag in ("h1", "h2") or (tag in ("h3", "h4") and "entry-title" not in " ".join(el.get("class", [])) and len(t) < 70 and t.upper() == t and re.search(r"[A-Z]{4}", t))
                if is_heading and not (i == title_idx and "entry-title" in " ".join(el.get("class", []))):
                    kind, label = heading_kind(t)
                    if kind == "blank":
                        continue
                    # a heading inside the title block that repeats the title or carries the byline
                    if state == "main" and i == title_idx and not byline and (re.match(r"(?i)^(by|authored by|edited by|ed\. by|editors?,|por|par|di|written by|compiled by|translated by)\b", t) or re.match(r"(?i)^eds?\.\s+\S", t)):
                        byline = t; continue
                    if state == "pre" and kind == "other":
                        pre_notes.append({"h": inline_html(el, known_slugs), "tag": "h"}); continue
                    # A line in capitals that opens the description (before any text, price or button) is the book's
                    # tagline, not the start of a new section. Without this the whole description lands in a side section.
                    if state == "main" and kind == "other" and tag in ("h3", "h4") and not desc and not buttons and not price_line and not sections:
                        add_block_to(desc, el, {**ctx, "tag": "h4"}); continue
                    cur = {"kind": kind, "heading": squash(label), "blocks": [], "level": tag}
                    sections.append(cur); state = "section"; desc_open = False
                    continue
                if state == "main" and i == title_idx and "entry-title" in " ".join(el.get("class", [])):
                    # h3.entry-title byline
                    if not byline:
                        byline = t
                    else:
                        byline += " " + t
                    continue
                if state == "pre":
                    add_block_to(pre_notes, el, ctx); continue
                if state == "main":
                    if looks_like_price(t) and not price_line:
                        price_line = t; continue
                    if not byline and not desc and len(t) < 160 and re.match(r"(?i)^(by|authored by|edited by|ed\. by|editors?[,:]|por|par|written by|compiled by|translated by|illustrated by)\b", t):
                        byline = t; continue
                    tail = PRICE_TAIL.search(t) if not price_line else None
                    if tail and tail.start() > 30:
                        price_line = tail.group(1)
                        h = inline_html(el, known_slugs); cut = h.rfind(tail.group(1)[:14])
                        if cut > 0 and plain(h[:cut]):
                            desc.append({"h": h[:cut].rstrip(" |,;"), "tag": ctx.get("tag", "p"), "quote": bool(ctx.get("quote")), "li": bool(ctx.get("li"))})
                            continue
                        price_line = ""        # could not separate it cleanly: leave the paragraph as it is
                    add_block_to(desc, el, ctx); continue
                if state == "section" and cur is not None:
                    add_block_to(cur["blocks"], el, ctx)
        elif k == "image":
            v = dict(v); v["where"] = cur["kind"] if cur else state; v["sec"] = len(sections) - 1 if cur else None; v["blk"] = len(cur["blocks"]) if cur else None; v["module"] = True
            images.append(v)
        elif k == "button":
            v = dict(v); v["where"] = cur["kind"] if cur else state
            buttons.append(v)
        elif k == "embed":
            embeds_nodes.append((v, cur["kind"] if cur else state, cur["heading"] if cur else ""))
        elif k == "toggle":
            blocks = []
            if v["node"] is not None:
                for el, ctx in leaf_blocks(v["node"]):
                    add_block_to(blocks, el, ctx)
                embeds_nodes.append((v["node"], "toggle", v["title"]))
            if v["title"]:
                sections.append({"kind": "toggle", "heading": v["title"], "blocks": blocks, "level": "toggle"})

    # ---- title / byline fallbacks ----
    if not title:
        m = re.match(r"^(.*?)(?:,)?\s+(?:authored by|by|ed\. by|edited by|por|written by)\s+(.+)$", wp_title)
        if m and len(m.group(1)) > 3:
            title = m.group(1).strip(" ,"); byline = byline or ("by " + m.group(2))
        else:
            title = wp_title
    if not byline:
        m = re.match(r"^(.*?)(,)?\s+((?:authored by|by|ed\. by|edited by|Ed\. by|por|written by)\s+.+)$", wp_title)
        if m and key(m.group(1)) and key(title).startswith(key(m.group(1))[:20]):
            byline = m.group(3)
    b["title"] = title
    b["byline"] = squash(byline)

    # ---- cover ----
    # A file named "...cover..." is the cover, unless it is square or wide and comes after an upright image
    # (then it is something else: an album, an advert). Otherwise the cover is the first upright image near the top.
    cover = None
    cands = [im for im in images if im.get("where") in ("pre", "main") and im.get("src")]
    def fname(im):
        return im["src"].split("/")[-1]
    def portraitish(im):
        return bool(im.get("w") and im.get("h") and im["h"] >= im["w"] * 1.15)
    def unknown(im):
        return not (im.get("w") and im.get("h"))
    def named_cover(im):
        n = fname(im)
        return bool(re.search(r"(?i)cover", n)) and not HARD_JUNK.search(re.sub(r"(?i)cover", "", n))
    def junk(im):
        n = fname(im)
        return bool(HARD_JUNK.search(n) or SEAL_RX.search(n))
    def storeish(im):
        return bool(re.search(r"(?i)(amazon|audible|kindle)", fname(im))) and not portraitish(im) and not named_cover(im)
    # Walk the page in order. The first usable image is the cover when it is named as one, is upright, or is
    # square-ish and comes first (children's books are often square). A wide first image is a banner or a photo.
    usable = [im for im in cands if not storeish(im) and (named_cover(im) or not junk(im))]
    for i, im in enumerate(usable):
        squareish = bool(im.get("w") and im.get("h") and im["h"] >= im["w"] * 0.9)
        if named_cover(im) or portraitish(im) or (i == 0 and (unknown(im) or squareish)):
            cover = im; break
    if not cover and post.get("featured_media") and str(post["featured_media"]) in media:
        fm = media[str(post["featured_media"])]
        if not HARD_JUNK.search(fm["src"].split("/")[-1]):
            cover = {"src": fm["src"], "w": fm["w"], "h": fm["h"], "id": post["featured_media"]}
    if not cover:
        for im in cands:
            if not junk(im) and not storeish(im):
                cover = im; break
    if cover and unknown(cover):            # the same file often appears again lower down with its size
        twin = next((im for im in images if im.get("src") == cover["src"] and not unknown(im)), None)
        if twin:
            cover = twin
    b["_cover"] = cover
    b["forthcoming_img"] = any(re.search(r"(?i)coming-?soon", im.get("src", "")) for im in images)
    b["seals"] = [im["src"] for im in images if SEAL_RX.search(im.get("src", "").split("/")[-1]) and (not cover or im["src"] != cover["src"]) and not re.search(r"(?i)cover", im["src"].split("/")[-1])]

    # ---- description ----
    b["desc"] = [d for d in desc]
    b["notes"] = pre_notes
    b["priceLine"] = squash(price_line)

    # ---- buttons ----
    fmts = []; links = []; bulk = False
    for bt in buttons:
        kind, fmt = classify_button(bt["label"], bt["url"])
        if kind == "bulk":
            bulk = True; continue
        url = norm_url(bt["url"], known_slugs)
        if kind == "format":
            fmts.append({"type": fmt, "raw": bt["label"], "url": url, "region": region_of(bt["label"], bt["url"]) , "store": store_of(bt["url"]) if bt["url"] else ""})
        elif kind == "promo":
            continue
        else:
            if url:
                links.append({"label": bt["label"], "url": url, "where": bt["where"]})
    b["_formats"] = fmts
    b["links"] = links
    b["bulk"] = bulk

    # ---- sections ----
    b["_sections"] = sections
    b["_images"] = images
    b["_embeds"] = embeds_nodes
    return b


def build_praise(blocks):
    items = []
    for bl in blocks:
        h = bl["h"]; t = plain(h)
        if not t or re.fullmatch(r"(?i)(tba|tbd|coming soon\.?|forthcoming\.?|testimonials?)", t):
            continue
        # pure attribution line
        if re.match(r"^[" + re.escape(DASH) + r"]{1,3}\s*\S", t) and len(t) < 420 and items and not items[-1].get("by"):
            items[-1]["by"] = unwrap_all(h); continue
        q, by = split_attribution(h)
        if by is not None and len(plain(q)) < 12 and items and not items[-1].get("by"):
            items[-1]["by"] = unwrap_all(by); continue
        it = {"q": q, "by": unwrap_all(by) if by else None, "_quote": bl.get("quote"), "_tag": bl.get("tag")}
        items.append(it)
    # merge: quote without attribution followed by a short non-quote line
    out = []
    i = 0
    while i < len(items):
        it = items[i]
        if it["by"] is None and i + 1 < len(items):
            nx = items[i + 1]; tq = plain(it["q"]); tn = plain(nx["q"])
            if nx["by"] is None and len(tn) < 260 and not re.match(r"^[“\"«‘']", tn) and re.search(r"[”\"»]\s*$", tq) and not re.search(r"[.!?]\s+\S+.*[.!?]$", tn):
                it["by"] = unwrap_all(nx["q"]); out.append(it); i += 2; continue
        # continuation paragraphs of a multi-paragraph quote: open quote w/o close, merge following until attribution
        out.append(it); i += 1
    # merge multi-paragraph quotes: item without by whose text starts with opening quote and lacks closing; next has by
    merged = []
    for it in out:
        if merged and merged[-1]["by"] is None and merged[-1].get("_open"):
            merged[-1]["q"] += "<br><br>" + it["q"]; merged[-1]["by"] = it["by"]
            tq = plain(it["q"])
            merged[-1]["_open"] = it["by"] is None and not re.search(r"[”\"»]\s*$", tq)
            continue
        tq = plain(it["q"])
        it["_open"] = it["by"] is None and bool(re.match(r"^[“\"«]", tq)) and not re.search(r"[”\"»][.]?\s*$", tq) and tq.count("“") > tq.count("”")
        merged.append(it)
    res = []
    for it in merged:
        q = it["q"].strip()
        if not plain(q):
            continue
        res.append({"q": q, "by": it["by"] or ""})
    return res
