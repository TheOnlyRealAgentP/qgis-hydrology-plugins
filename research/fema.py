"""FEMA's flood zones for every place: the areas with a 1% and a 0.2% chance a year."""
import sys,json,time,urllib.request,urllib.parse,os; from pathlib import Path; sys.path.insert(0,str(Path(__file__).resolve().parent)); os.chdir(os.environ['ATLAS'])
from osgeo import gdal, ogr
from areas import AREAS as PLACES
from maps.atlas_places import box
gdal.UseExceptions(); U='https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer/28/query'
def ask(q):
    for t in range(5):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(U,urllib.parse.urlencode(q).encode(),{'User-Agent':'map-build-script/1.0'}),timeout=90).read())
        except Exception as e: print('  again',str(e)[:80],flush=True); time.sleep(4+6*t)
    raise SystemExit('no answer')
for k in sys.argv[1:] or PLACES:
    p=PLACES[k]; o=f'fema/{k}.geojson'
    if os.path.exists(o): continue
    b=box(p); n=max(4,round(p.km/4)); seen={}; s=(b[2]-b[0])/n                             # in small squares: large areas time out
    for i in range(n):
        for j in range(n):
            q=dict(geometry=f'{b[0]+i*s},{b[1]+j*s},{b[0]+(i+1)*s},{b[1]+(j+1)*s}',geometryType='esriGeometryEnvelope',inSR=p.epsg,outSR=p.epsg,spatialRel='esriSpatialRelIntersects',where='1=1',outFields='OBJECTID,FLD_ZONE,ZONE_SUBTY,STUDY_TYP,SFHA_TF,STATIC_BFE',returnGeometry='true',maxAllowableOffset=2,geometryPrecision=1,f='geojson'); at=0
            while True:
                d=ask(dict(q,resultOffset=at,resultRecordCount=500)); f=d.get('features'); 
                if f is None: print(k,'ERROR',str(d)[:200]); break
                for x in f: seen[x['properties']['OBJECTID']]=x
                at+=len(f)
                if len(f)<500: break
    json.dump(dict(type='FeatureCollection',crs=dict(type='name',properties=dict(name=f'urn:ogc:def:crs:EPSG::{p.epsg}')),features=list(seen.values())),open(o,'w')); z={}
    for x in seen.values(): a=(x['properties']['FLD_ZONE'],x['properties']['ZONE_SUBTY']); z[a]=z.get(a,0)+1
    print(k,len(seen),z,flush=True)
