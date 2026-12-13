"""Second stage: turn the raw parse into the published book record."""
import re, html, json, unicodedata
from bs4 import BeautifulSoup
from erparse import *
try:
    from paths import WP
except Exception:
    WP = "https://enroutebooksandmedia.com"
from erbook import build_praise, unwrap_all, fix_tags, split_attribution, AWARD_RX, SEAL_RX, JUNK_IMG

# ---------------- contributors ----------------
POSTNOM = (r"O\.?P\.?|S\.?J\.?|C\.?Ss\.?R\.?|CSSR|O\.?M\.?V\.?|M\.?S\.?A\.?|S\.?T\.?D\.?|S\.?T\.?L\.?|Ph\.? ?D\.?|Th\.?D\.?|Ed\.?D\.?|Ed\.?S\.?|D\.?Min\.?|M\.?D\.?|J\.?C\.?D\.?|J\.?C\.?L\.?|J\.?D\.?|"
           r"O\.?C\.?D\.?S\.?|R\.?S\.?M\.?|L\.?C\.?|S\.?O\.?L\.?T\.?|O\.?S\.?A\.?|O\.?S\.?B\.?|O\.?M\.?I\.?|C\.?C\.?V\.?I\.?|C\.?V\.?I\.?|I\.?H\.?M\.?|L\.?I\.?H\.?M\.?|S\.?C\.?J\.?|"
           r"O\.? ?Cist\.?|O\.?SS\.?T\.?|Psy\.?D\.?|M\.?A\.?L\.?A\.?|D\.?D\.?|S\.?S\.?D\.?|S\.?S\.?L\.?|Jr\.?|Sr\.?|II|III|IV|LCSW|LMFT|D\.?PHIL\.?|M\.?A\.?|M\.?Th\.?|D\.?O\.?|M\.?Div\.?|"
           r"Ph\.?L\.?|S\.?Th\.?D\.?|F\.?S\.?E\.?|R\.?N\.?|PHN|BSN|M\.?S\.?|B\.?A\.?|B\.?S\.?|Fiat\+?|Obl\.? ?O\.?S\.?B\.?|O\.?F\.?M\.?(?: ?Cap\.?| ?Conv\.?)?|C\.?S\.?C\.?|O\.?Carm\.?|O\.?C\.?D\.?|"
           r"M\.?I\.?C\.?|S\.?D\.?B\.?|C\.?P\.?|S\.?V\.?D\.?|M\.?S\.?W\.?|Esq\.?|C\.?F\.?R\.?|M\.?T\.?S\.?|M\.?B\.?A\.?|D\.?N\.?P\.?|S\.?L\.?L\.?|M\.?Ed\.?|LPC|CPA|O\.?Praem\.?|"
           r"D\.?Phil\.?(?: ?\(Oxon\.?\))?|H\.?O\.?P\.?E\.?|S\.?T\.?B\.?|S\.?T\.?M\.?|M\.?Phil\.?|D\.?Litt\.?|L\.?L\.?B\.?|L\.?L\.?M\.?|K\.?S\.?G\.?|K\.?M\.?|O\.?L\.?P\.?|T\.?O\.?P\.?|O\.?F\.?S\.?|S\.?F\.?O\.?|"
           r"MATS|M\.?A\.?T\.?S\.?|MSW|F\.?S\.?S\.?P\.?|C\.?O\.?|I\.?V\.?E\.?|S\.?S\.?J\.?|M\.?C\.?|D\.?M\.?A\.?|M\.?F\.?A\.?|M\.?S\.?N\.?|N\.?C\.?C\.?|LMHC|LCPC|B\.?C\.?C\.?|M\.?T\.?S\.?|D\.?C\.?|P\.?E\.?|C\.?S\.?J\.?|S\.?N\.?D\.?|O\.?S\.?F\.?|S\.?S\.?N\.?D\.?|R\.?S\.?C\.?J\.?|A\.?S\.?C\.?J\.?|S\.?C\.?")
