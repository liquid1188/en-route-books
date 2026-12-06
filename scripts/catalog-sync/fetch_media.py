"""Step 2. Fetch the public page for posts the API returns unrendered, then the size table for every image used."""
import json, os, re, time, urllib.request, sys
import paths  # noqa: F401
from paths import WP
from concurrent.futures import ThreadPoolExecutor
posts=json.load(open('raw/posts.json'))
UA={"User-Agent":"Mozilla/5.0 (catalog sync for En Route redesign)"}
def get(url, tries=4, nocache=False):
    h={**UA, **({"Cache-Control":"no-cache","Pragma":"no-cache"} if nocache else {})}
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=90) as r: return r.read()
        except Exception as e:
            print("retry",url,e,file=sys.stderr); time.sleep(2+2*i)
    return None
os.makedirs('raw/html',exist_ok=True)
short=[p['slug'] for p in posts if '[et_pb_' in p['content']['rendered'] or 'et_pb_' not in p['content']['rendered']]
# also refresh any page saved earlier, so a saved copy never goes stale while parse might still read it
short+= [p['slug'] for p in posts if p['slug'] not in short and os.path.exists(f"raw/html/{p['slug']}.html")]
modified={p['slug']:p.get('modified','') for p in posts}
def page(slug):
    # A page is downloaded again when WordPress says the post changed since the copy here was made.
    fn=f'raw/html/{slug}.html'; stamp=fn+'.mod'
    fresh=os.path.exists(fn) and os.path.getsize(fn)>5000 and os.path.exists(stamp) and open(stamp).read().strip()==modified.get(slug,'')
    if fresh and "--refetch" not in sys.argv: return
    # Bluehost keeps a cached copy of each page for up to two hours, so a page fetched right after an edit can be the
    # old one. The page says when it was last changed; if that is not the change WordPress reports, ask again past the
    # cache, and if it is still old, save it without the stamp so the next run fetches it again.
    want=(modified.get(slug,'') or '')[:19]
    def stamp_of(b):
        m=re.search(rb'article:modified_time" content="([^"]{19})',b or b'')
        return m.group(1).decode() if m else None
    b=get(f'{WP}/{slug}/')
    if b and want and stamp_of(b) not in (None,want):
        b2=get(f'{WP}/{slug}/?nocache={want.replace(":","").replace("-","")}', nocache=True)
        if b2 and len(b2)>5000: b=b2
    if b and len(b)>5000 and b'et_pb_' not in b:
        # WordPress forwards its public pages to the new site; that page is not the WordPress one, so never keep it
        print("not a WordPress page (forwarded):", slug, file=sys.stderr); b=None
    if b and len(b)>5000:
        open(fn,'wb').write(b)
        if want and stamp_of(b) not in (None,want):
            print("WordPress is still serving an older copy of", slug, "- will fetch it again next run", file=sys.stderr)
            if os.path.exists(stamp): os.remove(stamp)
        else:
            open(stamp,'w').write(modified.get(slug,''))
    else: print("kept the earlier copy of", slug, file=sys.stderr)
with ThreadPoolExecutor(4) as ex: list(ex.map(page, short))
print("html pages:",len([f for f in os.listdir('raw/html') if f.endswith('.html')]))
# media ids
ids=set()
for p in posts:
    if p.get('featured_media'): ids.add(p['featured_media'])
    for m in re.findall(r'wp-image-(\d+)', p['content']['rendered'].split('et_pb_blog_grid')[0]): ids.add(int(m))
for fn in os.listdir('raw/html'):
    if not fn.endswith('.html'): continue
    for m in re.findall(r'wp-image-(\d+)', open('raw/html/'+fn,encoding='utf-8',errors='ignore').read().split('et_pb_blog_grid')[0]): ids.add(int(m))
ids=sorted(ids); print("media ids:",len(ids))
media={}
if os.path.exists('raw/media.json'): media={int(k):v for k,v in json.load(open('raw/media.json')).items()}
todo=[i for i in ids if i not in media]
chunks=[todo[i:i+80] for i in range(0,len(todo),80)]
def fetch(ch):
    url=WP+"/wp-json/wp/v2/media?per_page=100&include="+",".join(map(str,ch))+"&_fields=id,source_url,alt_text,media_details,mime_type"
    b=get(url); return json.loads(b) if b else []
with ThreadPoolExecutor(3) as ex:
    for res in ex.map(fetch, chunks):
        for m in res:
            md=m.get('media_details') or {}
            media[m['id']]={"src":m['source_url'],"w":md.get('width'),"h":md.get('height'),"mime":m.get('mime_type'),
                            "sizes":{k:[v['source_url'],v['width'],v['height']] for k,v in (md.get('sizes') or {}).items()}}
json.dump(media,open('raw/media.json','w'))
print("media fetched:",len(media))
