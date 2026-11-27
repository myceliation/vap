import json, subprocess, time, os
EP="https://maps.mail.ru/osm/tools/overpass/api/interpreter"
bb="38.90,-75.60,41.40,-73.85"
Q={
 "coast": f'[out:json][timeout:170];way["natural"="coastline"]({bb});out geom qt;',
 "admin": f'[out:json][timeout:170];(way["boundary"="administrative"]["admin_level"~"^(4|6)$"]({bb}););out tags geom qt;',
 "roads": f'[out:json][timeout:170];way["highway"~"^(motorway|trunk)$"]({bb});out tags geom qt;',
 "water": f'[out:json][timeout:170];(way["waterway"="river"]({bb});relation["natural"="water"]["water"~"river|reservoir|lake"]({bb});way["natural"="water"]["water"~"reservoir|lake"]({bb}););out tags geom qt;',
 "parks": f'[out:json][timeout:170];(relation["boundary"="protected_area"]["protect_class"~"^(2|5)$"]({bb});relation["leisure"="nature_reserve"]({bb});relation["boundary"="national_park"]({bb});way["boundary"="protected_area"]["protect_class"~"^(2|5)$"]({bb}););out tags geom qt;',
}
for k,q in Q.items():
    fn=f"raw/base_{k}.json"
    if os.path.exists(fn):
        try: json.load(open(fn)); continue
        except: pass
    for a in range(3):
        subprocess.run(["curl","-s","-m","190",EP,"--data-urlencode","data="+q,"-o",fn])
        try: d=json.load(open(fn)); print(k,len(d["elements"]),os.path.getsize(fn)//1024,"KB"); break
        except: print(k,"fail"); time.sleep(10)
