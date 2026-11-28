"""Step 1. Download posts, pages, categories and tags from the live site's WordPress REST API into work/raw/."""
import json, os, sys, time, urllib.request, urllib.error
import paths  # noqa: F401  (moves into the work folder)
BASE="https://enroutebooksandmedia.com/wp-json/wp/v2"
os.makedirs("raw", exist_ok=True)
def get(url, tries=4):
    for i in range(tries):
        try:
            req=urllib.request.Request(url, headers={"User-Agent":"Mozilla/5.0 (catalog sync for En Route redesign)"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.loads(r.read().decode("utf-8")), dict(r.headers)
        except urllib.error.HTTPError as e:
            if e.code==400: return None, {}
            print("HTTP", e.code, url, file=sys.stderr); time.sleep(2+2*i)
        except Exception as e:
            print("ERR", e, url, file=sys.stderr); time.sleep(2+2*i)
    raise SystemExit("failed "+url)
def paged(kind, fields, per=50):
    out=[]; page=1
    while True:
        url=f"{BASE}/{kind}?per_page={per}&page={page}&_fields={fields}"
        data,h=get(url)
        if not data: break
        out+=data
        tp=int(h.get("X-WP-TotalPages") or h.get("x-wp-totalpages") or 1)
        print(kind, "page", page, "/", tp, "got", len(data), flush=True)
        if page>=tp: break
        page+=1
    return out
FIELDS={"posts":("id,date,modified,slug,status,link,title,content,excerpt,categories,tags,featured_media",50),
        "pages":("id,date,modified,slug,status,link,title,content,parent,featured_media",50),
        "categories":("id,name,slug,count,parent,description",100),
        "tags":("id,name,slug,count",100)}
for which in (sys.argv[1:] or list(FIELDS)):
    fields,per=FIELDS[which]
    d=paged(which,fields,per=per)
    json.dump(d, open(f"raw/{which}.json","w"), ensure_ascii=False)
    print(which, len(d))
