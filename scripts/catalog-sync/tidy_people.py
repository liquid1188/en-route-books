"""Step 7b. Tidy author bios and links copied from WordPress.

1. A link that only says "here" (or "click here", "this link") gets a name from where it goes,
   such as LinkedIn or the site's own address, in the bio and in the author's list of links.
2. A sentence in a bio that links back to the author's own page here ("for a list of all his
   books, click here") is dropped, since the books are already listed on that page.
3. A run of three or more linked titles inside a sentence ("the author of A, B, and C.") becomes
   a bulleted list, with the rest of the paragraph kept before and after it.
Run it again on its own output and nothing changes.
"""
import json, re, sys
from urllib.parse import urlparse

path = sys.argv[1] if len(sys.argv) > 1 else "src/_data/people.json"
people = json.load(open(path))

VAGUE = re.compile(r"^\s*(click here|here|this link|link|this|website|web site|more|read more|learn more|more info|more information|visit|click|see here|online)\s*[.:!]?\s*$", re.I)
NAMES = {
    "linkedin.com": "LinkedIn", "facebook.com": "Facebook", "instagram.com": "Instagram", "x.com": "X",
    "twitter.com": "X", "youtube.com": "YouTube", "youtu.be": "YouTube", "substack.com": "Substack",
    "amazon.com": "Amazon", "goodreads.com": "Goodreads", "wikipedia.org": "Wikipedia", "tiktok.com": "TikTok",
    "patreon.com": "Patreon", "spotify.com": "Spotify", "podcasts.apple.com": "Apple Podcasts", "linktr.ee": "Linktree",
}

def site_name(url):
    host = (urlparse(url).hostname or "").lower()
    host = host[4:] if host.startswith("www.") else host
    for k, v in NAMES.items():
        if host == k or host.endswith("." + k):
            if v == "Substack" and host != "substack.com":
                return host  # a person's own newsletter address says more than "Substack"
            return v
    return host or url

def own_page(href, slug):
    return re.fullmatch(rf"(https?://(www\.)?enroutebooksandmedia\.com)?/authors/{re.escape(slug)}/?", href or "") is not None

A = re.compile(r'<a\s[^>]*href="([^"]*)"[^>]*>(.*?)</a>', re.S)

def fix_vague(bio, slug):
    # drop sentences that only send the reader to this same page
    def drop(m):
        para = m.group(1)
        sentences = re.split(r"(?<=[.!?])\s+", para)
        keep = [s for s in sentences if not any(own_page(h, slug) for h, _ in A.findall(s))]
        return f"<p>{' '.join(keep)}</p>" if keep and "".join(keep).strip() else ""
    bio = re.sub(r"<p>(.*?)</p>", drop, bio, flags=re.S)

    def name(m):
        href, text = m.group(1), m.group(2)
        if not VAGUE.match(re.sub(r"<[^>]+>", "", text)) or href.startswith("/"):
            return m.group(0)
        return m.group(0).replace(f">{text}</a>", f">on {site_name(href)}</a>")
    bio = A.sub(name, bio)
    # "can be viewed on X" reads well; "click on X here" patterns are rare, leave them
    return bio

def balance(li):
    # an <em> that wrapped several titles is split across items: drop stray emphasis tags outside the links
    outside = re.sub(r"<a\s[^>]*>.*?</a>", "", li, flags=re.S)
    if outside.count("<em>") != outside.count("</em>") or outside.count("<i>") != outside.count("</i>"):
        parts = re.split(r"(<a\s[^>]*>.*?</a>)", li, flags=re.S)
        li = "".join(x if x.startswith("<a") else re.sub(r"</?(?:em|i)>", "", x) for x in parts)
    return li.strip()

LEAD = re.compile(r"(author of|editor of|books?|titles?|works?|entitled|including|includes?|wrote|written)\s*(<[^>]+>\s*)*$", re.I)

