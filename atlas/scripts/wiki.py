import json, time, subprocess, urllib.parse, sys
API="https://en.wikipedia.org/w/api.php"
def get(params):
    for a in range(4):
        url=API+"?"+urllib.parse.urlencode({**params,"format":"json","formatversion":"2"})
        r=subprocess.run(["curl","-s","-m","30","-A","DecayAtlas/0.1 (github.com/myceliation)",url],capture_output=True,text=True)
        try: return json.loads(r.stdout)
        except: time.sleep(3+a*3)
    return {}
if sys.argv[1]=="search":
    for term in sys.argv[2:]:
        d=get({"action":"query","list":"search","srnamespace":14,"srsearch":term,"srlimit":30})
        print(term, "->", [x["title"] for x in d.get("query",{}).get("search",[])]); time.sleep(1)
else:
    cats=[l.strip() for l in open(sys.argv[2]) if l.strip()]
    out=[]
    for c in cats:
        cont={}
        while True:
            d=get({"action":"query","generator":"categorymembers","gcmtitle":"Category:"+c,"gcmlimit":"max","gcmnamespace":0,
                   "prop":"coordinates|description|pageimages","colimit":"max","piprop":"name",**cont})
            for p in d.get("query",{}).get("pages",[]):
                co=p.get("coordinates")
                if co: out.append({"t":p["title"],"lat":co[0]["lat"],"lon":co[0]["lon"],"d":p.get("description",""),"cat":c})
            if "continue" in d: cont=d["continue"]
            else: break
            time.sleep(1)
        print(c, sum(1 for o in out if o["cat"]==c), file=sys.stderr); time.sleep(1)
    json.dump(out,open("raw/wiki.json","w"))
