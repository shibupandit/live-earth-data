"""Collects free public Earth and space data into feed.json. Standard library only, no keys except NASA's public DEMO_KEY.
A source that fails keeps its last good answer, with the time that answer was fetched."""
import concurrent.futures as cf, datetime as dt, html, json, os, re, sys, time, urllib.request, urllib.parse
import xml.etree.ElementTree as ET

UA = "live-earth-data/1.0 (+https://github.com/%s)" % os.environ.get("GITHUB_REPOSITORY", "live-earth-data")
NOW = dt.datetime.now(dt.timezone.utc)
iso = lambda d: d.strftime("%Y-%m-%dT%H:%M:%SZ")
INDIA = (NOW + dt.timedelta(hours=5, minutes=30)).strftime("%Y-%m-%d")


def get(url, tries=2):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"}), timeout=40) as r:
                return r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 404, 429) or i == tries - 1:
                raise
        except Exception:
            if i == tries - 1:
                raise
        time.sleep(3)


J = lambda url: json.loads(get(url))


def num(x):
    try:
        v = float(x)
        return v if v == v and abs(v) < 1e15 else None
    except (TypeError, ValueError):
        return None


def utc(s):  # "2026-12-27 03:00:00" or ISO, taken as UTC unless it carries an offset
    d = dt.datetime.fromisoformat(str(s).strip().replace(" ", "T").replace("Z", "+00:00"))
    return iso(d.astimezone(dt.timezone.utc) if d.tzinfo else d)


AIRPORTS = "VIDP VECC VABB VOMM VOBL VOHS VAAH VIJP VISR VEGT VNKT VGHS VCBI OMDB HECA HKJK WSSS WIII RPLL VTBS WMKK VHHH ZSPD ZBAA RKSI RJTT YSSY YPDN NZAA NTAA PHNL PANC EGLL LFPG LEMD LTFM UUEE ENGM BIKF LIRF KJFK KLAX KORD KMIA KSEA CYYZ CYVR MMMX SBGR SBEG SAEZ SPJC SKBO FAOR DNMM GMMN WADD SBBR SBGL MPTO FMMI FLKK FCBB NFFN EFHK EDDB LGAV CYHZ EIDW YBCS".split()
BUOYS = set("46035 46060 51002 51209 46054 46025 46002 46072 46073 46076 46145 46204 52201 52212 51000 41040 41043 41047 42058 42056 41025 44011 44065 44137 44139 44150 62163 62050 62105 62304 64045 42036 42055 42001 42002 32ST0".split())


def weather():
    out = {}
    for line in get("https://aviationweather.gov/api/data/metar?ids=" + ",".join(AIRPORTS)).splitlines():
        w = [x for x in line.split() if x not in ("METAR", "SPECI", "AUTO", "COR", "NIL")]
        end = next((i for i, x in enumerate(w) if re.fullmatch(r"M?\d\d/(M?\d\d)?", x)), None)
        if end is None or w[0] not in AIRPORTS or w[0] in out:
            continue
        out[w[0]] = " ".join(x for x in w[: end + 1] if not re.fullmatch(r"\d{3}V\d{3}|R\d\d.*|\d{4}[NESW]{1,2}|//+.*", x) or "KT" in x)
    return {"metar": list(out.values())}


def sea():
    rows = []
    for line in get("https://www.ndbc.noaa.gov/data/latest_obs/latest_obs.txt").splitlines():
        f = line.split()
        if f and f[0] in BUOYS:
            rows.append(f"{f[0]},{f[3]}-{f[4]}-{f[5]}T{f[6]}:{f[7]},{f[11]},{f[12]},{f[18]},{f[9]}")
    return {"rows": rows}


def quakes():
    d = J("https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&minmagnitude=4.5&orderby=time&limit=25")
    return {"rows": [dict(mag=f["properties"]["mag"], place=f["properties"]["place"], time=f["properties"]["time"], lon=f["geometry"]["coordinates"][0], lat=f["geometry"]["coordinates"][1], depth=f["geometry"]["coordinates"][2]) for f in d["features"]]}


