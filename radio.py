"""Radio stations of the world from Radio Browser (public domain), each stream opened once to see that it plays. python3 radio.py out.json"""
import json,re,ssl,sys,time,urllib.parse,urllib.request,collections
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
clean=lambda s,n:re.sub(r'\s+',' ',re.sub(r'[\x00-\x1f<>]',' ',s or '')).strip()[:n].strip()
seen,L=set(),[]
for r in rows:
    la,lo=r.get('geo_lat'),r.get('geo_long');u=(r.get('url_resolved') or r.get('url') or '').strip()
    if la is None or lo is None or abs(la)>85 or abs(lo)>180 or (abs(la)<.01 and abs(lo)<.01):continue
    name=clean(r['name'],60).strip(' -_.|*#~')
    if not u.startswith('https://') or len(u)>300 or not name:continue
    k=(name.lower(),round(la,1),round(lo,1))
    if k in seen or u in seen:continue
    seen.add(k);seen.add(u);h=(r.get('homepage') or '').strip();h=h if re.match(r'https?://[^\s"<>]+$',h) and len(h)<200 else ''
    L.append([name,round(lo,3),round(la,3),r.get('countrycode',''),clean(', '.join([t.strip() for t in (r.get('tags') or '').split(',') if t.strip()][:3]),48),clean(r.get('language','').split(',')[0],20),r.get('bitrate') or 0,1 if r.get('hls') else 0,u,h,r.get('votes',0),r['stationuuid']])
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
