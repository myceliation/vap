import json, subprocess, time, os, pickle
from concurrent.futures import ThreadPoolExecutor
from shapely.geometry import box
U=pickle.load(open("raw/union.pkl","rb")).buffer(0.1)
EP="https://maps.mail.ru/osm/tools/overpass/api/interpreter"
W,S,E,N=-76.55,37.9,-73.1,42.3
Q={
 "coast": 'way["natural"="coastline"]({bb});out geom qt;',
 "roads": 'way["highway"~"^(motorway|trunk)$"]({bb});out tags geom qt;',
 "water": '(way["waterway"="river"]({bb});way["natural"="water"]["water"~"reservoir|lake|river"]({bb});relation["natural"="water"]({bb}););out body geom qt;',
 "parks": '(relation["boundary"="protected_area"]({bb});way["boundary"="protected_area"]({bb});relation["leisure"="nature_reserve"]({bb});relation["boundary"="national_park"]({bb});way["leisure"="nature_reserve"]({bb}););out body geom qt;',
}
tiles=[]
y=S
while y<N:
    x=W
    while x<E:
        b=(y,x,min(y+1,N),min(x+1,E))
        if U.intersects(box(b[1],b[0],b[3],b[2])): tiles.append(b)
        x+=1
    y+=1
jobs=[(k,b) for k in Q for b in tiles]
os.makedirs("raw/b",exist_ok=True)
def run(j):
    k,b=j; fn="raw/b/%s_%.1f_%.1f.json"%(k,b[0],b[1])
    if os.path.exists(fn):
        try: json.load(open(fn)); return fn,"cached"
        except: pass
    q="[out:json][timeout:170];"+Q[k].replace("{bb}","%f,%f,%f,%f"%b)
    for a in range(4):
        subprocess.run(["curl","-s","-m","190",EP,"--data-urlencode","data="+q,"-o",fn])
        try: d=json.load(open(fn)); return fn,len(d["elements"])
        except: time.sleep(15+a*10)
    return fn,"FAIL"
with ThreadPoolExecutor(3) as ex:
    for r in ex.map(run,jobs): print(*r,flush=True)
