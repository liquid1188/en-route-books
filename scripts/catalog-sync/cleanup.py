"""Last tidy-up of the finished records before they are written: placeholders, press clippings filed as
endorsements, stale ordering notes, and links that still point at pages of the old site."""
import html
import re

PLACEHOLDER = re.compile(r"^(tba|tbd|to be announced|coming soon|forthcoming|bient[oô]t disponible|pr[oó]ximamente|pending)\.?$", re.I)
OLD = r"https?://(?:www\.)?enroutebooksandmedia\.com"
DASHES = "~–—-"


def plain(h):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h or ""))).strip()


def bare(h):
    """Text with quotation marks and edge punctuation removed, for spotting placeholders."""
    return plain(h).strip(" “”\"'‘’«».!")


class Links:
    """Turns a link to a page of the old site into the matching page here. Anything it cannot place is kept and reported."""

    def __init__(self, book_slugs, slug_by_wp, moved, rebuilt, authors_old, listed, subjects):
        self.books = set(book_slugs)
        self.lower = {s.lower(): s for s in self.books}
        self.by_wp = dict(slug_by_wp)
        self.moved = {k.strip("/").lower(): v for k, v in moved.items()}
        self.rebuilt = {k.lower(): v for k, v in rebuilt.items()}
        self.authors_old = authors_old
        self.listed = set(listed)
        self.subjects = set(subjects)
        self.unplaced = {}
        self.fixed = 0

    def target(self, path):
        """New address for an old-site path, '' to drop the link and keep its words, None when unknown."""
        p = path.split("#")[0].split("?")[0].strip("/")
        if not p:
            return "/"
        low = p.lower()
        if low.startswith(("wp-admin", "wp-login", "wp-json", "feed", "author/", "tag/", "?")):
            return ""
        if low.startswith("wp-content/"):
            return "KEEP"
        if low in self.rebuilt:
            return self.rebuilt[low]
        if low in self.moved:
            return self.moved[low]
        parts = low.split("/")
        if parts[0] == "books" and len(parts) == 2:
            low = parts[1]; p = p.split("/")[1]
        if parts[0] == "authors" and len(parts) == 2:
            s = self.authors_old.get(parts[1], parts[1])
            return f"/authors/{s}/" if s in self.listed else "/authors/"
        if parts[0] == "category" and len(parts) == 2:
            return f"/category/{parts[1]}/" if parts[1] in self.subjects else "/books/"
        if parts[0] in ("free", "institutions", "contact", "about", "media", "radio", "submissions", "collections", "series", "new", "awards") and len(parts) <= 2:
            return "/" + low + "/"
        s = self.by_wp.get(p) or self.by_wp.get(low) or (p if p in self.books else self.lower.get(low))
        if s:
            return f"/books/{s}/"
        if "/" not in low:                      # WordPress finishes a shortened address; do the same when only one book fits
            hits = [b for b in self.books if b.lower().startswith(low)] if len(low) >= 5 else []
            if len(hits) == 1:
                return f"/books/{hits[0]}/"
        return None

    def html(self, h, where=""):
        if h and "mybluehost.me" in h:           # an old staging host; the same files are on the main domain
            h = re.sub(r"https?://sst\.hgs\.mybluehost\.me", "https://enroutebooksandmedia.com", h)
        if not h or "enroutebooksandmedia.com" not in h:
            return h

        def rep(m):
            attrs, path, inner = m.group(1), m.group(2), m.group(3)
            frag = "#" + path.split("#", 1)[1] if "#" in path else ""
            t = self.target(path)
            if t == "KEEP":
                return m.group(0)
            if t is None:
                self.unplaced.setdefault(path, where)
                return inner                      # the old address is dead or unknown: keep the words, drop the link
            if t == "":
                return inner
            self.fixed += 1
            return f'<a href="{t}{frag if "#" not in t else ""}">{inner}</a>'
        return re.sub(r'<a\b([^>]*?)href="' + OLD + r'/?([^"]*)"[^>]*>(.*?)</a>', rep, h, flags=re.S)

    def url(self, u, where=""):
        m = re.match(OLD + r"/?(.*)$", u or "")
        if not m:
            return u
        t = self.target(m.group(1))
        if t == "KEEP":
            return u
        if t is None:
            self.unplaced.setdefault(m.group(1), where)
        return t


def split_tail(q):
    """'“…quote.” ~ Name, role' or '«…quote.» Name, role' -> (quote, attribution). Only when the tail follows a closing quote mark."""
    q = q.strip()
    m = re.match(r"^(.*[”\"»])\s*(?:<br>\s*)*[" + re.escape(DASHES) + r"]{1,3}\s*(.{3,240})$", q, flags=re.S)
    if not m:
        m = re.match(r"^(.*[”»])\s*(?:<br>\s*)*((?:<em>|<strong>)?[A-ZÁÉÍÓÚÑ][^“”«»]{3,220})$", q, flags=re.S)
        if m and (len(plain(m.group(1))) < 40 or re.search(r"[.!?]\s+[A-ZÁÉÍÓÚ]", plain(m.group(2)))):
            m = None
    if not m or re.search(r"[“\"«]", plain(m.group(2))):
        return None
    return m.group(1).strip(), m.group(2).strip()


def press_html(items):
    out = []
    for it in items:
        q = it["q"].strip(); by = (it.get("by") or "").strip(); t = plain(q)
        if not t:
            continue
        if not by and len(t) < 70 and not re.search(r"[.!?”\"]$", t):
            out.append(f"<h4>{t}</h4>")          # the name of the paper, or a headline
        else:
            out.append("<p>" + q + (" " + by if by else "") + "</p>")
    return "".join(out)