POSTNOM_RX = re.compile(r"^(?:" + POSTNOM + r")$", re.I)
HONORIFIC_RX = re.compile(r"^(?:(?:The )?(?:Very |Most |Rt\.? |Right )?(?:Rev(?:erend)?\.?(?: Dr\.?| Fr\.?| Msgr\.?| Mr\.?| Canon)?)|Fr\.?|Father|Msgr\.?|Monsignor|Bishop(?: Emeritus)?|Archbishop(?: Emeritus)?|Cardinal|"
                          r"Deacon|Dcn\.?|Di[áa]cono|Dr\.?|Dra\.?|Prof\.?|Professor|Sr\.?|Sister|Sor|Hna\.?|Hno\.?|Hermana|Br\.?|Bro\.?|Brother|Mother|Padre|Pbro\.?|(?:le |Le )?P[èe]re|(?:le|Le) P\.|Obispo|Arzobispo|Miss|Mr\.?|Mrs\.?|Ms\.?|Sra\.?|Don|Canon|Abbot|Dom|Servant of God|Ven\.?|Bl\.?|H\.E\.?|His Eminence|His Excellency|Most Rev\.?|Very Rev\.?|Venerable)\s+", re.I)
ROLE_MARKERS = [
    # (regex, [roles])  — order matters (longest first)
    (r"written and illustrated by|escrito e ilustrado por", ["author", "illustrator"]),
    (r"with essays selected and edited by|selected and edited by|compiled and edited by|edited and compiled by|edited and introduced by|edited with an introduction by", ["editor"]),
    (r"edited with a foreword by", ["editor", "foreword"]),
    (r"editora? de la traducci[oó]n:?", ["translation editor"]),
    (r"sj general editor:?|general editor:?", ["editor"]),
    (r"(?:this issue was )?coordinated by", ["editor"]),
    (r"(?:and )?(?:with )?(?:a |an |the )?foreword (?:is )?by|(?:con )?pr[oó]logo (?:de|por)|prefazione di|pr[ée]face de", ["foreword"]),
    (r"(?:and )?(?:with )?(?:a |an )?preface by", ["preface"]),
    (r"(?:and )?(?:with )?(?:a |an )?afterword by|ep[ií]logo (?:de|por)", ["afterword"]),
    (r"(?:and )?(?:with )?(?:a |an )?introduction by|introducci[oó]n (?:de|por)", ["introduction"]),
    (r"(?:and )?(?:with )?(?:a |an )?commentary by", ["commentary"]),
    (r"(?:and )?(?:edited|editado|editada) (?:by|por)|ed\. by|eds\. by|a cura di|herausgegeben von|sous la direction de", ["editor"]),
    (r"editors?\s*[,:—–-]", ["editor"]),
    (r"(?:and )?(?:illustrated|ilustrado|illustrado|ilustrada|illustrato|illustriert|illustré) (?:by|por|da|von|par)|illustrations by|ilustraciones de|cover art by", ["illustrator"]),
    (r"(?:and |y |e )?(?:translated|traducido|tradotto|traduit|übersetzt) (?:by|por|da|par|von)|traducci[oó]n (?:por|de)|traduzione(?: italiana)? di|t[łl]umaczenie:?|translation by", ["translator"]),
    (r"(?:and )?(?:compiled|recopilado) (?:by|por)", ["compiler"]),
    (r"(?:and )?(?:narrated) by", ["narrator"]),
    (r"(?:and )?(?:photographs|photography|photos) by", ["photographer"]),
    (r"(?:authored|written|escrito|scritto|geschrieben|écrit) (?:by|por|da|von|par)|a novel by|a play by|poems by|stories by", ["author"]),
    (r"\(with ", ["with"]),
    (r"\bwith\b(?! a| an| the)", ["with"]),
    (r"^(?:by|por|par|di|da|von)\b", ["author"]),
    (r"(?<=[\s,;.])(?:by|por)\b", ["author"]),
]
MARK_RX = re.compile("|".join(f"(?P<m{i}>{rx})" for i, (rx, _) in enumerate(ROLE_MARKERS)), re.I)


