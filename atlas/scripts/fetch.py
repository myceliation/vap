import json, subprocess, sys, time, os
EP="https://maps.mail.ru/osm/tools/overpass/api/interpreter"
S,W,N,E=38.90,-75.60,41.40,-73.85
rows,cols=3,3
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
);
out tags geom qt;"""
os.makedirs("raw",exist_ok=True)
for i in range(rows):
  for j in range(cols):
    fn=f"raw/t{i}{j}.json"
    if os.path.exists(fn) and os.path.getsize(fn)>1000:
        try: json.load(open(fn)); continue
        except: pass
    b=(S+(N-S)*i/rows, W+(E-W)*j/cols, S+(N-S)*(i+1)/rows, W+(E-W)*(j+1)/cols)
    for attempt in range(3):
        r=subprocess.run(["curl","-s","-m","190",EP,"--data-urlencode","data="+q(b),"-o",fn])
        try:
            d=json.load(open(fn)); print(fn,len(d["elements"]),d.get("remark","")); break
        except Exception as e:
            print(fn,"fail",open(fn).read()[300:700].replace("\n"," ")[:200]); time.sleep(10)
