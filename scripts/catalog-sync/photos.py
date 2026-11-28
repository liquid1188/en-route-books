"""Step 6. Download author photos that are new since the first draft and crop each to a square headshot around the face."""
import pickle, json, os, re, io, sys, urllib.request, time
import numpy as np, cv2
from PIL import Image, ImageOps
from concurrent.futures import ThreadPoolExecutor
from erfinal import build_media_index, base_upload
from paths import REPO, here
st=pickle.load(open('stage2.pkl','rb')); P=st['P']
media=json.load(open('raw/media.json')); midx=build_media_index(media)
# Face detection files ship with opencv-python 4.x. Set HAAR_DIR if your install keeps them elsewhere.
HAAR=os.environ.get("HAAR_DIR") or getattr(getattr(cv2,"data",None),"haarcascades",None) or "cvdata/cv2/data/"
casc=cv2.CascadeClassifier(os.path.join(HAAR,'haarcascade_frontalface_default.xml'))
casc2=cv2.CascadeClassifier(os.path.join(HAAR,'haarcascade_frontalface_alt2.xml'))
if casc.empty() or casc2.empty(): raise SystemExit("Face detection files not found. Install opencv-python-headless<5 or set HAAR_DIR.")
os.makedirs('photos_raw',exist_ok=True); os.makedirs('photos_new',exist_ok=True)
UA={"User-Agent":"Mozilla/5.0 (catalog sync for En Route redesign)"}
def original(src):
    src=src.replace("http://","https://").replace("sst.hgs.mybluehost.me","enroutebooksandmedia.com").replace("https://www.enroutebooksandmedia.com","https://enroutebooksandmedia.com")
    m=midx.get(base_upload(src))
    if m:
        # largest variant up to ~1600px wide
        return m['src']
    return base_upload(src) if re.search(r'-\d+x\d+\.', src) else src
def fetch(url):
    fn='photos_raw/'+re.sub(r'[^A-Za-z0-9._-]+','_',url.split('/wp-content/uploads/')[-1])[-120:]
    if os.path.exists(fn) and os.path.getsize(fn)>500: return fn
    for u in (url,):
        try:
            with urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=60) as r: data=r.read()
            open(fn,'wb').write(data); return fn
        except Exception as e:
            err=e
    return None
# Every person with a picture on the old site is cropped here, the first draft's photos included, so all
# headshots share one framing. People in overrides.json photoKeep have a photo chosen by hand and are left alone.
OV=json.load(open(os.path.join(REPO,'scripts/catalog-sync/overrides.json')))
KEEP=set(OV.get('photoKeep',[]))|set(OV.get('photoSkip',[]))
todo=[(k,p) for k,p in P.items() if p['_photoSrcs'] and not p['org'] and p['slug'] not in KEEP]
print("to process:",len(todo))
def job(kp):
    k,p=kp
    for src in p['_photoSrcs'][:2]:
        fn=fetch(original(src)) or fetch(src.replace("http://","https://"))
        if fn: return (k,fn,src)
    return (k,None,None)
with ThreadPoolExecutor(6) as ex: got=list(ex.map(job,todo))
report=[]
for k,fn,src in got:
    p=P[k]
    if not fn: report.append((k,'download failed')); continue
    try:
        im=Image.open(fn); im=ImageOps.exif_transpose(im).convert('RGB')
    except Exception as e:
        report.append((k,'bad image')); continue
    W,H=im.size
    if min(W,H)<110: report.append((k,f'too small {W}x{H}')); continue
    arr=np.array(im); gray=cv2.cvtColor(arr,cv2.COLOR_RGB2GRAY)
    scale=1.0
    if max(W,H)>1400:
        scale=1400/max(W,H); gray=cv2.resize(gray,(int(W*scale),int(H*scale)))
    faces=[]
    for c,mn in ((casc,6),(casc2,4)):
        f=c.detectMultiScale(gray,scaleFactor=1.1,minNeighbors=mn,minSize=(int(min(gray.shape)*0.08),)*2)
        if len(f): faces=[tuple(int(v/scale) for v in x) for x in f]; break
    faces=sorted(faces,key=lambda f:-f[2]*f[3])
    note=''
    if faces:
        big=[f for f in faces if f[2]*f[3] >= 0.45*faces[0][2]*faces[0][3]]
        if len(big)>=2 and W> H*1.15:
            report.append((k,f'group photo ({len(big)} faces) skipped')); continue
        x,y,w,h=faces[0]
        # head and shoulders: the square is about three faces wide, and the face's centre sits 47% of the
        # way down, which leaves the whole head with room above it (the detector's box stops at the brow)
        side=min(W,H,max(w,h)*3.1)
        cx=x+w/2; top_f=(y+h*0.5)-side*0.47
        note=f'face {w}x{h}'
    else:
        side=min(W,H); cx=W/2; top_f=0 if H>=W else (H-side)/2
        note='no face: top/center crop'
    left=int(round(min(max(cx-side/2,0),W-side))); top=int(round(min(max(top_f,0),H-side)))
    crop=im.crop((left,top,left+int(side),top+int(side)))
    if crop.size[0]>480: crop=crop.resize((480,480),Image.LANCZOS)
    out=f"photos_new/{p['slug']}.jpg"
    crop.save(out,quality=88,optimize=True)
    report.append((k,f'ok {crop.size[0]}px {note}'))
json.dump(report,open('photos_report.json','w'),indent=0)
import collections
print(collections.Counter(r[1].split(' ')[0] if r[1].startswith('ok') else r[1].split('(')[0].split(' 1')[0] for r in report))
print([r for r in report if not r[1].startswith('ok')][:30])
