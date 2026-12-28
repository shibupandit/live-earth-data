"""Satellite ground for the street map: Copernicus Sentinel-2 true colour, 10 m, from the open AWS archive (free, credit: contains modified Copernicus Sentinel data).
Picks the clearest recent dry-season scenes, joins them, and cuts one picture for each map tile plus one overview."""
import json, math, os, sys, time, urllib.request
import numpy as np, rasterio
from rasterio.warp import reproject, Resampling
from rasterio.transform import from_bounds
from rasterio.vrt import WarpedVRT
from concurrent.futures import ThreadPoolExecutor
from PIL import Image
os.environ.update(AWS_NO_SIGN_REQUEST="YES", GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_HTTP_MAX_RETRY="4", GDAL_HTTP_RETRY_DELAY="2", CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif", VSI_CACHE="TRUE")
OUT = sys.argv[1]; ix = json.load(open(sys.argv[2])); tiles = [tuple(map(int, t.split("-"))) for t in ix["tiles"]]
FILL = len(sys.argv) == 4   # only the squares in a list, with more scenes to choose from: ground.py out index.json fill.txt
if FILL: tiles = [tuple(map(int, t.split("-"))) for t in open(sys.argv[3]).read().split()]
if len(sys.argv) > 4:   # only the squares not collected before, shared between several machines: ground.py out index.json have.txt part parts
    have = set(open(sys.argv[3]).read().split()); part, parts = int(sys.argv[4]), int(sys.argv[5]); new = [t for t in tiles if "%d-%d" % t not in have]
    rows = sorted({(x // 4, y // 4) for x, y in new}); mine = set(rows[len(rows) * part // parts:len(rows) * (part + 1) // parts]); tiles = [(x, y) for x, y in new if (x // 4, y // 4) in mine]; print("squares", len(tiles), "of", len(new), flush=True)
N = 4096; HALF = 20037508.342789244; SPAN = 2 * HALF / N
API = "https://earth-search.aws.element84.com/v1/search"
def ask(box, dates, cloud):
    out, body = [], {"collections": ["sentinel-2-l2a"], "bbox": box, "datetime": dates, "limit": 250, "query": {"eo:cloud_cover": {"lt": cloud}}}
    while True:
        r = urllib.request.Request(API, json.dumps(body).encode(), {"Content-Type": "application/json", "User-Agent": "live-earth-data/1.0"})
        d = json.load(urllib.request.urlopen(r, timeout=90)); out += d["features"]
        n = [l for l in d.get("links", []) if l["rel"] == "next"]
        if not n or not d["features"]: return out
        body = n[0]["body"]
lon = lambda x: x / N * 360 - 180; lat = lambda y: math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / N))))
box = [lon(min(x for x, y in tiles)), lat(max(y for x, y in tiles) + 1), lon(max(x for x, y in tiles) + 1), lat(min(y for x, y in tiles))]; found = []
for season in ("2026-11-01T00:00:00Z/2026-12-28T00:00:00Z", "2025-11-01T00:00:00Z/2026-03-15T00:00:00Z", "2024-11-01T00:00:00Z/2025-03-15T00:00:00Z"):
    found += [(season, f) for f in ask(box, season, 45 if FILL else 12)]
print("scenes", len(found), flush=True)
grid = {}
for s, f in found:
    p = f["properties"]; g = p.get("grid:code") or p.get("s2:mgrs_tile"); g and grid.setdefault(g, []).append(f)
def rank(f):  # clear and complete first, then new
    p = f["properties"]; age = 2026.99 - (int(p["datetime"][:4]) + int(p["datetime"][5:7]) / 12); return p["eo:cloud_cover"] * 1.0 + p.get("s2:nodata_pixel_percentage", 0) * .25 + age * 1.2