TRANSLIT = str.maketrans({"ł": "l", "Ł": "L", "ø": "o", "Ø": "O", "đ": "d", "Đ": "D", "ß": "ss", "æ": "ae", "Æ": "AE", "œ": "oe", "Œ": "OE", "ı": "i"})


def strip_accents(s):
    s = s.translate(TRANSLIT)
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))


GEN_RX = re.compile(r"^(Jr|Sr|II|III|IV)\.?$")


def split_names(seg):
    """'A, Ph.D., B, and C' -> ['A, Ph.D.', 'B', 'C']"""
    seg = squash(seg).strip(" ,;.:—–-")
    seg = re.sub(r"\s+(?:and|y|e|et|und|&)$", "", seg)
    seg = re.sub(r",?\s+et\.? ?al(?:ia|\.)?$", "", seg, flags=re.I)
    seg = re.sub(r"\((?:[A-Za-z]+ \d{1,2}, \d{4})\s*[–-]\s*(?:[A-Za-z]+ \d{1,2}, \d{4})\)", "", seg)  # life dates
    seg = re.sub(r"\(\s*(\d{4})\s*[–-]\s*(\d{4})?\s*\)", "", seg)
    seg = re.sub(r"\((Obl\.? ?O\.?S\.?B\.?)\)", r", \1", seg)
    if not seg:
        return []
    # protect degree lists like "BA (Theology), BSN, MS (Bioethics)"
    parts = re.split(r"\s*;\s*|\s*,\s*(?:and|y|e|et|und)\s+|\s+(?:and|y|e|et|und|&)\s+|\s*,\s*", seg)
    names = []
    for p in parts:
        p = squash(p).strip(" ,;")
        if not p:
            continue
        core = re.sub(r"\s*\([^)]*\)", "", p).strip()
        if names and (POSTNOM_RX.match(core) or re.match(r"^(Oblate Order of St\. Benedict|Editor|Ed\.|Inc\.?|LLC|Ltd\.?)$", core, re.I)):
            if not re.match(r"^(Editor|Ed\.)$", core, re.I):
                names[-1] += ", " + p
            continue
        names.append(p)
    # "Michael and Sarah Vacca" -> first names sharing a surname
    fixed = []
    for i, n in enumerate(names):
        if len(n.split()) == 1 and i + 1 < len(names) and len(names[i + 1].split()) >= 2 and not HONORIFIC_RX.match(n + " "):
            surname = re.sub(r",.*$", "", names[i + 1]).split()[-1]
            fixed.append(f"{n} {surname}")
        else:
            fixed.append(n)
    return fixed


def parse_byline(by):
    """Return list of (name, role)."""
    by = squash(by)
    by = re.sub(r"\s+Testimonials?$", "", by)
    by = re.sub(r"\((?:[A-Za-z]+ \d{1,2}, \d{4})\s*[–—-]\s*(?:[A-Za-z]+ \d{1,2}, \d{4})\)", "", by)   # life dates
    by = re.sub(r",?\s*Oblate Order of St\. Benedict\s*\(Obl\. O\.S\.B\.\)", ", Obl. O.S.B.", by)
    by = by.strip(" –—-")
    if not by:
        return []
    m0 = re.match(r"^(.+?),\s*(Editor|Editors|Illustrator|Translator)$", by, re.I)
    if m0 and not MARK_RX.search(m0.group(1)):
        return [(n, m0.group(2).lower().rstrip("s")) for n in split_names(m0.group(1))]
    marks = list(MARK_RX.finditer(by))
    res = []
    if not marks:
        return [(n, "author") for n in split_names(by)]
    if marks[0].start() > 0:
        lead = by[:marks[0].start()]
        for n in split_names(lead):
            res.append((n, "author"))
    for i, m in enumerate(marks):
        idx = next(j for j in range(len(ROLE_MARKERS)) if m.group(f"m{j}"))
        roles = ROLE_MARKERS[idx][1]
        seg = by[m.end(): marks[i + 1].start() if i + 1 < len(marks) else len(by)]
        seg = seg.strip(" )(")
        for n in split_names(seg):
            for r in roles:
                res.append((n, r))
    # dedupe
    seen = set(); out = []
    for n, r in res:
        n = clean_name(n)
        if not n or len(n) < 3 or len(n) > 90:
            continue
        if (n.lower(), r) in seen:
            continue
        seen.add((n.lower(), r)); out.append((n, r))
    return out


