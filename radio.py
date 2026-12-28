"""Radio stations of the world from Radio Browser (public domain), each stream opened once to see that it plays. python3 radio.py out.json"""
import json,re,ssl,sys,time,unicodedata,urllib.parse,urllib.request,collections
from concurrent.futures import ThreadPoolExecutor
UA={'User-Agent':'live-earth-data/1.0 (github.com/shibupandit/live-earth-data)'}
def ask(path):
    for host in('de1','de2','fi1','nl1','at1','all'):
        try:
            with urllib.request.urlopen(urllib.request.Request(f'https://{host}.api.radio-browser.info/json/{path}',headers=UA),timeout=120) as r:return json.load(r)
        except Exception as e:print(host,path[:40],e)
    raise SystemExit('Radio Browser did not answer')
rows=ask('stations/search?hidebroken=true&has_geo_info=true&limit=60000&order=votes&reverse=true')
india=ask('stations/bycountrycodeexact/IN?hidebroken=true&limit=5000&order=votes&reverse=true')
print('with a place',len(rows),'India in all',len(india),'India with a place',sum(1 for r in india if r.get('geo_lat') is not None))
print('India by state, no place',collections.Counter(r.get('state','').strip() for r in india if r.get('geo_lat') is None).most_common(50))
# Most Indian stations give no exact place: those are put in the middle of their state, or of India, and say so on the map
STATE={"andaman and nicobar": [93.79, 6.84], "lakshadweep": [73.05, 8.26], "andhra pradesh": [80.93, 15.79], "assam": [92.83, 25.71], "manipur": [93.85, 24.74], "nagaland": [94.29, 26.02], "meghalaya": [91.3, 25.48], "chandigarh": [76.76, 30.75], "delhi": [77.09, 28.69], "himachal pradesh": [77.29, 31.68], "haryana": [76.02, 27.96], "kerala": [76.13, 11.08], "odisha": [84.43, 20.62], "dadra and nagar haveli and daman and diu": [73.03, 20.18], "karnataka": [76.33, 14.55], "maharashtra": [76.77, 19.69], "jammu and kashmir": [75.04, 33.47], "west bengal": [88.87, 21.56], "punjab": [75.38, 31.02], "rajasthan": [73.86, 26.75], "uttar pradesh": [80.84, 25.05], "uttarakhand": [79.28, 30.06], "jharkhand": [85.62, 23.32], "bihar": [85.81, 25.69], "sikkim": [88.45, 27.57], "chhattisgarh": [82.31, 21.8], "madhya pradesh": [78.42, 22.94], "puducherry": [79.78, 10.92], "tamil nadu": [80.3, 13.49], "gujarat": [71.3, 22.75], "goa": [74.0, 15.31], "arunachal pradesh": [94.47, 28.41], "mizoram": [92.84, 23.2], "tripura": [91.73, 23.59], "telangana": [78.47, 17.43], "ladakh": [77.48, 34.03]}
INDIA=[78.963,20.594]
for r in india:
    if r.get('geo_lat') is None or r.get('geo_long') is None:
        q=STATE.get(unicodedata.normalize('NFKD',r.get('state') or '').encode('ascii','ignore').decode().lower().strip().removesuffix(' islands'));r['geo_long'],r['geo_lat']=q or INDIA;r['how']=1 if q else 2;rows.append(r)
clean=lambda s,n:re.sub(r'\s+',' ',re.sub(r'[\x00-\x1f<>]',' ',s or '')).strip()[:n].strip()
seen,L=set(),[]
for r in rows:
    la,lo=r.get('geo_lat'),r.get('geo_long');u=(r.get('url_resolved') or r.get('url') or '').strip()
    if la is None or lo is None or abs(la)>85 or abs(lo)>180 or (abs(la)<.01 and abs(lo)<.01):continue
    name=clean(r['name'],60).strip(' -_.|*#~')
    if u.startswith('http://'):u='https://'+u[7:]          # many also answer securely, which phones insist on
    if not u.startswith('https://') or len(u)>300 or not name:continue
    how=r.get('how') or (2 if r.get('countrycode')=='IN' and abs(lo-INDIA[0])<.002 and abs(la-INDIA[1])<.002 else 0);k=(name.lower(),r.get('countrycode') if how else (round(la,1),round(lo,1)))
    if k in seen or u in seen:continue
    seen.add(k);seen.add(u);h=(r.get('homepage') or '').strip();h=h if re.match(r'https?://[^\s"<>]+$',h) and len(h)<200 else ''
    L.append([name,round(lo,3),round(la,3),r.get('countrycode',''),clean(', '.join([t.strip() for t in (r.get('tags') or '').split(',') if t.strip()][:3]),48),clean(r.get('language','').split(',')[0],20),r.get('bitrate') or 0,1 if r.get('hls') else 0,u,h,how])
print('to try',len(L));ctx=ssl.create_default_context()
def plays(s):                                               # what a phone needs: https all the way, a good certificate and real sound
    try:
        with urllib.request.urlopen(urllib.request.Request(s[8],headers={**UA,'Icy-MetaData':'0'}),timeout=9,context=ctx) as r:
            if not r.geturl().startswith('https://'):return 'plain http'
            t=r.headers.get('Content-Type','').lower().split(';')[0];b=r.read(2048)
            if b.startswith(b'#EXTM3U') and b'#EXT-X' in b:s[7]=1;return 'ok' if 'CODECS' not in b.decode('latin1') or 'mp4a' in b.decode('latin1') else 'video'
            if t in('audio/x-mpegurl','audio/mpegurl','audio/x-scpls','application/pls+xml') or b[:7].lower() in(b'#extm3u',b'[playli'):return 'playlist'
            if len(b)<500:return 'silent'
            return 'ok' if t.startswith('audio/') or t in('application/ogg','application/octet-stream') and b[:1] in(b'\xff',b'I',b'O') else 'not sound'
    except Exception as e:return type(e).__name__
t0=time.time()
with ThreadPoolExecutor(120) as p:res=list(p.map(plays,L))
print(round(time.time()-t0),'s',collections.Counter(res).most_common())
L=[s for s,r in zip(L,res) if r=='ok'];print('kept',len(L),'in India',sum(s[3]=='IN' for s in L),collections.Counter(s[3] for s in L).most_common(12))
print([s[:7] for s in L if s[3]=='IN'][:25])
if len(L)<1000:raise SystemExit('too few, keeping the last good list')
json.dump({'at':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'source':'Radio Browser, public domain','rows':L},open(sys.argv[1],'w'),ensure_ascii=False,separators=(',',':'))
