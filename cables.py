"""Undersea telecom cables from OpenStreetMap (ODbL, credit: OpenStreetMap contributors) through the Overpass API. Run by hand, they rarely change."""
import json, sys, time, urllib.request, urllib.parse
Q = '''[out:json][timeout:170];(way["communication"]["submarine"="yes"];way["communication"]["location"="underwater"];way["telecom"]["submarine"="yes"];way["telecom"]["location"="underwater"];way["seamark:type"="cable_submarine"]["seamark:cable_submarine:category"~"telephone|telegraph|fibre_optic"];
rel["communication"]["submarine"="yes"];);out tags geom;'''
for host in ("https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"):
    try:
        r = urllib.request.Request(host, urllib.parse.urlencode({"data": Q}).encode(), {"User-Agent": "live-earth-data/1.0 (+https://github.com/shibupandit/live-earth-data)"})
        d = json.load(urllib.request.urlopen(r, timeout=200)); break
    except Exception as e:
        print(host, repr(e)[:200], file=sys.stderr); time.sleep(5)
else:
    sys.exit("no answer")
out = {}
for e in d["elements"]:
    t = e.get("tags", {})
    for w in ([e] if e["type"] == "way" else e.get("members", [])):
        if w.get("geometry"):
            i = w.get("id") or w.get("ref"); n = t.get("name:en") or t.get("name") or ""
            if i not in out or (n and not out[i][0]):
                out[i] = [n, [[round(p["lon"], 3), round(p["lat"], 3)] for p in w["geometry"] if p]]
json.dump({"credit": "OpenStreetMap contributors, ODbL", "cables": list(out.values())}, open(sys.argv[1], "w"), ensure_ascii=False, separators=(",", ":"))
print(len(out))
