import json, subprocess, time, os, pickle, sys
from concurrent.futures import ThreadPoolExecutor
from shapely.geometry import box
U=pickle.load(open("raw/union.pkl","rb"))
EP="https://maps.mail.ru/osm/tools/overpass/api/interpreter"
W,S,E,N=-76.45,37.99,-73.18,42.18
step=0.5
tiles=[]
y=S
while y<N:
    x=W
    while x<E:
        b=(y,x,min(y+step,N),min(x+step,E))
        if U.intersects(box(b[1],b[0],b[3],b[2])): tiles.append(b)
        x+=step
    y+=step
print(len(tiles),"tiles")
def q(b):
    bb="%f,%f,%f,%f"%b
    return f"""[out:json][timeout:170];
(
  nwr[~"^(abandoned|disused|ruins)(:.*)?$"~"."]({bb});
  nwr["historic"="ruins"]({bb});
  nwr["building"~"^(ruins|abandoned|collapsed|derelict|damaged)$"]({bb});
  nwr["shop"="vacant"]({bb});
  nwr["vacant"="yes"]({bb});
  nwr["landuse"="brownfield"]({bb});
  way["railway"="abandoned"]({bb});
  nwr["historic"="ghost_town"]({bb});
  nwr["historic"~"^(mine|mine_shaft|adit|charcoal_pile|kiln|furnace)$"]({bb});
);
out tags geom qt;"""
os.makedirs("raw/w",exist_ok=True)
def run(b):
    fn="raw/w/%.2f_%.2f.json"%(b[0],b[1])
    if os.path.exists(fn):
        try: json.load(open(fn)); return fn,"cached"
        except: pass
    for a in range(4):
        subprocess.run(["curl","-s","-m","190",EP,"--data-urlencode","data="+q(b),"-o",fn])
        try: d=json.load(open(fn)); return fn,len(d["elements"])
        except: time.sleep(15+a*10)
    return fn,"FAIL"
with ThreadPoolExecutor(3) as ex:
    for r in ex.map(run,tiles): print(*r, flush=True)
