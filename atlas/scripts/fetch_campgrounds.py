import json,subprocess,time,os,pickle
from concurrent.futures import ThreadPoolExecutor
from shapely.geometry import box
U=pickle.load(open("raw/union.pkl","rb")).buffer(0.05)
EP="https://maps.mail.ru/osm/tools/overpass/api/interpreter"
W,S,E,N=-76.6,37.85,-73.0,42.35
jobs=[];y=S
while y<N:
    x=W
    while x<E:
        b=(y,x,min(y+1,N),min(x+1,E))
        if U.intersects(box(b[1],b[0],b[3],b[2])): jobs.append(b)
        x+=1
    y+=1
os.makedirs("raw/cg",exist_ok=True)
def run(b):
    fn="raw/cg/%.2f_%.2f.json"%(b[0],b[1]); bb="%f,%f,%f,%f"%b
    if os.path.exists(fn):
        try: return len(json.load(open(fn))["elements"])
        except: pass
    q=f'[out:json][timeout:170];(nwr["tourism"~"^(camp_site|caravan_site)$"]({bb});nwr["leisure"="summer_camp"]({bb});nwr[~"^(disused|abandoned|was):(tourism|leisure)$"~"camp"]({bb}););out tags center qt;'
    for a in range(4):
        subprocess.run(["curl","-s","-m","190",EP,"--data-urlencode","data="+q,"-o",fn])
        try: return len(json.load(open(fn))["elements"])
        except: time.sleep(10)
    return "FAIL"
with ThreadPoolExecutor(3) as ex: print(list(ex.map(run,jobs)))
