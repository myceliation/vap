import json,subprocess,urllib.parse,time,sys,pickle
sys.path.insert(0,'scripts')
from curated import C
from shapely.geometry import Point
W=json.load(open('raw/wcoords.json'))
U=pickle.load(open('raw/union.pkl','rb')).buffer(0.05)
cache={}
try: cache=json.load(open('raw/geocache.json'))
except: pass
def nom(q):
    if q in cache: return cache[q]
    url="https://nominatim.openstreetmap.org/search?"+urllib.parse.urlencode({'q':q,'format':'json','limit':1,'viewbox':'-76.6,42.4,-72.9,37.9','bounded':1})
    r=subprocess.run(["curl","-s","-m","20","-A","DecayAtlas/0.1 (github.com/myceliation)",url],capture_output=True,text=True)
    time.sleep(1.1)
    try: d=json.loads(r.stdout); res=[float(d[0]['lat']),float(d[0]['lon']),d[0].get('display_name','')] if d else None
    except: res=None
    cache[q]=res; return res
out=[];miss=[]
for name,g,cat,st,note,src in C:
    ll=None
    if isinstance(g,tuple): ll=list(g)
    elif g.startswith('wiki:'):
        w=W.get(g[5:]); ll=w[:2] if w else None
        if not ll:
            r=nom(name); ll=r[:2] if r else None
    else:
        r=nom(g[4:]); ll=r[:2] if r else None
        if not ll:
            r=nom(name); ll=r[:2] if r else None
    if not ll: miss.append(name); continue
    if not U.contains(Point(ll[1],ll[0])): miss.append(name+' (outside region)'); continue
    out.append(dict(n=name,a=round(ll[0],5),o=round(ll[1],5),cat=cat,st=st,note=note,src=src,approx=isinstance(g,tuple) and 'Approximate' in note))
json.dump(cache,open('raw/geocache.json','w'))
json.dump(out,open('raw/curated_geo.json','w'),indent=0)
print(len(out),'placed; missing:',miss)
