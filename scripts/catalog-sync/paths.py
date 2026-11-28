"""Where things live. Every step imports this first; it also moves into the work folder."""
import os
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
REPO = str(HERE.parents[1])                 # the site repository
WORK = HERE / "work"                        # downloads, caches and in-between files; never committed
WORK.mkdir(exist_ok=True)
os.chdir(WORK)


# Where WordPress lives. Today that is the public address. When the domain moves to the new site, WordPress
# moves to its own address (a subdomain such as wp.enroutebooksandmedia.com) and only this value changes:
# change "wpOrigin" in src/_data/site.json (the editor's Settings show it too). WP_ORIGIN overrides it for a test run.
def _site_wp():
    import json
    try:
        return json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "src", "_data", "site.json"))).get("wpOrigin")
    except Exception:
        return None
WP = (os.environ.get("WP_ORIGIN") or _site_wp() or "https://enroutebooksandmedia.com").rstrip("/")


def here(name):
    """A file kept beside the scripts (overrides.json and the like)."""
    return str(HERE / name)
