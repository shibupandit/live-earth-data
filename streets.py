"""Street map tiles for West Bengal, Jharkhand and Odisha from OpenStreetMap (ODbL, credit: OpenStreetMap contributors), cut from Geofabrik's daily extract.
usage: streets.py area.osm.pbf outdir      One small binary file per tile, plus one overview for looking from far."""
import sys, json, math, struct, collections, re
import osmium, shapely
from shapely import wkb
from shapely.geometry import LineString, box
from shapely.strtree import STRtree
SRC, OUT = sys.argv[1:3]
Z = 12; N = 2 ** Z
ROAD = {"motorway": 0, "trunk": 1, "primary": 2, "secondary": 3, "tertiary": 4, "unclassified": 5, "residential": 5, "living_street": 5, "road": 5, "service": 6, "track": 7, "pedestrian": 8, "footway": 9, "path": 9, "steps": 9, "corridor": 9, "bridleway": 9, "cycleway": 10}
WATERWAY = {"river": 12, "canal": 13, "stream": 14, "drain": 14, "ditch": 14}
AREA = {("natural", "water"): 0, ("waterway", "riverbank"): 0, ("landuse", "reservoir"): 0, ("landuse", "basin"): 0, ("water", "river"): 0,
        ("natural", "wood"): 1, ("landuse", "forest"): 1, ("natural", "scrub"): 2, ("natural", "grassland"): 2, ("landuse", "grass"): 2, ("landuse", "meadow"): 2, ("natural", "wetland"): 9,
        ("leisure", "park"): 3, ("leisure", "garden"): 3, ("leisure", "pitch"): 3, ("leisure", "playground"): 3, ("landuse", "recreation_ground"): 3, ("leisure", "stadium"): 3,
        ("landuse", "farmland"): 4, ("landuse", "orchard"): 4, ("landuse", "farmyard"): 4, ("landuse", "residential"): 5, ("landuse", "village_green"): 3,
        ("landuse", "industrial"): 6, ("landuse", "commercial"): 6, ("landuse", "retail"): 6, ("landuse", "railway"): 6, ("natural", "sand"): 7, ("natural", "beach"): 7,
        ("amenity", "school"): 8, ("amenity", "college"): 8, ("amenity", "university"): 8, ("amenity", "hospital"): 8, ("aeroway", "aerodrome"): 6}
PLACE = {"city": 0, "town": 1, "suburb": 2, "village": 3, "neighbourhood": 4, "quarter": 4, "hamlet": 5, "locality": 5, "isolated_dwelling": 5}
POI = {"railway": {"station": 10, "halt": 10}, "aeroway": {"aerodrome": 11}, "amenity": {"hospital": 12, "clinic": 12, "doctors": 12, "pharmacy": 13, "school": 14, "college": 14, "university": 14, "place_of_worship": 15, "bank": 16, "atm": 16, "fuel": 17, "restaurant": 18, "cafe": 18, "fast_food": 18, "police": 19, "post_office": 20, "bus_station": 21, "marketplace": 22, "townhall": 20, "library": 14, "cinema": 23},
       "highway": {"bus_stop": 21}, "tourism": {"hotel": 24, "attraction": 23, "museum": 23, "guest_house": 24}, "shop": None, "leisure": {"park": 25, "stadium": 25}, "historic": None}
