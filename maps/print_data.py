"""What the white-paper packet needs besides the floods: roads, names, streams, sub-watersheds and the record of past floods.

    print_data.py map PLACES...        roads, railroads, streams, lakes, names, sub-watersheds, census block groups  → print/PLACE.gpkg
    print_data.py claims PLACES...     flood insurance claims of the counties on the map (OpenFEMA, no key)          → print/claims-PLACE.json
    print_data.py storms               flood reports of the National Weather Service since 1996                      → print/storms.json
Public data only, no account and no key. What is there already is kept. Runs in QGIS's own Python.
"""
import csv
import gzip
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); W = Path(os.environ['ATLAS']); P = W / 'print'
from osgeo import gdal, ogr, osr                                                      # noqa: E402

from maps.atlas_places import PLACES, box                                             # noqa: E402

gdal.UseExceptions(); NHD, ROADS, NAMES, WBD, CENSUS = ('https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer', 'https://carto.nationalmap.gov/arcgis/rest/services/transportation/MapServer', 'https://carto.nationalmap.gov/arcgis/rest/services/geonames/MapServer',
                                                     'https://hydro.nationalmap.gov/arcgis/rest/services/wbd/MapServer', 'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/tigerWMS_Census2020/MapServer')
LAYERS = {'highways': (ROADS, 29, 'interstate,us_route,state_route,name'), 'main': (ROADS, 30, 'interstate,us_route,state_route,name'), 'connect': (ROADS, 31, 'name'), 'local': (ROADS, 32, 'name'), 'rail': (ROADS, 38, 'OBJECTID'),
          'streams': (NHD, 6, 'gnis_name,ftype,visibilityfilter'), 'water': (NHD, 12, 'gnis_name,ftype'), 'rivers': (NHD, 9, 'gnis_name,ftype'), 'towns': (NAMES, 1, 'gaz_name'), 'places': (NAMES, 3, 'gaz_name'),
          'sub': (WBD, 6, 'huc12,name,areasqkm,tohuc'), 'blocks': (CENSUS, 8, 'GEOID,POP100,HU100,AREALAND')}


def get(url, tries=6):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'python'}), timeout=90) as r: return r.read()
        except Exception as e:                                                        # noqa: BLE001  their servers have bad moments
            if i == tries - 1: raise RuntimeError(f'{url[:140]}: {e}') from e
            time.sleep(2 + 4 * i)


def layer(p, name):
    """All features on the map, page by page."""
    root, n, fields = LAYERS[name]; out, at = [], 0; b = box(p)
    while True:
        q = dict(geometry=','.join(f'{v:.0f}' for v in b), geometryType='esriGeometryEnvelope', inSR=p.epsg, outSR=4326, spatialRel='esriSpatialRelIntersects', outFields=fields, f='geojson', resultOffset=at, resultRecordCount=1000, geometryPrecision=6, where='1=1')
        d = json.loads(get(f'{root}/{n}/query?{urllib.parse.urlencode(q)}'))
        if 'features' not in d: raise RuntimeError(f'{name}: {str(d)[:200]}')
        out += d['features']; at += len(d['features'])
        if len(d['features']) < 1000 and not d.get('exceededTransferLimit') and not d.get('properties', {}).get('exceededTransferLimit') or not d['features']: return out


def maps(key):
    p = PLACES[key]; out = P / f'{key}.gpkg'
    if out.exists(): return
    t = time.time()
    with ThreadPoolExecutor(4) as pool: got = dict(zip(LAYERS, pool.map(lambda n: layer(p, n), LAYERS)))
    part = P / f'{key}.part.gpkg'; part.unlink(missing_ok=True); first = True
    for name, features in got.items():
        if not features: continue
        gdal.FileFromMemBuffer(f'/vsimem/{key}-{name}.json', json.dumps(dict(type='FeatureCollection', features=[dict(type='Feature', properties={k.lower(): v for k, v in f['properties'].items()}, geometry=f['geometry']) for f in features if f['geometry']])).encode())
        gdal.VectorTranslate(str(part), f'/vsimem/{key}-{name}.json', format='GPKG', layerName=name, dstSRS=f'EPSG:{p.epsg}', geometryType='PROMOTE_TO_MULTI', accessMode=None if first else 'append', makeValid=name in ('sub', 'blocks', 'water', 'rivers')).Close(); first = False; gdal.Unlink(f'/vsimem/{key}-{name}.json')
    part.rename(out); print(key, {n: len(f) for n, f in got.items()}, f'{time.time() - t:.0f} s', flush=True)


