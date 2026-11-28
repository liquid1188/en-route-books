"""Where things live. Every step imports this first; it also moves into the work folder."""
import os
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
REPO = str(HERE.parents[1])                 # the site repository
WORK = HERE / "work"                        # downloads, caches and in-between files; never committed
WORK.mkdir(exist_ok=True)
os.chdir(WORK)


def here(name):
    """A file kept beside the scripts (overrides.json and the like)."""
    return str(HERE / name)