def merc(lon, lat): return (lon + 180) / 360 * N, (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * N
def nm(t): return (t.get("name:en") or t.get("name") or "").strip()[:60]
def poi(t):
    if not nm(t): return None
    for k, m in POI.items():
        if k in t:
            if m is None: return 22 if k == "shop" else 23
            if t[k] in m: return m[t[k]]
lines, areas, builds, points = [], [], [], []
F = osmium.geom.WKBFactory()
def height(t):
    for k, f in (("height", 1), ("building:levels", 3.2)):
        m = re.match(r"\s*([\d.]+)", t.get(k) or "")
        if m:
            try: return max(2.5, min(300, float(m[1]) * f))
            except ValueError: pass
    return 0
class H(osmium.SimpleHandler):
    def node(self, n):
        t = n.tags
        if not t: return
        k = PLACE.get(t.get("place")) if "place" in t else poi(t)
        if k is not None and nm(t):
            try: pop = int(re.sub(r"\D", "", t.get("population") or "") or 0)
            except ValueError: pop = 0
            points.append((k, *merc(n.location.lon, n.location.lat), nm(t), pop))
    def way(self, w):
        t = w.tags; k = None
        if "highway" in t and t.get("area") != "yes": k = ROAD.get(t["highway"].replace("_link", ""))
        elif t.get("railway") in ("rail", "subway", "light_rail", "tram", "narrow_gauge"): k = 11
        elif "waterway" in t: k = WATERWAY.get(t["waterway"])
        if k is None: return
        try: p = [merc(n.lon, n.lat) for n in w.nodes if n.location.valid()]
        except osmium.InvalidLocationError: return
        if len(p) > 1:
            fl = (1 if t.get("bridge", "no") != "no" else 0) | (2 if t.get("tunnel", "no") != "no" else 0) | (4 if t.get("oneway") == "yes" else 0) | (8 if "_link" in t.get("highway", "") else 0)
            lines.append((k, LineString(p), nm(t), (t.get("ref") or "")[:18], fl))
    def area(self, a):
        t = a.tags; b = t.get("building"); k = None
        if not (b and b != "no"):
            for kv in AREA:
                if t.get(kv[0]) == kv[1]: k = AREA[kv]; break
        if not (b and b != "no") and k is None: return
        try: g = shapely.transform(wkb.loads(F.create_multipolygon(a), hex=True), lambda c: __import__("numpy").array([merc(x, y) for x, y in c]))
        except Exception: return
        if not g.is_valid: g = g.buffer(0)
        if g.is_empty: return
        if b and b != "no": builds.append((g, height(t), nm(t)))
        else: areas.append((k, g, nm(t)))
        q = poi(t)
        if q is not None: c = g.representative_point(); points.append((q, c.x, c.y, nm(t), 0))
H().apply_file(SRC, locations=True, idx="flex_mem")
print("lines", len(lines), "areas", len(areas), "buildings", len(builds), "points", len(points), flush=True)
class Pack:
    def __init__(s, x0, y0, span): s.o = (x0, y0); s.k = 32000 / span; s.c = []; s.names = {"": 0}; s.L = []; s.A = []; s.B = []; s.P = []
    def name(s, n): return s.names.setdefault(n, len(s.names))
    def pts(s, co):
        q = []; last = None
        for x, y in co:
            p = (max(-32767, min(32767, round((x - s.o[0]) * s.k))), max(-32767, min(32767, round((y - s.o[1]) * s.k))))
            if p != last: q.append(p); last = p
        return q
    def line(s, k, g, n, ref, fl):
        q = s.pts(g.coords)
        if len(q) > 1: s.c += q; s.L += [k, s.name(n), s.name(ref), fl, len(q)]
    def poly(s, g):
        r = [s.pts(e.coords)[:-1] for e in (g.exterior, *g.interiors)]
        r = [q for i, q in enumerate(r) if len(q) > 2 or i == 0]
        if len(r[0]) < 3: return None
        for q in r: s.c += q
        return [len(r), *map(len, r)]
    def save(s, f):
        h = json.dumps({"names": list(s.names), "L": s.L, "A": s.A, "B": s.B, "P": s.P}, ensure_ascii=False, separators=(",", ":")).encode(); h += b" " * (-len(h) % 4)
        b = struct.pack("<I", len(h)) + h + b"".join(struct.pack("<hh", *p) for p in s.c); open(f, "wb").write(b); return len(b)
def polys(g): return [g] if g.geom_type == "Polygon" else [q for h in getattr(g, "geoms", []) for q in polys(h)]
def strings(g): return [g] if g.geom_type == "LineString" else [q for h in getattr(g, "geoms", []) for q in strings(h)]
m1 = 1 / (40075016 / N * math.cos(math.radians(23.5)))   # one metre in tile units
bucket = lambda: collections.defaultdict(lambda: ([], [], [], []))
T = bucket()
def spread(i, item, g):
    x0, y0, x1, y1 = g.bounds
    for x in range(int(x0), int(x1) + 1):
        for y in range(int(y0), int(y1) + 1): T[x, y][i].append(item)
for l in lines: spread(0, l, l[1])
for a in areas: spread(1, a, a[1])
for b in builds: c = b[0].centroid; T[int(c.x), int(c.y)][2].append(b)
for p in points: T[int(p[1]), int(p[2])][3].append(p)
index = {}
for (x, y), (L, A, B, P) in sorted(T.items()):
    if len(L) + len(B) + len(P) < 3: continue
    k = Pack(x, y, 1); cell = box(x - .002, y - .002, x + 1.002, y + 1.002)
    for c, g, n, r, fl in L:
        for s in strings(g.intersection(cell)): k.line(c, s.simplify(.5 * m1), n, r, fl)
    for c, g, n in sorted(A, key=lambda a: -a[1].area):
        for s in polys(g.intersection(cell).simplify(1.0 * m1)):
            if s.area < (40 * m1 * m1): continue
            r = k.poly(s)
            if r: k.A += [c, *r]
    for g, h, n in B:
        for s in polys(g.simplify(.3 * m1)):
            r = k.poly(s)
            if r: k.B += [round(h * 10), *r]
    for c, px, py, n, pop in P:
        q = k.pts([(px, py)])[0]; k.P += [c, q[0], q[1], k.name(n), pop]
    index[f"{x}-{y}"] = k.save(f"{OUT}/{x}-{y}.bin")
xs = [int(k.split("-")[0]) for k in index]; ys = [int(k.split("-")[1]) for k in index]; x0, y0, span = min(xs), min(ys), max(max(xs) - min(xs), max(ys) - min(ys)) + 1
k = Pack(x0, y0, span); top = 60 * m1
for c, g, n, r, fl in lines:
    if c <= 3 and not fl & 8 or c in (11, 12): k.line(c, g.simplify(top), n, r, fl)
for c, g, n in areas:
    if c in (0, 1) and g.area > (900 * m1) ** 2:
        for s in polys(g.simplify(top * 1.5)):
            r = k.poly(s)
            if r: k.A += [c, *r]
for c, px, py, n, pop in points:
    if c <= 1 or c == 11: q = k.pts([(px, py)])[0]; k.P += [c, q[0], q[1], k.name(n), pop]
size = k.save(f"{OUT}/overview.bin")
json.dump({"z": Z, "over": [x0, y0, span], "tiles": sorted(index), "credit": "OpenStreetMap contributors, ODbL", "area": "West Bengal, Jharkhand and Odisha"}, open(f"{OUT}/index.json", "w"), separators=(",", ":"))
print("tiles", len(index), "MB", sum(index.values()) / 1e6, "overview", size, "largest", sorted(index.items(), key=lambda t: -t[1])[:6])
