"""Parse En Route book pages (Divi-rendered HTML) into structured records."""
import re, html, json, unicodedata
from urllib.parse import urlparse
from bs4 import BeautifulSoup, NavigableString, Tag, Comment

SITE_HOSTS = ("enroutebooksandmedia.com", "www.enroutebooksandmedia.com", "sst.hgs.mybluehost.me")
BLOCK = {"p", "div", "section", "article", "blockquote", "ul", "ol", "li", "h1", "h2", "h3", "h4", "h5", "h6",
         "table", "thead", "tbody", "tr", "td", "th", "figure", "figcaption", "hr", "pre", "center", "header", "footer", "main", "aside", "dl", "dt", "dd"}
ZW = re.compile(r"[​‌‍⁠﻿]")


def squash(s):
    return re.sub(r"\s+", " ", ZW.sub("", (s or "").replace("\xa0", " "))).strip()


def text_of(el):
    return squash(el.get_text(" ", strip=True)) if el is not None else ""


def norm_url(u, known_slugs=None):
    """Tidy a link. Internal links to known book slugs become site-relative /books/slug/."""
    if not u:
        return ""
    u = u.strip()
    if u.startswith("//"):
        u = "https:" + u
    if u.startswith("mailto:") or u.startswith("tel:"):
        return u
    if not re.match(r"https?://", u):
        if u.startswith("/"):
            u = "https://enroutebooksandmedia.com" + u
        else:
            return ""
    p = urlparse(u)
    host = p.netloc.lower()
    if host in SITE_HOSTS:
        path = p.path.strip("/")
        if known_slugs is not None and path in known_slugs:
            return f"/books/{path}/"
        return "https://enroutebooksandmedia.com/" + (path + "/" if path and "." not in path.split("/")[-1] else path) + (("?" + p.query) if p.query else "")
    return u


