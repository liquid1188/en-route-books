"""After attention.py: email the list of books missing details to En Route, so it can be fixed in WordPress.
Sends through Resend from Lickity Split's address. Needs the RESEND_API_KEY secret; without it this does
nothing. Recipients come from NOTICE_TO (and NOTICE_CC) in the workflow. attention.md lists each problem once,
so each book is emailed once.

Run with --test to send a sample to NOTICE_CC only."""
import json, os, re, sys, urllib.request
import paths  # noqa: F401  (moves into the work folder)

key = os.environ.get("RESEND_API_KEY", "").strip()
if not key:
    key = os.environ.get("RESEND_KEY_ANY", "").strip()   # saved under another name in GitHub
to = [a.strip() for a in os.environ.get("NOTICE_TO", "").split(",") if a.strip()]
cc = [a.strip() for a in os.environ.get("NOTICE_CC", "").split(",") if a.strip()]
test = "--test" in sys.argv

if not key:
    print("notify: no RESEND_API_KEY, skipped"); sys.exit(0)

if test:
    items = ["- [A sample book](https://wp.example.com/sample/): no description. New site page: /books/sample/"]
    to, cc = (cc or to), []
else:
    try:
        lines = [l.rstrip("\n") for l in open("attention.md")]
    except FileNotFoundError:
        lines = []
    items = [l for l in lines if l.startswith("- ")]
if not items or not to:
    print("notify: nothing to send"); sys.exit(0)

site = "https://enroutebooksandmedia.com"

def plain(l):
    l = l[2:]
    l = re.sub(r"\[([^\]]+)\]\(([^)]*)\)", lambda m: m.group(1) + (f" ({m.group(2)})" if m.group(2) else ""), l)
    return "- " + l.replace("New site page: /", f"On the site: {site}/")

n = len(items)
body = (("This is a test of the En Route website notices.\n\n" if test else "")
        + f"{'This book was' if n == 1 else 'These books were'} added or changed in WordPress and "
        f"{'is' if n == 1 else 'are'} missing something the website needs:\n\n"
        + "\n".join(plain(l) for l in items)
        + f"\n\nPlease fix it in WordPress. The website picks up the change within the hour, or right away if you press the button at {site}/refresh.\n\n"
        "Sent automatically by the En Route website. Questions: Andrew Likoudis, arlikoudis@gmail.com\n")
msg = {"from": "Andrew Likoudis, Lickity Split <hello@lickitysplitweb.com>", "to": to,
       "subject": ("Test: " if test else "") + f"En Route: {n} book{'s' if n != 1 else ''} missing details",
       "text": body, "reply_to": "arlikoudis@gmail.com"}
if cc:
    msg["cc"] = cc
req = urllib.request.Request("https://api.resend.com/emails", data=json.dumps(msg).encode(),
                             headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json",
                                      "User-Agent": "en-route-catalog-sync"})
try:
    with urllib.request.urlopen(req, timeout=30) as r:
        print("notify: sent", r.status, ", ".join(to))
except Exception as e:   # a failed email never stops the copy
    print("notify: could not send:", e)