def clean_name(n):
    n = squash(n).strip(" ,;:.–—-()")
    n = re.sub(r"\s+et alia$|\s+et al\.?$", "", n, flags=re.I)
    n = re.sub(r"^(?:and|y|e|et)\s+", "", n, flags=re.I)
    # restore trailing period on abbreviations
    if re.search(r",\s*(?:Jr|Sr|Inc|Ltd)$", n) or (re.search(r"(?:\b[A-Z]|Ph\.D|Th\.D|S\.T\.D|C\.Ss\.R|S\.J|O\.P|Ed\.S|D\.D|M\.A\.L\.A|M\.S\.A|J\.C\.D|S\.S\.D|Ph\.L|S\.Th\.D|M\.Div|O\.S\.B|D\.Min)$", n) and re.search(r"\.", n[-8:])):
        n += "."
    return n


def person_key(name):
    """Canonical key: no honorifics, post-nominals, middle initials, accents or punctuation."""
    n = squash(name)
    n = re.sub(r"\([^)]*\)", " ", n)
    parts = [p.strip() for p in n.split(",")]
    base = parts[0]
    extra = [p for p in parts[1:] if p and not POSTNOM_RX.match(re.sub(r"\s*\([^)]*\)", "", p))]
    # e.g. "Basil, Oblate Order of St. Benedict" -> keep base only
    for _ in range(4):
        m = HONORIFIC_RX.match(base + " ") if False else HONORIFIC_RX.match(base)
        if m and len(base[m.end():].split()) >= 1:
            base = base[m.end():]
        else:
            break
    base = re.sub(r"\b(Cardinal|Card\.)\s+", "", base)
    toks = [t for t in re.split(r"\s+", base) if t]
    gen = ""
    for p in parts[1:]:
        if GEN_RX.match(p.strip()):
            gen = p.strip().rstrip(".").lower()
    while len(toks) > 1 and POSTNOM_RX.match(toks[-1]):
        t = toks.pop()
        if GEN_RX.match(t):
            gen = t.rstrip(".").lower()
    toks2 = []
    lead_initials = bool(toks) and len(toks[0].strip(".")) == 1
    for i, t in enumerate(toks):
        bare = t.strip(".")
        if 0 < i < len(toks) - 1 and len(bare) == 1:
            if lead_initials and len(toks2) == 1 and len(toks2[0].replace(".", "")) < 3 and all(len(x.strip(".")) == 1 for x in toks[:i]):
                toks2[0] = toks2[0].strip(".") + bare      # "L K Miller" -> "LK Miller"
            continue                                        # otherwise a middle initial
        toks2.append(t)
    k = strip_accents(" ".join(toks2)).lower().replace("’", "'")
    k = re.sub(r"[^a-z0-9' -]+", " ", k)
    k = re.sub(r"\b([a-z])\s+(?=[a-z]\b)", r"\1", k)       # "t j burdick" / "l k miller" -> "tj burdick"
    k = re.sub(r"\s+", " ", k).strip()
    if gen:
        k += " " + gen
    return k