def claims(key):
    """One row a claim: block group, date, depth of water in the building (inches), dollars paid. Only those of block groups on this map."""
    out = P / f'claims-{key}.json'
    if out.exists(): return
    d = ogr.Open(str(P / f'{key}.gpkg')); ids = {f['geoid'] for f in d.GetLayer('blocks')}; d = None; rows, t = [], time.time()
    for county in sorted({i[:5] for i in ids}):
        at = 0
        while True:
            q = urllib.parse.urlencode({'$filter': f"countyCode eq '{county}'", '$select': 'id,censusGeoid,dateOfLoss,waterDepth,netBuildingPaymentAmount,netContentsPaymentAmount,causeOfDamage', '$top': 10000, '$skip': at, '$orderby': 'id', '$metadata': 'off'}, quote_via=urllib.parse.quote)
            d = json.loads(get(f'https://www.fema.gov/api/open/v3/NfipClaims?{q}'))['NfipClaims']; at += len(d)
            rows += [(r['censusGeoid'], (r['dateOfLoss'] or '')[:10], r['waterDepth'], round((r['netBuildingPaymentAmount'] or 0) + (r['netContentsPaymentAmount'] or 0)), r['causeOfDamage']) for r in d if r['censusGeoid'] in ids]
            if len(d) < 10000: break
    out.write_text(json.dumps(rows)); print(key, len(rows), 'claims in', len(ids), 'block groups', f'{time.time() - t:.0f} s', flush=True)


def storms():
    """Floods and flash floods with a place on the map: the date, what the Weather Service wrote, and the damage."""
    out = P / 'storms.json'
    if out.exists(): return
    root = 'https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/'; newest = {}
    for f in sorted(set(re.findall(r'StormEvents_details-ftp_v1\.0_d\d{4}_c\d+\.csv\.gz', get(root).decode()))): newest[f[30:34]] = f
    states = {'UTAH', 'TEXAS', 'ALABAMA'}; near = {k: osr.CoordinateTransformation(srs(p.epsg), srs(4326)).TransformBounds(*box(p), 21) for k, p in PLACES.items()}
    def year(y):
        rows = []
        for r in csv.DictReader(io.StringIO(gzip.decompress(get(root + newest[y])).decode('utf-8', 'replace'))):
            if r['STATE'] in states and r['EVENT_TYPE'] in ('Flood', 'Flash Flood', 'Heavy Rain') and r['BEGIN_LAT']:
                a, b = float(r['BEGIN_LAT']), float(r['BEGIN_LON'])
                for k, (w, s, e, n) in near.items():
                    if w <= b <= e and s <= a <= n: rows.append(dict(place=k, lat=a, lon=b, type=r['EVENT_TYPE'], date=r['BEGIN_DATE_TIME'], where=r['BEGIN_LOCATION'], damage=r['DAMAGE_PROPERTY'], deaths=r['DEATHS_DIRECT'], text=(r['EVENT_NARRATIVE'] or '')[:600]))
        return rows
    with ThreadPoolExecutor(4) as pool: rows = [r for y in pool.map(year, [y for y in sorted(newest) if y >= '1996']) for r in y]
    out.write_text(json.dumps(rows)); print(len(rows), 'reports', {k: sum(r['place'] == k for r in rows) for k in PLACES})


def srs(epsg): s = osr.SpatialReference(); s.ImportFromEPSG(epsg); s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER); return s


if __name__ == '__main__':
    P.mkdir(exist_ok=True); what, *keys = sys.argv[1:]
    if what == 'storms': storms()
    else:
        for k in keys or PLACES: (maps if what == 'map' else claims)(k)
