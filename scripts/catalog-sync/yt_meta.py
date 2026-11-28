"""Real titles and channels for the YouTube videos on book pages, from YouTube's public oEmbed address
(no key needed). A video YouTube reports as removed or private is dropped from the page.
Results are cached in work/yt_meta.json, so only new videos are looked up. --offline uses the cache only."""
import json, os, sys, time, urllib.request, urllib.error
import paths
OFF = "--offline" in sys.argv
cache_f = "yt_meta.json"
cache = json.load(open(cache_f)) if os.path.exists(cache_f) else {}
bf = f"{paths.REPO}/src/_data/books.json"
books = json.load(open(bf))
ids = sorted({v["id"] for b in books for v in b.get("videos") or [] if v.get("id")})
UA = {"User-Agent": "Mozilla/5.0 (catalog sync for En Route)"}
looked = 0
for i in ids:
    if i in cache or OFF:
        continue
    url = f"https://www.youtube.com/oembed?url=https://www.youtube.com/watch?v={i}&format=json"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30) as r:
            d = json.loads(r.read().decode("utf-8"))
        cache[i] = {"title": d.get("title", ""), "channel": d.get("author_name", "")}
    except urllib.error.HTTPError as e:
        if e.code in (400, 401, 403, 404):
            cache[i] = {"gone": e.code}          # removed, private, or not embeddable
        else:
            continue                              # try again next run
    except Exception:
        continue
    looked += 1; time.sleep(0.15)
json.dump(cache, open(cache_f, "w"), indent=0, sort_keys=True)
gone = 0
for b in books:
    keep = []
    for v in b.get("videos") or []:
        m = cache.get(v.get("id"), {})
        if m.get("gone"):
            gone += 1; continue
        if m.get("title") and not v.get("title"):
            v["title"] = m["title"]
        if m.get("channel"):
            v["channel"] = m["channel"]
        keep.append(v)
    b["videos"] = keep
json.dump(books, open(bf, "w"), ensure_ascii=False, separators=(",", ":"))
print(f"yt_meta: {len(ids)} videos, {looked} looked up, {gone} unavailable and left off")
