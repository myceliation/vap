import json,sys; sys.path.insert(0,'scripts')
from geo import rel_polygon
from shapely.ops import unary_union
from shapely.geometry import mapping
d=json.load(open('raw/counties_wide.json'))['elements']
st={e['tags']['name']:rel_polygon(e) for e in d if e['tags'].get('admin_level')=='4'}
nj=st['New Jersey']
C=[]
for e in d:
    if e['tags'].get('admin_level')!='6': continue
    p=rel_polygon(e)
    if p is None or p.is_empty: continue
    stn=[k for k,v in st.items() if v.contains(p.representative_point())]
    C.append(dict(name=e['tags'].get('name'),id=e['id'],poly=p,state=stn[0] if stn else ''))
for c in C: c['ring']=None
for c in C:
    if c['state']=='New Jersey': c['ring']=0
r0=unary_union([nj])
r1=[c for c in C if c['ring'] is None and c['poly'].buffer(0.003).intersects(nj)]
for c in r1: c['ring']=1
u1=unary_union([nj]+[c['poly'] for c in r1])
for c in C:
    if c['ring'] is None and c['poly'].buffer(0.003).intersects(u1): c['ring']=2
sel=[c for c in C if c['ring'] is not None]
import pickle; pickle.dump(sel,open('raw/region.pkl','wb')); pickle.dump(st,open('raw/states.pkl','wb'))
U=unary_union([c['poly'] for c in sel]); print(len(sel), U.bounds)
pickle.dump(U,open('raw/union.pkl','wb'))