def last_name(name):
    n = re.sub(r"\([^)]*\)", " ", squash(name)).split(",")[0]
    for _ in range(4):
        m = HONORIFIC_RX.match(n)
        if m and len(n[m.end():].split()) >= 1:
            n = n[m.end():]
        else:
            break
    toks = n.split()
    while len(toks) > 1 and POSTNOM_RX.match(toks[-1]):
        toks.pop()
    if not toks:
        return name
    # particles
    if len(toks) >= 2 and toks[-2].lower() in ("de", "di", "da", "del", "della", "van", "von", "le", "la", "mac", "st.", "d'"):
        return " ".join(toks[-2:])
    return toks[-1]


# ---------------- language ----------------
STOP = {
    "es": {"el", "la", "los", "las", "de", "que", "y", "en", "un", "una", "por", "para", "con", "del", "se", "su", "es", "como", "más", "este", "esta", "nuestra", "sobre"},
    "fr": {"le", "la", "les", "de", "des", "et", "en", "un", "une", "du", "que", "qui", "dans", "pour", "est", "sur", "ce", "cette", "nous", "avec", "au", "aux"},
    "it": {"il", "la", "di", "che", "e", "un", "una", "per", "con", "del", "della", "dei", "nel", "è", "sono", "come", "questo", "alla", "gli", "le"},
    "pl": {"i", "w", "z", "na", "się", "nie", "do", "że", "jest", "to", "o", "jak", "dla", "od", "przez", "oraz", "który", "która"},
    "de": {"der", "die", "das", "und", "ist", "von", "mit", "den", "für", "ein", "eine", "auf", "dem", "nicht", "sich", "des", "zu", "im"},
    "pt": {"o", "a", "os", "as", "de", "que", "e", "em", "um", "uma", "para", "com", "não", "do", "da", "dos", "se", "mais", "como", "por", "é"},
    "en": {"the", "and", "of", "to", "in", "is", "that", "for", "with", "as", "this", "his", "her", "by", "from", "on", "are", "it", "be", "an"},
}
LANG_NAME = {"en": "English", "es": "Spanish", "fr": "French", "it": "Italian", "pl": "Polish", "de": "German", "pt": "Portuguese", "zh": "Chinese", "ru": "Russian"}


def detect_lang(text):
    if re.search(r"[一-鿿]", text[:400]):
        return "zh"
    words = re.findall(r"[a-zà-ÿąćęłńóśźż']+", text.lower())[:400]
    if len(words) < 12:
        return "en"
    scores = {k: sum(1 for w in words if w in v) for k, v in STOP.items()}
    best = max(scores, key=scores.get)
    if best != "en" and scores[best] < scores["en"] * 1.3:
        return "en"
    return best


# ---------------- cover ----------------
def base_upload(u):
    return re.sub(r"-\d{2,4}x\d{2,4}(?=\.(?:jpe?g|png|gif|webp)$)", "", u or "", flags=re.I).replace("-scaled.", ".").replace("http://", "https://").replace("https://www.enroutebooksandmedia.com", "https://enroutebooksandmedia.com").replace("sst.hgs.mybluehost.me", "enroutebooksandmedia.com").replace("https://enroutebooksandmedia.com", WP)


def build_media_index(media):
    idx = {}
    for mid, m in media.items():
        idx[base_upload(m["src"])] = m
        idx[m["src"].replace("-scaled.", ".")] = m
    return idx


