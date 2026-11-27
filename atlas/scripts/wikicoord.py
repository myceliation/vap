import json,subprocess,urllib.parse,sys,time
titles=[l.strip() for l in open(sys.argv[1]) if l.strip()]
out={}
for i in range(0,len(titles),15):
    chunk=titles[i:i+15]
    url="https://en.wikipedia.org/w/api.php?"+urllib.parse.urlencode({"action":"query","titles":"|".join(chunk),"prop":"coordinates","redirects":1,"format":"json","formatversion":2})
    for a in range(5):
        r=subprocess.run(["curl","-s","-m","30","-A","DecayAtlas/0.1 (github.com/myceliation)",url],capture_output=True,text=True)
        try: d=json.loads(r.stdout)["query"]; break
        except Exception: time.sleep(4+a*4)
    norm={x["from"]:x["to"] for x in d.get("normalized",[])}; red={x["from"]:x["to"] for x in d.get("redirects",[])}
    pages={p["title"]:p for p in d["pages"]}
    for t in chunk:
        tt=red.get(norm.get(t,t),norm.get(t,t))
        p=pages.get(tt,{})
        c=p.get("coordinates")
        out[t]=[c[0]["lat"],c[0]["lon"],tt] if c else None
    time.sleep(1)
json.dump(out,open(sys.argv[2],"w"),indent=0)
for k,v in out.items(): print(("OK  " if v else "MISS"),k,v)