def listify(bio):
    def one_para(m):
        para = m.group(1)
        # hide tags inside links so commas in titles do not split items
        anchors = []
        def hide(mm):
            anchors.append(mm.group(0)); return f"\x00{len(anchors)-1}\x00"
        masked = re.sub(r'(?:<(em|i|strong)>\s*)?<a\s[^>]*>.*?</a>(?:\s*</(?:em|i|strong)>)?', hide, para, flags=re.S)
        # a run: item, item, (and) item . where each item holds a link
        tags = r"(?:\s*</?(?:em|i|strong)>)*"
        item = rf"(?:[^,.\x00]{{0,40}}?\x00\d+\x00(?:{tags}\x00\d+\x00)*{tags}(?:\s*\([^()]*\))?{tags})"
        run = re.compile(rf"({item}(?:\s*,\s*(?:and\s+)?{item}|\s+and\s+{item}){{2,}})\s*\.", re.S)
        out, pos, changed = [], 0, False
        for r in run.finditer(masked):
            before = masked[pos:r.start()]
            items = re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+(?=[^,]*\x00)", r.group(1))
            items = [i.strip() for i in items if i.strip()]
            if len(items) < 3 or not all("\x00" in i for i in items):
                continue
            # the text just before the run must introduce titles, and the first item must start with the link
            lead_text = re.sub(r"<[^>]+>", "", before)
            first_lead = items[0].split("\x00")[0]
            if not LEAD.search((lead_text + first_lead).rstrip()) and not LEAD.search(lead_text.rstrip()):
                continue
            if first_lead.strip():
                before += " " + first_lead.strip(); items[0] = items[0][len(first_lead):]
            out.append(("p", before.strip()))
            out.append(("ul", items))
            pos, changed = r.end(), True
        if not changed:
            return m.group(0)
        out.append(("p", masked[pos:].strip()))
        unmask = lambda s: re.sub(r"\x00(\d+)\x00", lambda mm: anchors[int(mm.group(1))], s)
        html = ""
        for kind, v in out:
            if kind == "p" and re.sub(r"<[^>]+>|\s", "", unmask(v)):
                html += f"<p>{unmask(v)}</p>"
            elif kind == "ul":
                html += "<ul>" + "".join(f"<li>{balance(unmask(i))}</li>" for i in v) + "</ul>"
        return html
    return re.sub(r"<p>(.*?)</p>", one_para, bio, flags=re.S)

# Link cards (Patreon, art shop) on books written by one person alone also go on that person's page,
# with the same small picture.
import os
cards = {}
books_path = os.path.join(os.path.dirname(path), "books.json")
if os.path.exists(books_path):
    for b in json.load(open(books_path)):
        who = [x.get("slug") if isinstance(x, dict) else x for x in (b.get("people") or [])]
        if len(who) != 1:
            continue
        for l in b.get("links") or []:
            if l.get("img"):
                cards.setdefault(who[0], {}).setdefault(l["url"].rstrip("/"), l)

changed = 0
for p in people:
    mine = cards.get(p["slug"], {})
    if mine:
        links = [dict(l) for l in (p.get("links") or [])]
        for l in links:
            c = mine.get((l.get("url") or "").rstrip("/"))
            if c and not l.get("img"):
                l["img"] = c["img"]
        for u, c in mine.items():
            if "patreon.com/" in u and not any("patreon.com/" in (l.get("url") or "") for l in links):
                links.append({"label": c["label"], "url": c["url"], "img": c["img"]})
        if links != (p.get("links") or []):
            p["links"] = links; changed += 1
    bio = p.get("bio") or ""
    new = listify(fix_vague(bio, p["slug"])) if bio else bio
    if new != bio:
        p["bio"] = new; changed += 1
    links = []
    for l in p.get("links") or []:
        if own_page(l.get("url"), p["slug"]):
            continue
        if VAGUE.match(l.get("label") or "") or re.match(r"\s*https?:", l.get("label") or ""):
            l = {**l, "label": site_name(l["url"])}
        links.append(l)
    if links != (p.get("links") or []):
        p["links"] = links; changed += 1

json.dump(people, open(path, "w"), ensure_ascii=False, separators=(",", ":"))
print(f"tidy_people: {changed} changes")
