"""Shared HTML block rendering."""
import re
from erparse import plain


def render_blocks(blocks, epigraph=False):
    """blocks: [{h, tag, quote, li}] -> html string."""
    out = []; i = 0; n = len(blocks)
    while i < n:
        b = blocks[i]
        if b.get("li"):
            items = []
            while i < n and blocks[i].get("li"):
                items.append(f"<li>{blocks[i]['h']}</li>"); i += 1
            out.append("<ul>" + "".join(items) + "</ul>"); continue
        tag = b.get("tag", "p")
        if tag in ("h2", "h3", "h4", "h5", "h6") or tag == "h":
            out.append(f"<h4>{plain(b['h'])}</h4>")
        elif b.get("quote"):
            out.append(f"<blockquote><p>{b['h']}</p></blockquote>")
        else:
            cls = ' class="epigraph"' if (epigraph and i == 0) else ""
            out.append(f"<p{cls}>{b['h']}</p>")
        i += 1
    s = "".join(out)
    s = s.replace("</blockquote><blockquote>", "")
    return s