def inline_html(node, known_slugs=None, strip_links=False):
    """Sanitised inline HTML for a node's children: em, strong, a[href], br, sup, sub only."""
    out = []

    def walk(n):
        for c in n.children:
            if isinstance(c, Comment):
                continue
            if isinstance(c, NavigableString):
                out.append(html.escape(ZW.sub("", str(c).replace("\xa0", " ")), quote=False))
                continue
            if not isinstance(c, Tag):
                continue
            name = c.name.lower()
            if name in ("script", "style", "noscript", "iframe", "svg", "form", "button", "input", "select", "textarea"):
                continue
            if name == "br":
                out.append("<br>")
            elif name in ("em", "i", "cite"):
                out.append("<em>"); walk(c); out.append("</em>")
            elif name in ("strong", "b"):
                out.append("<strong>"); walk(c); out.append("</strong>")
            elif name in ("sup", "sub"):
                out.append(f"<{name}>"); walk(c); out.append(f"</{name}>")
            elif name == "a":
                href = norm_url(c.get("href"), known_slugs)
                if href and not strip_links:
                    ext = "" if href.startswith("/") or href.startswith("mailto:") else ' rel="noopener"'
                    out.append(f'<a href="{html.escape(href, quote=True)}"{ext}>'); walk(c); out.append("</a>")
                else:
                    walk(c)
            elif name == "img":
                continue
            else:
                walk(c)
    walk(node)
    s = "".join(out)
    s = re.sub(r"[ \t\r\n]+", " ", s)
    # tidy empty / redundant tags
    for _ in range(3):
        s = re.sub(r"<(em|strong|sup|sub)>(\s*)</\1>", r"\2", s)
        s = re.sub(r"</(em|strong)>(\s*)<\1>", r"\2", s)
        s = re.sub(r"<a [^>]*>\s*</a>", "", s)
    s = re.sub(r"(<br>\s*)+$", "", s)
    s = re.sub(r"^(\s*<br>)+", "", s)
    s = re.sub(r"\s+(</(?:em|strong|a)>)", r"\1 ", s)
    s = re.sub(r"(<(?:em|strong)>)\s+", r" \1", s)
    s = re.sub(r"\s+([,.;:!?])", r"\1", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    return s


def plain(s):
    """Strip tags from sanitised inline HTML."""
    return squash(html.unescape(re.sub(r"<[^>]+>", " ", s or "")))


def is_block(el):
    return isinstance(el, Tag) and el.name.lower() in BLOCK


def leaf_blocks(root):
    """Yield (element_or_wrapper, ctx) for leaf-level blocks in document order.
    ctx: dict(tag, quote, li, heading, img)."""
    res = []

    def has_block_child(el):
        for d in el.descendants:
            if isinstance(d, Tag) and d.name.lower() in BLOCK:
                return True
        return False

    def emit(el, ctx):
        res.append((el, dict(ctx)))

    def walk(el, ctx):
        # group loose inline content between block children into virtual paragraphs
        buf = []

        def flush():
            if buf:
                wrapper = BeautifulSoup("<p></p>", "lxml").p
                for n in buf:
                    wrapper.append(n.__copy__() if isinstance(n, Tag) else NavigableString(str(n)))
                if text_of(wrapper) or wrapper.find("img"):
                    emit(wrapper, {**ctx, "tag": "p", "loose": True})
                buf.clear()
        for c in list(el.children):
            if isinstance(c, Comment):
                continue
            if isinstance(c, NavigableString):
                if str(c).strip():
                    buf.append(c)
                continue
            if not isinstance(c, Tag):
                continue
            name = c.name.lower()
            if name in ("script", "style", "noscript", "form"):
                continue
            if name in BLOCK:
                flush()
                nctx = dict(ctx)
                if name == "blockquote":
                    nctx["quote"] = True
                if name == "li":
                    nctx["li"] = True
                if name == "hr":
                    continue
                if has_block_child(c):
                    walk(c, nctx)
                else:
                    nctx["tag"] = name
                    if text_of(c) or c.find("img") or c.find("iframe"):
                        emit(c, nctx)
            else:
                if name == "br" and not buf:
                    continue
                buf.append(c)
        flush()
    walk(root, {"quote": False, "li": False})
    return res


# ---------- headings ----------
def heading_kind(t):
    """Classify a section heading. Returns (kind, label)."""
    u = squash(t).upper().strip(" :.!…")
    u = u.replace("’", "'")
    if not u:
        return ("blank", "")
    if (re.match(r"^(OTHER|OTROS|OTRAS|AUTRES|MORE|ALTRI|WEITERE|INNE) ", u)
            or re.match(r"^(CATHOLIC SPIRITUALITY BOOKS|MARY, OUR BLESSED MOTHER|MARIE, NOTRE MÈRE BÉNIE|MARÍA, NUESTRA BENDITA MADRE|MARYJA, NASZA BŁOGOSŁAWIONA MATKA|THE DIANNE AHERN COLLECTION|THE DEACON JAMES KEATING COLLECTION|FAITH AND MORALS|SIGN UP FOR NEWS OF EN ROUTE PUBLICATIONS)$", u)
            or "SWAG SHOP" in u or "TIENDA DE REGALOS" in u or u.startswith("THE HEART OF FIAT") or u.startswith("FOR OTHER TITLES")
            or u.startswith("SERCE FIAT") or u.startswith("EL CORAZÓN DEL AMOR CRUCIFICADO")):
        return ("related", t)
    if re.match(r"^(TESTIMONIO POR|REVIEW BY|RESEÑA DE|RESEÑA POR)\b", u):
        return ("review_by", t)
    if re.match(r"^(TESTIMONIALS?|TESTAMONIALS?|TESTIMONIOS?|TESTIMONIALES|TESTEMUNHOS|TÉMOIGNAGES|TESTIMONIANZE|ŚWIADECTWA|ENDORSEMENTS?|PRAISE|SUPPORTIVE QUOTES|ADVANCE PRAISE|APPROVAZIONI|ELOGIOS( ADICIONALES)?|SYNTHESIS & TESTIMONIALS)\b", u):
        return ("praise", t)
    if re.match(r"^(REVIEWS?|RESEÑAS?|TOP AMAZON REVIEWS|AMAZON REVIEWS|BOOK REVIEWS?|RECENSIONI|BEWERTUNGEN|SCHOLARLY REVIEWS|KIRKUS REVIEWS|THE PRAIRIES BOOK REVIEW|SYNTHESIS AND REVIEW|FROM AMAZON'S WEBSITE)\b", u):
        return ("reviews", t)
    if re.match(r"^(ABOUT THE (AUTHORS?|EDITORS?|ILLUSTRATORS?|TRANSLATORS?|CONTRIBUTORS?|CONTRIBUTING AUTHORS?|ARTIST|NARRATOR|COMPILER|PHOTOGRAPHER|POET)|SOBRE (EL|LA|LOS|O|DEL) (AUTOR|AUTORA|AUTORES|TRADUCTOR|ILUSTRADORA?|TRADUCCIÓN)|ACERCA DEL? (AUTOR|LA AUTORA)|À PROPOS DE L'AUTEUR|SUR L'AUTEUR|SULL'AUTORE|INFORMAZIONI SUL TRADUTTORE|CONTRIBUTORS|CONTRIBUTING AUTHORS|ÜBER DEN (AUTOR|ILLUSTRATOR)|O AUTORCE|O AUTORZE)\b", u):
        return ("about", t)
    if re.match(r"^.{3,60}, (EDITOR|AUTHOR|ILLUSTRATOR|TRANSLATOR|CO-AUTHOR|CO-EDITOR|SCULTORE|SCULPTOR)S?$", u) or (re.match(r"^ABOUT [A-Z][A-Z .'-]{3,40}$", u) and not re.match(r"^ABOUT (THE|THIS) ", u)):
        return ("about", t)
    if re.match(r"^(EDITED BY|COVER ART BY|ILLUSTRATED BY|TRANSLATED BY|FOREWORD BY) ", u):
        return ("about", t)
    if re.match(r"^(AUTHOR INTERVIEWS?|INTERVIEWS?|INTERVERVIEW|WYWIADY|ENTREVISTAS?|IN THE NEWS|NEWS( STORIES| ON THE BOOK)?|.{2,20} IN THE NEWS|GIORNALI|RELATED ARTICLES|ARTICLES?|AUTHOR ARTICLES|ARTICLES BY THE AUTHORS?|ARTÍCULOS|VIDEOS?|BOOK CLUBS?|PODCASTS?|MEDIA|PRESS|EVENTS?|POETRY FEATURED IN|PERSONAL BLOG POSTS|AUDIO|LISTEN|WATCH|PRESENTATIONS?|TALKS?|RESOURCES|QTD\. IN|ANNOUNCEMENT ON)\b", u):
        return ("media", t)
    if re.match(r"^(TABLE OF CONTENTS|CONTENTS( OF THIS BOOK)?|ÍNDICE|CONTENIDO|THE PLAN OF THE BOOK)\b", u):
        return ("contents", t)
    if re.match(r"^(ABOUT THE BOOK|THE BOOK|DESCRIPTION|SYNOPSIS|SUMMARY|ABOUT THIS BOOK|ABOUT THE SERIES|SOBRE EL LIBRO)\b", u):
        return ("desc", t)
    if re.match(r"^(AWARDS?|HONORS?|RECOGNITION)$", u):
        return ("awards", t)
    return ("other", t)


# ---------- buttons ----------
REGIONS = [
    (r"\b(UK|U\.K\.|UNITED KINGDOM|BRITAIN|ENGLAND)\b|amazon\.co\.uk", "UK"),
    (r"\b(AUSTRALIA|AUSTRALIAN)\b|amazon\.com\.au", "Australia"),
    (r"\b(CANADA|CANADIAN)\b|amazon\.ca\b", "Canada"),
    (r"\b(INDIA|POTHI)\b|amazon\.in\b|pothi\.com", "India"),
    (r"\b(IRELAND)\b|amazon\.ie\b", "Ireland"),
    (r"\b(GERMANY)\b|amazon\.de\b", "Germany"),
    (r"\b(ITALY|ITALIA)\b|amazon\.it\b", "Italy"),
    (r"\b(SPAIN|ESPAÑA)\b|amazon\.es\b", "Spain"),
    (r"\b(FRANCE)\b|amazon\.fr\b", "France"),
    (r"\b(MEXICO|MÉXICO)\b|amazon\.com\.mx", "Mexico"),
    (r"\b(BRASIL|BRAZIL)\b|amazon\.com\.br", "Brazil"),
    (r"\b(JAPAN)\b|amazon\.co\.jp", "Japan"),
    (r"flipkart\.", "India"),
    (r"\b(USA|U\.S\.A?\.?|UNITED STATES|US)\b", "US"),
]
STORES = [
    (r"audible\.", "Audible"), (r"amazon\.|amzn\.|a\.co/", "Amazon"), (r"barnesandnoble\.|bn\.com", "Barnes & Noble"),
    (r"pothi\.com", "Pothi"), (r"lulu\.com", "Lulu"), (r"paypal\.|py\.pl", "PayPal"), (r"bookshop\.org", "Bookshop.org"),
    (r"books\.google|play\.google", "Google Books"), (r"apple\.com", "Apple Books"), (r"smashwords", "Smashwords"),
    (r"ingramspark|ingramcontent", "Ingram"), (r"walmart\.", "Walmart"), (r"ignatius\.com", "Ignatius Press"),
    (r"liguori\.org", "Liguori"), (r"kobo\.com", "Kobo"), (r"flipkart\.", "Flipkart"), (r"etsy\.com", "Etsy"), (r"sophiainstitute", "Sophia Institute Press"),
    (r"enroutebooksandmedia\.com/wp-content|mybluehost\.me/wp-content", "En Route"),
]


def store_of(url):
    for rx, name in STORES:
        if re.search(rx, url, re.I):
            return name
    try:
        return urlparse(url).netloc.replace("www.", "")
    except Exception:
        return ""


def region_of(label, url):
    for rx, name in REGIONS[:-1]:
        if re.search(rx, label, re.I) or re.search(rx, url, re.I):
            return name
    if re.search(REGIONS[-1][0], label):
        return "US"
    return ""


def classify_button(label, url):
    """Return (kind, fmt) where kind in {format, bulk, promo, link, skip}."""
    L = squash(label).upper()
    U = url or ""
    if re.search(r"BULK ORDER|PEDIDOS A GRANEL|WHOLESALE|COMMANDES? EN GROS", L) or re.search(r"enroutebooksandmedia\.com/ordering", U):
        return ("bulk", None)
    retail = re.search(r"amazon\.|amzn\.|a\.co/|audible\.|barnesandnoble|bn\.com|pothi\.com|lulu\.com|bookshop\.org|kobo\.com|books\.google|play\.google|apple\.com/.*book|walmart\.com|liguori\.org|ignatius\.com", U, re.I)
    if re.search(r"AUDIBLE|AUDIOBOOK|AUDIO BOOK|AUDIOLIBRO|LISTEN TO THIS BOOK|ESCUCHA ESTE LIBRO", L) or re.search(r"audible\.", U, re.I):
        return ("format", "audiobook")
    if re.search(r"\bFREE\b.*\bKINDLE\b|KINDLE.*\bFREE\b", L):
        return ("promo", None)
    if re.search(r"FREE PDF|PDF .*FREE|PDF GRATUIT|FREE DOWNLOAD|DOWNLOAD .*FREE|DESCARGAR|READ (IT )?(ONLINE )?FOR FREE|FREE E-?BOOK", L) or (re.search(r"\.pdf($|\?)", U, re.I) and re.search(r"DOWNLOAD|PDF|READ", L)):
        return ("format", "free")
    if re.search(r"PRE-?ORDER", L):
        return ("format", "preorder")
    if re.search(r"HARDBACK|HARDCOVER|HARD COVER|TAPA DURA|DUST JACKET|CASE LAMINATE|RELI[ÉE]", L):
        return ("format", "hardcover")
    if re.search(r"E-?BOOK|KINDLE|EPUB|LIBRO ELECTR[ÓO]NICO|NOOK", L):
        return ("format", "ebook")
    if re.search(r"PAPERBACK|PAPER BACK|SOFTCOVER|SOFT COVER|R[ÚU]STICA|TAPA BLANDA|BROCH[ÉE]|BROCHURA|CAPA MOLE|CAPA COMUM|LIVRE DE POCHE|TASCABILE|BRAILLE|LARGE PRINT|SPIRAL|COLOR EDITION|BLACK AND WHITE", L):
        if "BRAILLE" in L:
            return ("format", "braille")
        return ("format", "paperback")
    if retail and re.search(r"PURCHASE|BUY|ORDER|GET (YOUR|THE|IT|A)|COMPRAR|ACHETER|COPY|BUYING|BUYERS|AMAZON|AVAILABLE|CLICK HERE TO", L):
        return ("format", "buy")
    if retail and re.search(r"/dp/|/gp/product/|/pd/|ean=|/w/", U):
        # a bare retail product link with a non-standard label
        return ("format", "buy")
    if re.search(r"paypal\.|py\.pl", U, re.I) and re.search(r"PURCHASE|BUY|ORDER|COPY|COPIES", L):
        return ("format", "direct")
    return ("link", None)


FORMAT_LABEL = {"paperback": "Paperback", "hardcover": "Hardcover", "ebook": "eBook", "audiobook": "Audiobook", "free": "Free PDF",
                "preorder": "Pre-order", "buy": "Buy", "direct": "Order direct", "braille": "Braille"}
FORMAT_ORDER = ["hardcover", "paperback", "ebook", "audiobook", "braille", "buy", "direct", "preorder", "free"]


def format_label(fmt, url, raw):
    if fmt == "ebook":
        return "Kindle" if re.search(r"amazon\.|amzn\.|a\.co/", url, re.I) else "eBook"
    if fmt == "audiobook":
        return "Audible" if re.search(r"audible\.|amazon\.", url, re.I) else "Audiobook"
    if fmt == "free":
        return "Free PDF" if re.search(r"\.pdf", url, re.I) or "PDF" in raw.upper() else "Free download"
    if fmt == "hardcover":
        u = raw.upper()
        if "DUST JACKET" in u:
            return "Hardcover with dust jacket"
        if "CASE LAMINATE" in u:
            return "Hardcover, case laminate"
        return "Hardcover"
    return FORMAT_LABEL.get(fmt, "Buy")


PRICE_RX = re.compile(r"(?P<label>[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ \-/&()']{2,40}?)\s*[:\-–]?\s*(?P<price>(?:US)?\$\s?\d{1,4}(?:[.,]\d{2})?|FREE|Free)")


def parse_prices(line):
    """'Paperback: $14.95 | Kindle: $9.99' -> {'paperback': '$14.95', 'ebook': '$9.99'} (+ raw list)."""
    out = {}
    items = []
    for part in re.split(r"\s*[|•·;]\s*|\s{3,}|\s+/\s+", line):
        m = PRICE_RX.search(part)
        if not m:
            continue
        lab = squash(m.group("label")).strip(" :-–")
        price = m.group("price").replace(" ", "")
        L = lab.upper()
        key = None
        if re.search(r"HARD", L) or "TAPA DURA" in L:
            key = "hardcover"
        elif re.search(r"PAPER|SOFT|R[ÚU]STICA|TAPA BLANDA", L):
            key = "paperback"
        elif re.search(r"KINDLE|E-?BOOK|EPUB", L):
            key = "ebook"
        elif re.search(r"AUDI", L):
            key = "audiobook"
        items.append({"label": lab, "price": price})
        if key and key not in out:
            out[key] = price
    return out, items


def looks_like_price(t):
    if len(t) > 220:
        return False
    return bool(re.search(r"\$\s?\d", t)) and bool(re.search(r"(?i)paperback|hardback|hardcover|kindle|e-?book|audible|audio|r[úu]stica|tapa", t))


# ---------- media ----------
def youtube_id(src):
    m = re.search(r"(?:youtube(?:-nocookie)?\.com/(?:embed/|watch\?v=|v/|shorts/|live/)|youtu\.be/)([A-Za-z0-9_-]{11})", src or "")
    if m:
        return m.group(1)
    return None


def youtube_list(src):
    m = re.search(r"youtube(?:-nocookie)?\.com/embed/videoseries\?.*?list=([A-Za-z0-9_-]+)", src or "")
    return m.group(1) if m else None


def embed_provider(src):
    table = [(r"player\.vimeo\.com", "vimeo"), (r"spreaker\.com", "spreaker"), (r"libsyn", "libsyn"), (r"podbean", "podbean"),
             (r"open\.spotify|podcasters\.spotify|creators\.spotify|anchor\.fm", "spotify"), (r"embed\.podcasts\.apple", "apple"),
             (r"soundcloud", "soundcloud"), (r"megaphone", "megaphone"), (r"brightcove", "brightcove"), (r"fireside\.fm", "fireside"),
             (r"omny\.fm", "omny"), (r"iheart", "iheart"), (r"facebook\.com", "facebook"), (r"linkedin\.com", "linkedin"),
             (r"byuradio", "byuradio"), (r"synthesia", "synthesia"), (r"rumble\.com", "rumble"), (r"buzzsprout", "buzzsprout")]
    for rx, n in table:
        if re.search(rx, src or "", re.I):
            return n
    return ""


def spreaker_item(a):
    href = a.get("href") or ""
    t = text_of(a)
    m = re.match(r'^Listen to\s+[“"](.+?)[”"]\s+on Spreaker\.?$', t)
    title = m.group(1) if m else re.sub(r"^Listen to\s+|\s+on Spreaker\.?$", "", t).strip(' “”"')
    ep = None
    m2 = re.search(r"--(\d{6,})$", href.rstrip("/")) or re.search(r"/episode/(\d{6,})", href)
    if m2:
        ep = m2.group(1)
    show = None
    m3 = re.search(r"spreaker\.com/show/([^/?#]+)", href)
    if m3:
        show = m3.group(1)
    return {"title": title, "url": href, **({"episode": ep} if ep else {}), **({"show": show} if show else {})}


def qualifier(raw, typ):
    """What sets one button apart from another of the same format, taken from the button's own words."""
    t = squash(raw)
    m = re.search(r"\(([^)]{3,60})\)", t)
    if m:
        q = m.group(1).strip()
        return q[:1].upper() + q[1:]
    m = re.search(r"(?i)personali[sz]ed with the name ([\w' -]+?)\??$", t)
    if m:
        return "Personalized for " + m.group(1).strip()
    if typ == "ebook" and re.search(r"[\u4e00-\u9fff]", t):
        return "Chinese edition"
    if typ == "free" and not re.search(r"(?i)\bfree\b|gratuit|gratis|descargar", t):
        t2 = re.sub(r"(?i)^(click here to )?(download|read) (a |the )?(printable )?(copy of )?(the )?", "", t)
        t2 = re.sub(r"(?i)\s*below\s*$", "", t2).strip(" !.")
        return t2[:1].upper() + t2[1:] if t2 else ""
    return ""


def url_name(url):
    """A readable name from a product or file address, for telling apart links that share a label."""
    from urllib.parse import unquote
    m = re.search(r"amazon\.[a-z.]+/([^/]+)/dp/", url)
    if m:
        return unquote(m.group(1)).replace("-", " ").strip()
    m = re.search(r"/([^/]+)\.pdf", url, re.I)
    if m:
        n = unquote(m.group(1))
        for _ in range(4):
            n = re.sub(r"(?i)[-_ ](\d{5,8}[a-z]?|pdfa?|iphone|compatible|final|web|unabridged)$", "", n)
        return n.replace("-", " ").replace("_", " ").strip()
    return ""