def eonet(q):
    for e in J("https://eonet.gsfc.nasa.gov/api/v3/events?" + q)["events"]:
        g = sorted((p for p in e["geometry"] if p["type"] == "Point"), key=lambda p: p["date"])
        if g:
            yield e["title"], g


def storms():
    return {"rows": [dict(title=t, track=[f"{utc(p['date'])},{p['coordinates'][0]},{p['coordinates'][1]},{p.get('magnitudeValue') or ''}" for p in g]) for t, g in eonet("category=severeStorms&status=open&limit=6")], "empty_ok": True}


def fires():
    return {"rows": [dict(title=re.sub(r"\s+\d{5,}$", "", t), date=g[-1]["date"][:10], lon=g[-1]["coordinates"][0], lat=g[-1]["coordinates"][1]) for t, g in eonet("category=wildfires&status=all&days=14&limit=40")]}


def ice():
    return {"rows": [dict(name=re.sub(r"^Iceberg\s+", "", t), date=g[-1]["date"][:10], lon=g[-1]["coordinates"][0], lat=g[-1]["coordinates"][1], nm2=g[-1].get("magnitudeValue")) for t, g in eonet("category=seaLakeIce&status=open&days=40&limit=20")]}


def rivers():
    rows = []
    d = J("https://waterservices.usgs.gov/nwis/iv/?format=json&parameterCd=00060&sites=01646500,06934500,07374000,09380000,14105700,01578310,03612600,07010000,08374550,11447650,12340500,13334300")
    for s in d["value"]["timeSeries"]:
        v = [x for b in s["values"] for x in b["value"]]
        if v and num(v[-1]["value"]) and num(v[-1]["value"]) > 0:
            rows.append(dict(site=s["sourceInfo"]["siteCode"][0]["value"], cfs=num(v[-1]["value"]), time=utc(v[-1]["dateTime"])))
    return {"rows": rows}


OLD = {}
SATS = (("landsat", 39084), ("terra", 25994), ("icesat", 43613), ("sentinel", 46984), ("fermi", 33053))


def space():
    old, out = OLD.get("space") or {}, {}
    def get(k, n):
        try:
            d = J(f"https://tle.ivanstanojevic.me/api/tle/{n}")
            if len(d["line1"]) == 69 and len(d["line2"]) == 69:
                out[k] = [d["line1"], d["line2"]]
        except Exception:
            if k == "iss":
                raise
            if k in old:
                out[k] = old[k]
    for k, n in (("iss", 25544), ("css", 48274), ("hst", 20580)):
        get(k, n)
    if old.get("sats_at", "") > iso(NOW - dt.timedelta(hours=8)) and all(k in old for k, _ in SATS):  # satellites that never steer much: three times a day is plenty
        out.update({k: old[k] for k, _ in SATS}, sats_at=old["sats_at"])
    else:
        for k, n in SATS:
            get(k, n)
        out["sats_at"] = iso(NOW)
    return out


def aurora():
    d = J("https://services.swpc.noaa.gov/products/noaa-planetary-k-index-forecast.json")
    p = [(r["time_tag"], r["kp"]) if isinstance(r, dict) else (r[0], r[1]) for r in d]
    return {"rows": [f"{utc(t)},{num(k)}" for t, k in p if num(k) is not None][-28:]}


def sun():
    w = J("https://services.swpc.noaa.gov/products/summary/solar-wind-speed.json")
    w = w[-1] if isinstance(w, list) else w
    f = J("https://services.swpc.noaa.gov/json/goes/primary/xray-flares-latest.json")[0]
    at = w.get("time_tag") or w.get("TimeStamp")
    return dict(wind=num(w.get("proton_speed", w.get("WindSpeed"))), windAt=utc(at) if at else None, flare=f.get("current_class"), flareAt=f.get("time_tag"), peak=f.get("max_class"), peakAt=f.get("max_time"))


