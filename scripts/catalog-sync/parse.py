"""Step 3. Read every post into a structured record: title, byline, cover, purchase links, sections, images."""
import json, os, re, html, collections, pickle, sys
import paths  # noqa: F401
import divi
from bs4 import BeautifulSoup
from erparse import *
from erbook import *
posts=json.load(open('raw/posts.json'))
cats_raw=json.load(open('raw/categories.json'))
media=json.load(open('raw/media.json'))
SUBJ={"Business and Education":"Business and Education","Catholic Faith and Morals":"Faith and Morals","Catholic Memoirs":"Biography and Memoirs",
      "Catholic Philosophy Books":"Philosophy","Catholic Poetry":"Poetry","Catholic Popular Fiction":"Literary Works","Catholic Popular Spirituality":"Spirituality",
      "Catholic Practical Theology":"Practical Theology","Children's Books":"Children's Books","Deacon James Keating Collection":"Deacon James Keating Collection",
      "Faith/Science Books":"Faith and Science","Mary, Our Blessed Mother":"Mary, Our Blessed Mother","The Dianne Ahern Collection":"Dianne Ahern Collection",
      "Why be Catholic?":"Why Be Catholic?","Young Adult Fiction":"Young Adult Fiction","Uncategorized":"Uncategorized","Catholic Special Interests":"Catholic Special Interests"}
cats={c['id']:SUBJ.get(html.unescape(c['name']),html.unescape(c['name'])) for c in cats_raw}
known={p['slug'] for p in posts}
def root_for(p):
    # A saved copy of the public page is used only when it matches the post's current version, or when WordPress
    # sends the post unrendered (so there is nothing better). An old copy kept from an earlier version would
    # otherwise hide every later edit, such as a price change.
    fn=f"raw/html/{p['slug']}.html"; stamp=fn+'.mod'
    c=p['content']['rendered']; unrendered='[et_pb_' in c or 'et_pb_' not in c
    current=os.path.exists(stamp) and open(stamp).read().strip()==p.get('modified','')
    saved=open(fn,encoding='utf-8',errors='ignore').read() if os.path.exists(fn) else ''
    if 'et_pb_' not in saved: saved=''   # not a page WordPress drew (e.g. the new site, after a redirect)
    if saved and (current or unrendered):
        s=BeautifulSoup(saved,'lxml')
        return s.select_one('.et_builder_inner_content') or s.select_one('.entry-content') or s.select_one('#main-content') or s
    if divi.is_divi(c):
        # WordPress now forwards its public pages to the new site, so the shortcodes are drawn here
        return BeautifulSoup(divi.render(c),'lxml').select_one('.et_builder_inner_content')
    return BeautifulSoup(c,'lxml')
out={}
for n,p in enumerate(posts):
    try:
        out[p['slug']]=parse_post(p, root_for(p), media, known, cats)
    except Exception as e:
        import traceback; print("FAIL",p['slug'],e); traceback.print_exc(); break
# strip non-picklable nodes
for b in out.values():
    b['_embeds_raw']=[(str(n),w,h) for n,w,h in b.pop('_embeds')]
pickle.dump(out,open('parsed1.pkl','wb'))
print("parsed",len(out))
st=collections.Counter()
for b in out.values():
    st['title_found']+=b['_titleFound']; st['byline']+=bool(b['byline']); st['cover']+=bool(b['_cover']); st['desc']+=bool(b['desc']); st['price']+=bool(b['priceLine']); st['formats']+=bool(b['_formats']); st['notes']+=bool(b['notes'])
    for s in b['_sections']: st['sec:'+s['kind']]+=1
print(dict(st))