def run(final, people, links):
    st = {"placeholder praise": 0, "press sections": 0, "tail attributions": 0, "credit lines": 0, "stale order notes": 0,
          "menu blocks": 0, "direct order links": 0, "prices": 0, "empty bios": 0, "empty descriptions": 0}
    for r in final:
        w = "book:" + r["slug"]
        # --- endorsements
        keep = []
        for q in r["praise"]:
            if PLACEHOLDER.match(bare(q["q"])) or not bare(q["q"]):
                st["placeholder praise"] += 1; continue
            if not plain(q.get("by", "")):
                sp = split_tail(q["q"])
                if sp:
                    q = {"q": sp[0], "by": sp[1]}; st["tail attributions"] += 1
            keep.append(q)
        loose = [q for q in keep if not plain(q.get("by", ""))]
        quoted = [q for q in keep if re.match(r"^[“\"«‘]", plain(q["q"]))]
        if len(keep) >= 6 and len(loose) / len(keep) >= 0.6 and len(quoted) / len(keep) < 0.5:
            r["more"] = r["more"] + [{"heading": "In the Press", "html": press_html(keep)}]
            keep = []; st["press sections"] += 1
        r["praise"] = keep
        # --- description
        d = r["desc"] or ""
        if PLACEHOLDER.match(bare(d)):
            d = ""; r["blurb"] = ""; st["empty descriptions"] += 1
        m = re.match(r"^\s*<p>(?:<strong>|<em>)*(with\s+(?:a |an |the )?(?:forewords?|introductions?|prefaces?|afterwords?)\b[^<]{0,150}?)(?:</strong>|</em>)*</p>", d, flags=re.I)
        if not m:   # the credit line shares a paragraph with the first sentence
            m2 = re.match(r"^(\s*<p>)((?:with|With)\s+(?:a |an |the )?(?:[Ff]orewords?|[Ii]ntroductions?|[Pp]refaces?)\s+by\s+[^<]{4,110}?(?:PhD|Ph\.D\.|M\.D\.|OP|SJ|[a-z]{3}))\s*(?:<br>\s*)+", d)
            if m2:
                d = m2.group(1) + d[m2.end():]; st["credit lines"] += 1
        else:
            d = d[m.end():]; st["credit lines"] += 1
        n0 = len(d)
        d = re.sub(r"(?i)\s*Pre-?order now by clicking[^.<]*\.", "", d)
        d = re.sub(r"(?i)\s*Books will be ready for shipping[^.<]*\.", "", d)
        d = re.sub(r"(?i)\s*(?:To order|Order)[^.<]{0,60}\bPayPal\b[^.<]*\.", "", d)
        # the offer stays, the pointer to a button that is not on this site goes: "Just pay shipping by clicking on the PayPal link below."
        d = re.sub(r"(?i)\s+by clicking (?:on )?the PayPal (?:link|button)(?: below)?", "", d)
        d = re.sub(r"(?i)\s+via (?:this|the) PayPal (?:link|button)(?: below)?", "", d)
        d = re.sub(r"<p>\s*</p>", "", d)
        if len(d) != n0:
            st["stale order notes"] += 1
        r["desc"] = d
        if r["blurb"] and re.match(r"(?i)with (a |an )?forewords? by", r["blurb"]):
            r["blurb"] = plain(d)[:len(r["blurb"]) + 40].rsplit(" ", 1)[0] if d else ""
        if r["blurb"] and PLACEHOLDER.match(bare(r["blurb"])):
            r["blurb"] = ""
        # --- notes: a copy of the old site's menu is not a note
        nn = [n for n in r["notes"] if not re.match(r"^\s*HOME\s+BOOKS\b", plain(n))]
        st["menu blocks"] += len(r["notes"]) - len(nn); r["notes"] = nn
        # --- formats
        for f in r["formats"] + r["intl"]:
            if f.get("price") and re.match(r"^\$\d+,\d\d$", f["price"]):
                f["price"] = f["price"].replace(",", "."); st["prices"] += 1
            if re.match(OLD, f.get("url", "")) and "/wp-content/" not in f["url"]:
                f["url"] = f"/contact/?topic=order&book={r['slug']}"; f["store"] = "En Route"; f["label"] = "Order from En Route"
                f["type"] = "direct"; st["direct order links"] += 1
        # --- every piece of HTML: links to the old site
        r["desc"] = links.html(r["desc"], w)
        for q in r["praise"]:
            q["q"] = links.html(q["q"], w); q["by"] = links.html(q["by"], w)
        for x in r["reviews"]:
            x["html"] = links.html(x["html"], w)
        for x in r["more"]:
            x["html"] = links.html(x["html"], w)
        for sec in r["about"]:
            for p in sec["parts"]:
                p["html"] = links.html(p["html"], w)
        r["notes"] = [links.html(n, w) for n in r["notes"]]
        r["honors"] = [links.html(n, w) for n in r["honors"]]
        ll = []
        for l in r["links"]:
            u = links.url(l["url"], w)
            if u:
                ll.append({**l, "url": u})
        r["links"] = ll
    for p in people:
        b = bare(p["bio"])
        if b and (PLACEHOLDER.match(b) or b.lower() in (p["name"].lower(), p["plain"].lower())):
            p["bio"] = ""; st["empty bios"] += 1
        p["bio"] = links.html(p["bio"], "person:" + p["slug"])
        p["links"] = [{**l, "url": links.url(l["url"], "person:" + p["slug"])} for l in p["links"] if links.url(l["url"], "person:" + p["slug"])]
    print("cleanup:", st, "| old links placed:", links.fixed, "| not placed:", len(links.unplaced))
    for k, v in list(links.unplaced.items())[:40]:
        print("   unplaced old link:", k, "in", v)
