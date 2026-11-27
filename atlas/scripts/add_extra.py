import json,glob,re,pickle,sys
sys.path.insert(0,'scripts')
from geo import rel_polygon
from shapely.geometry import Point,Polygon
from shapely.strtree import STRtree
d=json.load(open('raw/sites_unrated.json'))
meta=d['meta']; S=d['sites']
REGION=pickle.load(open('raw/region.pkl','rb')); T=STRtree([c['poly'] for c in REGION])
def county(lat,lon):
    p=Point(lon,lat)
    for i in T.query(p):
        if REGION[i]['poly'].contains(p): return int(i)
    i=T.nearest(p); return int(i) if REGION[i]['poly'].distance(p)<0.02 else None
for k,l in (("youth","Former youth camps"),("campus","Campuses, mansions and limbo buildings"),("preserve","Land trust preserves")):
    if k not in [c[0] for c in meta['cats']]: meta['cats'].append([k,l])
CI={k:i for i,(k,_) in enumerate(meta['cats'])}
meta['cond']=["As mapped in OpenStreetMap","Standing, abandoned","Partly demolished or burned","Limbo: owned, vacant, awaiting a buyer","Reused, reopened or public","Demolished","Condition not verified"]
CMAP={"standing":1,"partial":2,"limbo":3,"reused":4,"demolished":5,"unknown":6}
for s in S: s['cd']=0
n=0
for c in json.load(open('raw/curated_geo.json')):
    k=county(c['a'],c['o'])
    if k is None: print('no county',c['n']); continue
    S.append({"i":"cu%d"%n,"a":c['a'],"o":c['o'],"c":CI[c['cat']],"s":meta['states'].index('documented'),"l":{"youth":"Former youth camp","recreation":"Defunct resort or park","institution":"Former institution","military":"Former military or radar site","campus":"Limbo property"}[c['cat']],
              "n":c['n'],"k":k,"cd":CMAP[c['st']],"x":{"Notes":c['note']},"src":c['src'],"cur":1}); n+=1
# drop older duplicates of researched sites (same name stem within ~1.5 km)
import re as _re
def stem(t): return ' '.join(_re.sub(r'[^a-z0-9 ]','',t.lower().replace("the ","")).split()[:2])
cur=[x for x in S if x.get('cur')]
keep=[]
for x in S:
    if not x.get('cur') and x.get('n'):
        dup=any(stem(c['n'])==stem(x['n']) and abs(c['a']-x['a'])<0.014 and abs(c['o']-x['o'])<0.018 for c in cur)
        if dup: continue
    keep.append(x)
print('duplicates removed',len(S)-len(keep)); S[:]=keep
# land-trust preserves
pat=re.compile(r'land trust|conservancy|natural lands|nature conservancy|conservation foundation|audubon|open space institute|heritage conservancy|land conservation|open land|preservation land|conservation trust|wildlands',re.I)
seen={}
for f in glob.glob('raw/b/parks_*.json'):
    for e in json.load(open(f))['elements']:
        seen[(e['type'],e['id'])]=e
m=0
for (ty,i),e in seen.items():
    t=e.get('tags',{}); op=t.get('operator') or t.get('owner') or ''
    if not pat.search(op): continue
    try:
        if ty=='relation': p=rel_polygon(e)
        else:
            g=[(q['lon'],q['lat']) for q in e.get('geometry',[]) if q]
            p=Polygon(g).buffer(0) if len(g)>3 and g[0]==g[-1] else None
    except Exception: p=None
    if p is None or p.is_empty: continue
    rp=p.representative_point(); k=county(rp.y,rp.x)
    if k is None: continue
    import math
    ac=p.area*(111320**2)*math.cos(math.radians(rp.y))/4046.86
    if ac<5: continue
    x={"Owner or operator":op}
    if t.get('access'): x["Access"]=t['access']
    if t.get('opening_hours'): x["Hours"]=t['opening_hours']
    S.append({"i":ty[0]+str(i),"a":round(rp.y,5),"o":round(rp.x,5),"c":CI['preserve'],"s":meta['states'].index('documented'),"l":"Land trust preserve","n":t.get('name') or 'Unnamed preserve',"k":k,"cd":4,"A":round(ac),"x":x}); m+=1
print('curated',n,'preserves',m,'total',len(S))
json.dump(d,open('site/data/sites.json','w'),separators=(',',':'),ensure_ascii=False)
