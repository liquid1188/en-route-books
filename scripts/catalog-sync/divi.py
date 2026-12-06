"""Turn a post that WordPress sends as raw Divi shortcodes ("[et_pb_text ...]...[/et_pb_text]") into the same
module markup Divi itself draws on a public page, so the parser can read it.

Since the domain moved to the new site, WordPress sends every visitor of its own public pages on to the new
site, so those pages can no longer be downloaded as Divi drew them. The shortcodes in the REST content are the
whole page, so they are drawn here instead."""
import html
import re

TAG = re.compile(r"\[(/?)et_pb_([a-z0-9_]+)((?:[^\]\"]|\"[^\"]*\")*)\]")
ATTR = re.compile(r"([a-z0-9_]+)=\"([^\"]*)\"")
QUOTES = {"”": '"', "“": '"', "″": '"', "′": "'", "’": "'", "‘": "'", " ": " "}
SKIP = {"divider", "space", "social_media_follow", "social_media_follow_network", "search", "fullwidth_menu", "menu",
        "newsletter", "countdown_timer", "signup", "contact_form", "contact_field", "post_nav", "sidebar", "comments",
        "blog", "fullwidth_post_slider", "post_slider", "shop", "portfolio", "fullwidth_portfolio", "filterable_portfolio"}
LAYOUT = {"section", "fullwidth_section", "row", "row_inner", "column", "column_inner", "specialty_section"}


def is_divi(content):
    return "[et_pb_" in content or "[et_pb_" in html.unescape(content)


def _attrs(raw):
    raw = html.unescape(raw)
    for a, b in QUOTES.items():
        raw = raw.replace(a, b)
    return {k: html.unescape(v) for k, v in ATTR.findall(raw)}


def _esc(v):
    return html.escape(v or "", quote=True)


def _youtube(src):
    m = re.search(r"(?:youtube\.com/(?:watch\?v=|embed/|shorts/)|youtu\.be/)([A-Za-z0-9_-]{6,})", src or "")
    return f"https://www.youtube.com/embed/{m.group(1)}" if m else ""


def _open(name, a):
    if name in LAYOUT:
        return f'<div class="et_pb_{name}">'
    if name == "text":
        return '<div class="et_pb_module et_pb_text"><div class="et_pb_text_inner">'
    if name in ("toggle", "accordion_item"):
        return (f'<div class="et_pb_module et_pb_toggle"><h5 class="et_pb_toggle_title">{_esc(a.get("title"))}</h5>'
                '<div class="et_pb_toggle_content">')
    if name == "accordion":
        return '<div class="et_pb_module et_pb_accordion">'
    if name in ("blurb", "cta", "promo", "testimonial", "fullwidth_header", "heading"):
        head = a.get("title") or a.get("heading") or ""
        return f'<div class="et_pb_module et_pb_{name}"><div class="et_pb_text_inner">' + (f"<h4>{_esc(head)}</h4>" if head else "")
    if name in ("code", "fullwidth_code"):
        return '<div class="et_pb_module et_pb_code"><div class="et_pb_code_inner">'
    return f'<div class="et_pb_module et_pb_{name}">'


def _close(name, a):
    if name == "text" or name in ("code", "fullwidth_code"):
        return "</div></div>"
    if name in ("toggle", "accordion_item"):
        return "</div></div>"
    if name in ("blurb", "cta", "promo", "testimonial", "fullwidth_header", "heading"):
        btn = ""
        if a.get("button_url") and a.get("button_text"):
            btn = f'<a class="et_pb_button" href="{_esc(a["button_url"])}">{_esc(a["button_text"])}</a>'
        return btn + "</div></div>"
    return "</div>"


def _single(name, a):
    """Modules whose content is all in their settings."""
    if name in ("image", "fullwidth_image"):
        if not a.get("src"):
            return ""
        img = f'<img src="{_esc(a["src"])}" alt="{_esc(a.get("alt"))}" title="{_esc(a.get("title_text"))}">'
        if a.get("url"):
            img = f'<a href="{_esc(a["url"])}">{img}</a>'
        return f'<div class="et_pb_module et_pb_image">{img}</div>'
    if name == "button":
        if not a.get("button_url"):
            return ""
        return (f'<div class="et_pb_button_module_wrapper et_pb_module"><a class="et_pb_button" href="{_esc(a["button_url"])}">'
                f'{_esc(a.get("button_text") or a["button_url"])}</a></div>')
    if name == "audio":
        if not a.get("audio"):
            return ""
        title = f'<h2>{_esc(a.get("title"))}</h2>' if a.get("title") else ""
        return f'<div class="et_pb_module et_pb_audio_module">{title}<audio controls><source src="{_esc(a["audio"])}"></audio></div>'
    if name in ("video", "fullwidth_video"):
        src = a.get("src") or a.get("src_webm") or ""
        yt = _youtube(src)
        body = f'<iframe src="{_esc(yt)}"></iframe>' if yt else (f'<video controls><source src="{_esc(src)}"></video>' if src else "")
        return f'<div class="et_pb_module et_pb_video">{body}</div>' if body else ""
    return None


def render(content):
    """Raw Divi shortcode content (as the REST API sends it) to Divi-style module HTML."""
    c = content
    # wpautop wraps shortcodes in paragraphs and line breaks; those wrappers are not page text
    c = re.sub(r"<p>\s*(\[/?et_pb_[^\]]*\])", r"\1", c)
    c = re.sub(r"(\[/?et_pb_[^\]]*\])\s*(?:</p>|<br\s*/?>)", r"\1", c)
    out = []; pos = 0; stack = []; skipping = 0
    for m in TAG.finditer(c):
        if not skipping:
            out.append(c[pos:m.start()])
        pos = m.end()
        closing, name, raw = m.group(1) == "/", m.group(2), m.group(3)
        if closing:
            if stack and stack[-1][0] == name:
                n, a, skip = stack.pop()
                if skip:
                    skipping -= 1
                elif not skipping:
                    out.append(_close(n, a))
            continue
        a = _attrs(raw)
        if name in SKIP:
            # self-closing modules carry no closing tag; only skip ahead when this one has one
            if re.search(r"\[/et_pb_" + re.escape(name) + r"\]", c[pos:]):
                stack.append((name, a, True)); skipping += 1
            continue
        if skipping:
            if re.search(r"\[/et_pb_" + re.escape(name) + r"\]", c[pos:]):
                stack.append((name, a, False))
            continue
        one = _single(name, a)
        if one is not None:
            out.append(one)
            if re.match(r"\s*\[/et_pb_" + re.escape(name) + r"\]", c[pos:]):
                stack.append((name, a, True)); skipping += 1   # an empty closing tag right after: swallow it
            continue
        out.append(_open(name, a)); stack.append((name, a, False))
    if not skipping:
        out.append(c[pos:])
    while stack:
        n, a, skip = stack.pop()
        if not skip:
            out.append(_close(n, a))
    return '<div class="et_builder_inner_content">' + "".join(out) + "</div>"
