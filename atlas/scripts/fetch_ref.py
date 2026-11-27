import json, subprocess, time, os, pickle
from concurrent.futures import ThreadPoolExecutor
from shapely.geometry import box
U=pickle.load(open("raw/union.pkl","rb")).buffer(0.15)
EP="https://maps.mail.ru/osm/tools/overpass/api/interpreter"
W,S,E,N=-76.6,37.85,-73.0,42.35
Q={
 "places":'node["place"~"^(city|town|village)$"]({bb});out qt;',
 "springs":'node["natural"="spring"]({bb});out qt;',
 "nbhd":'node["place"~"^(suburb|quarter|neighbourhood|hamlet)$"]({bb});out qt;',
 "streams":'way["waterway"~"^(stream|river|canal)$"]({bb});out geom qt;',
}
os.makedirs("raw/r",exist_ok=True)
jobs=[]
for k in Q:
    step=1 if k!="streams" else 0.5
    y=S
    while y<N:
        x=W
        while x<E:
            b=(y,x,min(y+step,N),min(x+step,E))
            if U.intersects(box(b[1],b[0],b[3],b[2])): jobs.append((k,b))
            x+=step
        y+=step
def run(j):
    k,b=j; fn="raw/r/%s_%.2f_%.2f.json"%(k,b[0],b[1])
    if os.path.exists(fn):
        try: json.load(open(fn)); return fn,"cached"
        except: pass
    q="[out:json][timeout:170];"+Q[k].replace("{bb}","%f,%f,%f,%f"%b)
    for a in range(4):
        subprocess.run(["curl","-s","-m","190",EP,"--data-urlencode","data="+q,"-o",fn])
        try: return fn,len(json.load(open(fn))["elements"])
        except: time.sleep(15+a*10)
    return fn,"FAIL"
with ThreadPoolExecutor(3) as ex:
    res=list(ex.map(run,jobs))
print(len(res),"jobs; failed:",[r for r in res if r[1]=="FAIL"])