def launches():
    d = J("https://ll.thespacedevs.com/2.3.0/launches/upcoming/?limit=8&mode=normal&hide_recent_previous=true")
    return {"rows": [dict(name=r["name"], net=r["net"], status=(r.get("status") or {}).get("abbrev"), provider=(r.get("launch_service_provider") or {}).get("name"), site=r["pad"]["location"]["name"], lat=num(r["pad"]["latitude"]), lon=num(r["pad"]["longitude"])) for r in d["results"]]}


def asteroid():
    d = J(f"https://api.nasa.gov/neo/rest/v1/feed?start_date={INDIA}&end_date={INDIA}&api_key=DEMO_KEY")
    near = min(d["near_earth_objects"][INDIA], key=lambda o: float(o["close_approach_data"][0]["miss_distance"]["kilometers"]))
    c, m = near["close_approach_data"][0], near["estimated_diameter"]["meters"]
    return dict(day=INDIA, name=near["name"].strip("() "), min=m["estimated_diameter_min"], max=m["estimated_diameter_max"], km=float(c["miss_distance"]["kilometers"]), ld=float(c["miss_distance"]["lunar"]), kms=float(c["relative_velocity"]["kilometers_per_second"]), hazardous=near["is_potentially_hazardous_asteroid"])


def volcanoes():
    rows = []
    for i in ET.fromstring(get("https://volcano.si.edu/news/WeeklyVolcanoRSS.xml")).iter("item"):
        t = html.unescape(i.findtext("title") or "")
        m = re.match(r"(.+?)\s*\((.+?)\)\s*-\s*Report for\s*(.+?\d{4})\s*-?\s*(.*)$", t)
        p = next((e.text.split() for e in i if e.tag.endswith("}point") and e.text), None)
        if m and p:
            rows.append(dict(name=m[1], country=m[2], dates=m[3], isNew=m[4].lower().startswith("new"), lat=num(p[0]), lon=num(p[1])))
    return {"rows": rows}


def meteors():
    d = J("https://ssd-api.jpl.nasa.gov/fireball.api?limit=20&req-loc=true")
    rows = []
    for r in d["data"]:
        r = dict(zip(d["fields"], r))
        rows.append(dict(date=utc(r["date"]), kt=num(r["impact-e"]), lat=num(r["lat"]) * (-1 if r["lat-dir"] == "S" else 1), lon=num(r["lon"]) * (-1 if r["lon-dir"] == "W" else 1), alt=num(r["alt"]), vel=num(r["vel"])))
    return {"rows": rows}


def hazards():
    q = urllib.parse.urlencode(dict(eventlist="FL,DR", fromdate=(NOW - dt.timedelta(days=26)).strftime("%Y-%m-%d"), todate=NOW.strftime("%Y-%m-%d"), alertlevel="green;orange;red"), safe=",;")
    rows = []
    for f in J("https://www.gdacs.org/gdacsapi/api/events/geteventlist/SEARCH?" + q)["features"]:
        p, g = f["properties"], f["geometry"]
        if g["type"] == "Point" and p["eventtype"] in ("FL", "DR"):
            rows.append(dict(type=p["eventtype"], country=p.get("country") or "", level=p["alertlevel"], since=p["fromdate"][:10], to=p["todate"][:10], lon=g["coordinates"][0], lat=g["coordinates"][1]))
    return {"rows": rows}


def flights():
    d = J("https://opensky-network.org/api/states/all?lamin=8&lomin=68&lamax=35&lomax=92")
    rows = ["|".join([(s[1] or "").strip(), s[2], *(str(s[i]) for i in (5, 6, 7, 9, 10))]) for s in d["states"] or [] if not s[8] and all(s[i] is not None for i in (5, 6, 7, 9, 10))]
    return dict(time=iso(dt.datetime.fromtimestamp(d["time"], dt.timezone.utc)), rows=rows[:200])