def passes(L):  # the clearest few of every satellite pass, so that strips missed by one are covered by another
    by = {}
    for f in sorted(L, key=lambda f: f["properties"]["eo:cloud_cover"]): by.setdefault((f["properties"].get("s2:product_uri") or f["id"]).split("_R")[-1][:3], []).append(f)
    return sorted((f for q in by.values() for f in q[:5]), key=rank)
picks = {g: passes(L) if FILL else sorted(L, key=rank)[:4] for g, L in grid.items()}
for g, L in sorted(picks.items()): print(g, [(f["properties"]["datetime"][:10], round(f["properties"]["eo:cloud_cover"], 1), round(f["properties"].get("s2:nodata_pixel_percentage", 0))) for f in L], flush=True)
order = [f for i in range(40 if FILL else 4) for g in sorted(picks) for f in picks[g][i:i + 1]]
def bounds(x, y, n=1): return (-HALF + x * SPAN, HALF - (y + n) * SPAN, -HALF + (x + n) * SPAN, HALF - y * SPAN)
def lonlat(x, y): return x / N * 360 - 180, math.degrees(math.atan(math.sinh(math.pi * (1 - 2 * y / N))))
used = set()
B = 4  # work on blocks of 4 x 4 tiles
def block(b):
    X, Y = b; want = [(x, y) for x, y in tiles if x // B == X and y // B == Y]; px = 1024; w = B * px; bb = bounds(X * B, Y * B, B); t = from_bounds(*bb, w, w)
    img = np.zeros((3, w, w), "u1"); hole = np.ones((w, w), bool); a = lonlat(X * B, Y * B); c = lonlat(X * B + B, Y * B + B)
    for f in order:
        e = f["bbox"]
        if e[0] > c[0] or e[2] < a[0] or e[1] > a[1] or e[3] < c[1]: continue
        for k in range(3):
            try:
                with rasterio.open(f["assets"]["visual"]["href"]) as src, WarpedVRT(src, crs="EPSG:3857", transform=t, width=w, height=w, resampling=Resampling.cubic, nodata=0) as v: d = v.read()
                break
            except Exception as x: d = None; time.sleep(2 + k * 4)
        if d is None: continue
        ok = hole & (d.max(0) > 0) & (d.min(0) < 250); img[:, ok] = d[:, ok]; hole &= ~ok
        if not hole.any(): break
    im = img.transpose(1, 2, 0)
    used.update(f["id"] for f in order if f["bbox"][0] < c[0] and f["bbox"][2] > a[0] and f["bbox"][1] < a[1] and f["bbox"][3] > c[1])
    for x, y in want:
        p = im[(y - Y * B) * px:(y - Y * B + 1) * px, (x - X * B) * px:(x - X * B + 1) * px]; Image.fromarray(p).save(f"{OUT}/{x}-{y}.webp", quality=92, method=4)
    return b, im[::16, ::16].copy(), float(hole.mean())
x0, y0, n = ix["over"]
if FILL: x0, y0 = x0 - 4, y0 - 4; n += 16
over = np.zeros((n * 64, n * 64, 3), "u1"); blocks = sorted({(x // B, y // B) for x, y in tiles}); print("blocks", len(blocks), flush=True); t0 = time.time()
with ThreadPoolExecutor(4) as ex:
    for i, ((X, Y), im, hole) in enumerate(ex.map(block, blocks)):
        for r in range(im.shape[0]):
            q = (Y * B - y0) * 64 + r
            if 0 <= q < over.shape[0]:
                a = max(0, (X * B - x0) * 64); b = min(over.shape[1], (X * B - x0) * 64 + im.shape[1])
                if b > a: over[q, a:b] = im[r, a - (X * B - x0) * 64:b - (X * B - x0) * 64]
        if i % 10 == 0 or hole > .02: print(i, X, Y, "empty", round(hole, 3), int(time.time() - t0), "s", flush=True)
Image.fromarray(over).save(f"{OUT}/overview.webp", quality=94)
open(f"{OUT}/scenes.txt", "w").write("\n".join(sorted(used)))