def cover_record(c, media, midx):
    if not c or not c.get("src"):
        return None
    src = c["src"].replace("http://", "https://").replace("sst.hgs.mybluehost.me", "enroutebooksandmedia.com").replace("https://www.enroutebooksandmedia.com", "https://enroutebooksandmedia.com").replace("https://enroutebooksandmedia.com", WP)
    m = None
    if c.get("id") and str(c["id"]) in media:
        m = media[str(c["id"])]
    if m is None:
        m = midx.get(base_upload(src))
    rec = {"src": src, "w": c.get("w"), "h": c.get("h")}
    if m:
        variants = {}
        if m.get("w") and m.get("h"):
            variants[m["w"]] = (m["src"], m["w"], m["h"])
        for name, (u, w, h) in (m.get("sizes") or {}).items():
            if not w or not h:
                continue
            # keep only uncropped variants (same aspect ratio as the original)
            if m.get("w") and m.get("h") and abs((w / h) - (m["w"] / m["h"])) > 0.03:
                continue
            variants.setdefault(w, (u, w, h))
        ws = sorted(variants)
        # full-size but never more than ~1100px wide for page weight
        full = [w for w in ws if w <= 1100] or ws[:1]
        best = max(full)
        rec = {"src": variants[best][0], "w": variants[best][1], "h": variants[best][2]}
        ss = [variants[w] for w in ws if w <= best and w >= 140]
        if len(ss) > 1:
            rec["set"] = ", ".join(f"{u} {w}w" for u, w, h in ss)
        # small variant for dense grids / search results (first one >= 300px wide, else best)
        small = next((variants[w] for w in ws if w >= 300), variants[best])
        rec["sm"] = small[0]
    return rec


# ---------------- embeds ----------------
def extract_embeds(raw_html, where, heading):
    soup = BeautifulSoup(raw_html, "lxml")
    vids = []; audio = []; embeds = []; links = []
    for fr in soup.find_all("iframe"):
        src = fr.get("src") or fr.get("data-src") or ""
        if src.startswith("//"):
            src = "https:" + src
        yid = youtube_id(src)
        if yid:
            vids.append({"id": yid}); continue
        yl = youtube_list(src)
        if yl:
            vids.append({"list": yl}); continue
        prov = embed_provider(src)
        if not prov or prov in ("facebook", "linkedin"):
            continue
        if prov == "spreaker":
            m = re.search(r"(episode_id|show_id)=(\d+)", src)
            if m:
                audio.append({"title": squash(fr.get("title") or ""), "url": src, ("episode" if m.group(1) == "episode_id" else "show"): m.group(2)})
            continue
        try:
            h = int(re.sub(r"[^0-9]", "", str(fr.get("height") or "")) or 0)
        except Exception:
            h = 0
        embeds.append({"provider": prov, "src": src, **({"h": h} if 60 <= h <= 700 else {})})
    for a in soup.select("a.spreaker-player"):
        res = a.get("data-resource") or ""
        m = re.search(r"(episode_id|show_id)=(\d+)", res)
        title = squash(a.get("data-title") or "") or spreaker_item(a)["title"]
        title = re.sub(r"_ ", ": ", title)
        it = {"title": title, "url": a.get("href") or ""}
        if m:
            it["episode" if m.group(1) == "episode_id" else "show"] = m.group(2)
        audio.append(it)
    for v in soup.select("video source, audio source, audio"):
        src = v.get("src")
        if src:
            embeds.append({"provider": "file", "src": src})
    for a in soup.find_all("a"):
        if "spreaker-player" in (a.get("class") or []):
            continue
        if a.find_parent(["audio", "video"]):
            continue                        # the "your browser cannot play this" fallback inside a player
        href = a.get("href") or ""
        t = text_of(a)
        if href.startswith("http") and t and len(t) > 2 and not re.search(r"spreaker\.com|soundcloud\.com", href):
            # "here" or "click here" says nothing once it is lifted out of its sentence: carry the sentence
            if re.match(r"(?i)^\W*(click here|here|this link|link|blue link|click|read more|more|see here)\W*$", t):
                blk = a.find_parent(["p", "li", "div", "font", "td", "h3", "h4", "h5"])
                ctx = text_of(blk) if blk is not None else ""
                if 8 < len(ctx) <= 160:
                    t = ctx
            links.append({"label": t, "url": href})
    return vids, audio, embeds, links