def tsunami():
    rows = []
    for u in ("PHEB", "PAAQ"):
        for e in ET.fromstring(get(f"https://www.tsunami.gov/events/xml/{u}Atom.xml")).iter("{http://www.w3.org/2005/Atom}entry"):
            k = {c.tag.split("}")[-1]: c for c in e}
            s = re.sub(r"\s+", " ", " ".join(k["summary"].itertext())) if "summary" in k else ""
            c, m = re.search(r"Category:\s*(\w+)", s), re.search(r"Magnitude:?\s*([\d.]+)", s)
            if "lat" in k and "long" in k and c:
                rows.append(dict(title=k["title"].text.strip(), time=utc(k["updated"].text), lat=num(k["lat"].text), lon=num(k["long"].text), category=c[1], mag=num(m[1]) if m else None))
    return {"rows": rows}


def tides():
    rows = []
    for i in "9414290 8518750 1612340 8443970 9455920 9447130 1630000 9755371".split():
        try:
            v = J(f"https://api.tidesandcurrents.noaa.gov/api/prod/datagetter?date=latest&station={i}&product=water_level&datum=MLLW&time_zone=gmt&units=metric&format=json")["data"][-1]
            rows.append(dict(id=i, time=utc(v["t"]), m=num(v["v"])))
        except Exception as e:
            print("tide", i, repr(e)[:120], file=sys.stderr)
    return {"rows": rows}


def month():  # every quake of magnitude 4.5 and up in the last 30 days, one short line each
    d = J("https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/4.5_month.geojson")
    return {"rows": ["%.2f,%.2f,%.1f,%d,%d" % (*f["geometry"]["coordinates"][:2], f["properties"]["mag"], round(f["geometry"]["coordinates"][2] or 0), f["properties"]["time"] // 60000) for f in d["features"] if num(f["properties"]["mag"])]}


def countries():  # World Bank, CC BY 4.0: newest value and its year for each country
    out = {}
    for k, code in (("pop", "SP.POP.TOTL"), ("gdp", "NY.GDP.PCAP.CD"), ("co2", "EN.GHG.CO2.PC.CE.AR5")):
        for r in J(f"https://api.worldbank.org/v2/country/all/indicator/{code}?format=json&mrnev=1&per_page=400")[1]:
            if num(r["value"]) is not None and r["countryiso3code"]:
                out.setdefault(r["countryiso3code"], {})[k] = [round(r["value"]) if k != "co2" else round(r["value"], 2), int(r["date"])]
    return {"by": out}


JOBS = [month, countries, weather, sea, quakes, storms, fires, ice, rivers, space, aurora, sun, launches, asteroid, volcanoes, meteors, hazards, flights, tsunami, tides]


def run(f, old):
    OLD[f.__name__] = old
    if f is asteroid and old.get("day") == INDIA:  # once a day is enough, and DEMO_KEY has a small allowance
        return f.__name__, old, None
    if f is countries and old.get("at", "") > iso(NOW - dt.timedelta(days=7)):  # yearly figures: once a week is plenty
        return f.__name__, old, None
    try:
        d = f()
        ok = d.pop("empty_ok", False)
        if not ok and not any(v for v in d.values()):
            raise ValueError("no rows")
        return f.__name__, {"at": iso(dt.datetime.now(dt.timezone.utc)), **d}, None
    except Exception as e:
        return f.__name__, old, f"{type(e).__name__}: {e}"[:160]


def main(prev, out):
    try:
        old = json.load(open(prev))["feed"]
    except Exception:
        old = {}
    with cf.ThreadPoolExecutor(8) as ex:
        res = list(ex.map(lambda f: run(f, old.get(f.__name__) or {}), JOBS))
    feed = {k: v for k, v, _ in res if v}
    missed = {k: e for k, _, e in res if e}
    json.dump({"at": iso(NOW), "missed": missed, "feed": feed}, open(out, "w"), ensure_ascii=False, separators=(",", ":"))
    for k, v, e in res:
        print(f"{k:10}", "FAILED " + e if e else "ok", len(v.get("rows") or v.get("metar") or v))
    sys.exit(len(missed) == len(JOBS))


if __name__ == "__main__":
    main(*sys.argv[1:3])
