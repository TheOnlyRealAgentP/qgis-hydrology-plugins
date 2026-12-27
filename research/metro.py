"""A whole metropolitan area instead of one square of it: all of Houston, all of Utah Valley.

    metro.py plan                 where the sheets lie → places.json           (geopandas)
    metro.py get                  NOAA's HAND data of every watershed          (QGIS's Python, from here on)
    metro.py zones PLACE          FEMA's flood zones, in small squares
    metro.py sections PLACE       FEMA's cross sections and river lines, for hand2.py
    metro.py ground PLACE         elevation, and water seen by satellites
    metro.py merge PLACE          the floods of all its watersheds in one map a flood
    metro.py gap PLACE            the streams with how far HAND's level is off, after heights.py  (geopandas)
    metro.py scores PLACE         every map of the whole area against FEMA's zones
    metro.py cut PLACE            everything a sheet needs, cut from the maps of the whole area
The study of an area keeps the name of the city it grew from (houston, provo), so every step of research/ works on it unchanged. It lives in a folder of
its own (ATLAS), beside the study of the fifteen cities. Every district and every street sheet is a place too, with `of` = the area it is cut from.
"""
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]; W = Path(os.environ['ATLAS']); D, P, S = W / 'data', W / 'print', W / 'study'
AREA = {
    'houston': dict(city='Houston', state='Texas', what='Bayous and creeks', epsg=26915, km=75, hucs=['12040104', '12040101', '12040102', '12040103', '12040203', '12040204', '12040205', '12070104'], codes=('HD', 'HS'), short='hou',
                    towns=['Houston'], names=['Champions and Willowbrook', 'Spring and Bush Airport', 'Kingwood and Humble', 'Bear Creek and Addicks Reservoir', 'Jersey Village and Fairbanks', 'Greenspoint and Aldine', 'Lake Houston and Sheldon', 'Barker Reservoir and Cinco Ranch', 'Memorial, Westchase and Alief',
                                              'Downtown, Heights and Medical Center', 'East End and Ship Channel', 'Deer Park and San Jacinto River', 'Southwest Houston and Missouri City', 'Hobby Airport and Pearland', 'Ellington and Clear Lake']),
    'provo': dict(city='Utah Valley', state='Utah', what='Rivers and canyon creeks', epsg=26912, km=60, hucs=['16020201', '16020202', '16020203', '16020204'], codes=('UD', 'US'), short='uv', lake='Utah Lake',
                  towns='Alpine,Lindon,American Fork,Mapleton,Payson,Highland,Cedar Hills,Saratoga Springs,Genola,Orem,Santaquin,Eagle Mountain,Springville,Provo,Lehi,Pleasant Grove,Salem,Spanish Fork,Elk Ridge,Vineyard,Woodland Hills,Spring Lake,Goshen'.split(','),
                  names=['West Lehi and Traverse Mountains', 'Alpine, Highland and American Fork', 'Eagle Mountain and Cedar Valley', 'Saratoga Springs and northern Utah Lake', 'Provo, Orem and Lindon', 'Springville, Spanish Fork and Mapleton', 'Genola, Goshen and Santaquin', 'Payson, Salem and Elk Ridge']),
}
NOTES = {   # what a sheet must say, and where: (west, south, east, north), None: everywhere
    'houston': [('Not on this map: storm surge. A hurricane can push Galveston Bay far up the Ship Channel, the San Jacinto River and Clear Lake.', (-95.30, 29.45, -94.9, 29.77)), ('Lake Houston is a reservoir, and NOAA leaves reservoirs out of HAND. Its shore can flood more than shown.', (-95.18, 29.90, -95.05, 30.08)),
                ('The pools behind Addicks and Barker dams are not modeled. In 2017 they rose into neighborhoods.', (-95.82, 29.70, -95.61, 29.87))],
    'provo': [('Utah Lake\'s own level is not modeled. In very wet years, like 1983 and 1984, it covers land along its shore.', (-111.95, 40.03, -111.70, 40.36))],
}
DISTRICT, STREET, SIDE, LAP = 96000, 36000, 0.1875, 0.985                              # scales, the width of the map on paper, and how far sheets lie apart
CITIES = 'https://tigerweb.geo.census.gov/arcgis/rest/services/TIGERweb/Places_CouSub_ConCity_SubMCD/MapServer/4/query?'
NFHL = 'https://hazards.fema.gov/arcgis/rest/services/public/NFHL/MapServer'


def ask(url, data=None, tries=7):
    for i in range(tries):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(url, data, {'User-Agent': 'map-build-script/1.0'}), timeout=90).read())
        except Exception:                                                             # noqa: BLE001  their servers have bad moments
            if i == tries - 1: raise
            time.sleep(3 + 5 * i)


# --- where the sheets lie ------------------------------------------------------------------------------------------------------------
def limits(key):
    """The city limits, without strips along highways, and with the enclaves and fields between them."""
    import geopandas as gpd
    a = AREA[key]; q = dict(where=f"STATE='{dict(Texas=48, Utah=49)[a['state']]}' AND BASENAME IN ({','.join(repr(t) for t in a['towns'])})", outFields='NAME,BASENAME', outSR=4326, f='geojson'); g = gpd.GeoDataFrame.from_features(ask(CITIES + urllib.parse.urlencode(q))['features'], crs=4326).to_crs(a['epsg'])
    if len(g) < len(a['towns']): raise SystemExit(f'only {len(g)} of {len(a["towns"])} towns')
    g.to_file(P / 'parts' / f'{key}-limits.fgb', driver='FlatGeobuf', layer='limits'); return g.union_all().buffer(-250).buffer(2250).buffer(-2000)


def rows(area, w, least, step=0.05):
    """The fewest squares of width w that cover it, in rows from the north. Every row has its own start."""
    import numpy as np
    from shapely.geometry import box
    best = None; x0, y0, x1, y1 = area.bounds
    for oy in np.arange(0, 1, step):
        out, y = [], y1 + oy * w
        while y > y0:
            band = area.intersection(box(x0 - 1, y - w, x1 + 1, y)); y -= w
            if band.area < least: continue
            pick = None; a0, _, a1, _ = band.bounds
            for ox in np.arange(0, 1, step):
                c, x = [], a0 - ox * w
                while x < a1:
                    if band.intersection(box(x, y, x + w, y + w)).area >= least: c.append((x, y))
                    x += w
                score = len(c), abs((c[0][0] + c[-1][0] + w) / 2 - (a0 + a1) / 2) if c else 0
                if pick is None or score < pick[0]: pick = score, c
            out.append(pick[1])
        if best is None or sum(map(len, out)) < sum(map(len, best)): best = out
    return [q for r in best for q in r]


def plan():
    import geopandas as gpd
    from shapely.geometry import Point
    (P / 'parts').mkdir(parents=True, exist_ok=True); out = {}
    for key, a in AREA.items():
        body = limits(key); at = lambda x, y: tuple(gpd.GeoSeries([Point(x, y)], crs=a['epsg']).to_crs(4326).iloc[0].coords[0])      # noqa: B023, E731
        base = dict(city=a['city'], state=a['state'], epsg=a['epsg'], style='Classic'); big = rows(body, DISTRICT * SIDE * LAP, 1e6); small = rows(body, STREET * SIDE * LAP, 3e5); w = DISTRICT * SIDE; x = [v[0] for v in big]; y = [v[1] for v in big]
        lon, lat = at((min(x) + max(x) + w * LAP) / 2, (min(y) + max(y) + w * LAP) / 2); out[key] = dict(base, what=a['what'], lon=lon, lat=lat, km=a['km'], hucs=a['hucs'], lake=a.get('lake', ''), cell=10, code=a['codes'][0][0] + 'A')
        for i, (qx, qy) in enumerate(big, 1): lon, lat = at(qx + w * LAP / 2, qy + w * LAP / 2); out[f'{a["short"]}d{i:02d}'] = dict(base, what=f'District {i}: {a["names"][i - 1]}', lon=lon, lat=lat, km=DISTRICT * SIDE / 1200 + 0.05, hucs=['all'], of=key, code=f'{a["codes"][0]}-{i}')
        w = STREET * SIDE
        for i, (qx, qy) in enumerate(small, 1): lon, lat = at(qx + w * LAP / 2, qy + w * LAP / 2); out[f'{a["short"]}s{i:03d}'] = dict(base, what=f'Street sheet {i}', lon=lon, lat=lat, km=STREET * SIDE / 1200 + 0.05, hucs=['all'], of=key, code=f'{a["codes"][1]}-{i}')
        print(key, round(body.area / 1e6), 'km2,', len(big), 'districts,', len(small), 'street sheets')
        for k, q in out.items():
            if key not in (k, q.get('of')): continue
            half = q['km'] * 600 / 111000; e = half / 0.8; q['note'] = '|'.join(t for t, b in NOTES[key] if k == key or (q['lon'] - e < b[2] and q['lon'] + e > b[0] and q['lat'] - half < b[3] and q['lat'] + half > b[1]))
    (W / 'places.json').write_text(json.dumps(out, indent=0))


# --- data ----------------------------------------------------------------------------------------------------------------------------
def get(which=()):
    from plugins.hand_modeler import noaa
    for h in which or dict.fromkeys(h for a in AREA.values() for h in a['hucs']): t = time.time(); noaa.download(h, str(D / 'huc' / h)); print(h, f'{time.time() - t:.0f} s', flush=True)


def fema(key, layer, fields, where, out, loose=2):
    """One layer of FEMA's flood hazard map, in small squares: large areas time out."""
    from maps.atlas_places import PLACES, box
    p = PLACES[key]; out.parent.mkdir(exist_ok=True)
    if out.exists(): return
    b = box(p); n = round(p.km / 4); s = (b[2] - b[0]) / n
    def one(ij):
        i, j = ij; got, at = [], 0
        while True:
            q = dict(geometry=f'{b[0] + i * s},{b[1] + j * s},{b[0] + (i + 1) * s},{b[1] + (j + 1) * s}', geometryType='esriGeometryEnvelope', inSR=p.epsg, outSR=p.epsg, spatialRel='esriSpatialRelIntersects', where=where, outFields='OBJECTID,' + fields, returnGeometry='true', maxAllowableOffset=loose, geometryPrecision=1, f='geojson', resultOffset=at, resultRecordCount=500)
            for turn in range(6):
                d = ask(f'{NFHL}/{layer}/query', urllib.parse.urlencode(q).encode())
                if 'features' in d: break
                time.sleep(3 + 5 * turn)
            else: raise RuntimeError(str(d)[:200])
            got += d['features']; at += len(d['features'])
            if len(d['features']) < 500: return got
    seen = {}
    with ThreadPoolExecutor(4) as pool:
        for k, r in enumerate(pool.map(one, [(i, j) for i in range(n) for j in range(n)])):
            seen |= {x['properties']['OBJECTID']: x for x in r}
            if k % 40 == 0: print(key, layer, k, 'of', n * n, len(seen), flush=True)
    out.write_text(json.dumps(dict(type='FeatureCollection', crs=dict(type='name', properties=dict(name=f'urn:ogc:def:crs:EPSG::{p.epsg}')), features=list(seen.values())))); print(key, layer, len(seen))


def zones(key): fema(key, 28, 'FLD_ZONE,ZONE_SUBTY,STUDY_TYP,SFHA_TF,STATIC_BFE', '1=1', W / 'fema' / f'{key}.geojson')


def sections(key):
    """What HAND 2.0 needs: FEMA's cross sections with the height of the 1% flood, and the river lines they belong to."""
    fema(key, 14, 'WTR_NM,STREAM_STN,WSEL_REG,LEN_UNIT,V_DATUM', 'WSEL_REG > 0', W / 'fema' / f'{key}-sections.geojson', 5); fema(key, 17, 'WTR_NM', '1=1', W / 'fema' / f'{key}-baselines.geojson')


def ground(key):
    from osgeo import gdal
    from maps.atlas_places import PLACES, box
    gdal.UseExceptions(); p = PLACES[key]; b = box(p); o = dict(format='GTiff', dstSRS=f'EPSG:{p.epsg}', outputBounds=b, xRes=10, yRes=10, multithread=True, creationOptions=['COMPRESS=DEFLATE', 'TILED=YES'])
    for k, v in dict(GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR', GDAL_HTTP_MAX_RETRY='5', GDAL_HTTP_RETRY_DELAY='2').items(): gdal.SetConfigOption(k, v)
    out = D / f'{key}-dem.tif'
    if not out.exists(): gdal.Warp(f'{out}.part', '/vsicurl/https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/USGS_Seamless_DEM_13.vrt', resampleAlg='bilinear', **o).Close(); os.rename(f'{out}.part', out); print(key, 'elevation', flush=True)
    out = D / f'{key}-seen.tif'
    if not out.exists():
        half = p.km * 0.6 / 111; west = {int(-((p.lon + d) // 10) * 10) for d in (-half * 1.4, half * 1.4)}; north = {int(((p.lat + d) // 10 + 1) * 10) for d in (-half, half)}      # the record comes in squares of ten degrees
        gdal.Warp(f'{out}.part', [f'/vsicurl/https://storage.googleapis.com/global-surface-water/downloads2021/recurrence/recurrence_{w}W_{n}Nv1_4_2021.tif' for w in sorted(west) for n in sorted(north)], resampleAlg='near', **o).Close(); os.rename(f'{out}.part', out); print(key, 'satellites', west, north, flush=True)


def join(key, years, hucs, out, lake=None):
    """The deepest water of all watersheds, in blocks: the whole area at 5 m is too large to hold nine times."""
    import numpy as np
    from osgeo import gdal
    gdal.UseExceptions(); src = [gdal.Open(str(D / f'{key}-{h}-{years}.tif')) for h in hucs]; a = src[0]; o = gdal.GetDriverByName('GTiff').Create(f'{out}.part', a.RasterXSize, a.RasterYSize, 1, gdal.GDT_Float32, ['COMPRESS=DEFLATE', 'PREDICTOR=3', 'TILED=YES', 'BIGTIFF=IF_SAFER']); o.SetGeoTransform(a.GetGeoTransform()); o.SetProjection(a.GetProjection()); b = o.GetRasterBand(1); b.SetNoDataValue(0); step = 1024
    for y in range(0, a.RasterYSize, step):
        n = min(step, a.RasterYSize - y); best = np.zeros((n, a.RasterXSize), np.float32)
        for d in src: v = d.ReadAsArray(0, y, a.RasterXSize, n); best = np.maximum(best, np.where(np.isfinite(v) & (v > 0), v, 0))
        if lake is not None: best[lake.ReadAsArray(0, y, a.RasterXSize, n) > 0] = 0
        b.WriteArray(best, 0, y)
    b = o = None; os.rename(f'{out}.part', out)


def merge(key):
    from osgeo import gdal
    from maps import atlas
    from maps.atlas_places import PLACES, YEARS
    gdal.UseExceptions(); p = PLACES[key]; m = None
    if p.lake:
        d = gdal.Open(str(D / f'{key}-{p.hucs[0]}-100.tif')); atlas.lake(key, (d.GetGeoTransform(), d.GetProjection()), (10, 10)); m = gdal.GetDriverByName('GTiff').Create(str(D / f'{key}-lake.tif'), d.RasterXSize, d.RasterYSize, 1, gdal.GDT_Byte, ['COMPRESS=DEFLATE', 'TILED=YES']); m.SetGeoTransform(d.GetGeoTransform()); m.SetProjection(d.GetProjection()); v = gdal.OpenEx(str(D / f'{key}-lake.gpkg')); gdal.RasterizeLayer(m, [1], v.GetLayer(0), burn_values=[1]); m.FlushCache()
    for y in YEARS:
        out = D / f'{key}-all-{y}.tif'; parts = [D / f'{key}-{h}-{y}.tif' for h in p.hucs]
        if not out.exists() or out.stat().st_mtime < max(f.stat().st_mtime for f in parts): t = time.time(); join(key, y, p.hucs, out, m); print(key, y, 'years', f'{time.time() - t:.0f} s', flush=True)


def gap(key):
    """The streams of an area with how far HAND's 1% level is off, for the map of the gap."""
    import geopandas as gpd
    p = json.loads((W / 'places.json').read_text())[key]; off = {int(k): (b - a) / 0.3048 for k, (a, b) in json.loads((S / 'heights.json').read_text())[key].items()}; rows = []
    for h in p['hucs']:
        g = gpd.read_file(D / 'huc' / h / 'nwm_subset_streams.gpkg').to_crs(p['epsg'])
        rows += [(i, max(k for k, c in enumerate((-1e9, -3, 3, 10, 20)) if off[i] >= c), float(o or 1), s) for i, o, s in zip(g['ID'].astype(int), g['order_'], g.geometry) if i in off]
    seen = {r[0]: r for r in rows}; g = gpd.GeoDataFrame([r[1:3] for r in seen.values()], columns=['class', 'big'], geometry=[r[3] for r in seen.values()], crs=p['epsg']); g.to_file(P / 'parts' / f'{key}-gap.fgb', driver='FlatGeobuf', layer='gap'); print(key, len(g), 'streams')


KINDS = ('rule100', 'own100', 'own500', 'land100', 'ws2100', 'mix100', 'ws2500', 'mix500', 'spread100', 'lab100', 'labmove100', 'lab500')      # maps besides NOAA's own, as PLACE-KIND.tif in feet


def score(key, wet, zone, year, cell):
    yes = (zone == 1) | ((zone == 2) & (year == 500)); known = (zone > 0) & (zone < 4); return {k: float((v & known).sum()) * cell * cell * 1e-6 for k, v in (('hit', wet & yes), ('false', wet & ~yes), ('miss', ~wet & yes))}


def scores(key):
    """How every map of the whole area does against FEMA's zones → study/score-PLACE.json, and what the claims say → print/history.json"""
    import numpy as np
    from osgeo import gdal
    from maps import atlas
    from maps.atlas_places import PLACES
    gdal.UseExceptions(); p = PLACES[key]; z = gdal.Open(str(D / f'{key}-fema.tif')).ReadAsArray(); out = {f'raw{y}': score(key, atlas.depth(key, y)[0] > 0, z, y, p.cell) for y in (100, 500)}; old = json.loads((S / f'mosaic-{key}.json').read_text())
    for k in KINDS:
        if (D / f'{key}-{k}.tif').exists(): out[k] = score(key, gdal.Open(str(D / f'{key}-{k}.tif')).ReadAsArray() > 0, z, 500 if k.endswith('500') else 100, p.cell)
    for k in ('miss_near', 'miss_gone', 'yes_near'): out['raw100'][k] = old['raw100'][k]
    out['zone100 as 500'] = old['zone100 as 500']; csi = lambda r: r['hit'] / (r['hit'] + r['false'] + r['miss']); out['sub'] = max(('ws2', 'mix'), key=lambda k: csi(out[f'{k}100']))      # noqa: E731  which way of setting a sub-watershed the maps show
    (S / f'score-{key}.json').write_text(json.dumps(out))
    for k, v in out.items():
        if k != 'sub': print(f'{key:8} {k:15} overlap {v["hit"] / (v["hit"] + v["false"] + v["miss"]):.3f}  found {v["hit"] / (v["hit"] + v["miss"]):.0%}  false {v["false"] / (v["hit"] + v["false"]):.0%}', flush=True)
    d = json.loads((S / f'watershed-{key}.json').read_text()); q = d['claims']; a, b = q['raw']['rho'], q['FEMA']['rho']; f = P / 'history.json'; h = json.loads(f.read_text()) if f.exists() else {}
    h[key] = dict(text=f'Do block groups with more modeled 100-year flood have more claims per home? In all of {p.city} there is {"a clear link" if a >= .3 else "a weak link" if a >= .12 else "no real link"}: {a:.2f} (0 none, 1 perfect). FEMA\'s 1% zone reaches {b:.2f}.' if d['with'] >= 10 and a is not None and b is not None else f'Too few block groups of {p.city} have claims to compare them with the model.'); f.write_text(json.dumps(h))


def cut(key):
    """Everything a sheet needs, from the maps of the whole area: floods and zones at 5 m, the numbers of its own rivers, its own claims."""
    import numpy as np
    from osgeo import gdal, ogr, osr
    from maps import atlas
    from maps.atlas_places import PLACES, YEARS, box, frame
    from maps.print_sheets import SCALES, SIDE as WIDE
    from reaches import zones as burn
    gdal.UseExceptions(); p = PLACES[key]; tiles = {k: q for k, q in PLACES.items() if q.of == key}; t0 = time.time(); opt = ['COMPRESS=DEFLATE', 'TILED=YES']
    fine = D / f'{key}-fema5.tif'; sub = json.loads((S / f'score-{key}.json').read_text())['sub']; CUT = f'{sub}100', 'lab100'
    if not fine.exists() or fine.stat().st_mtime < (W / 'fema' / f'{key}.geojson').stat().st_mtime:
        d = gdal.Open(str(D / f'{key}-all-100.tif')); at = d.GetGeoTransform(), d.GetProjection(); z, study = burn(key, at[0], (d.RasterYSize, d.RasterXSize), at[1]); z[(z == 1) & (study == 0)] = 4; atlas.write(fine, z, at); z = study = None; print(key, 'zones at 5 m', f'{time.time() - t0:.0f} s', flush=True)
    lines, wgs = {}, osr.SpatialReference(); wgs.ImportFromEPSG(p.epsg); wgs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    for h in p.hucs:
        d = ogr.Open(str(D / 'huc' / h / 'nwm_subset_streams.gpkg')); l = d.GetLayer(0); a = l.GetSpatialRef(); a.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER); c = osr.CoordinateTransformation(a, wgs)
        for f in l: g = f.GetGeometryRef().Clone(); g.Transform(c); lines[int(f['ID'])] = g
        f = l = d = None
    part = {}
    for x in json.loads((S / f'part-{key}.json').read_text()): part.setdefault(x['feature'], []).append(dict(feature=x['feature'], qs=[max(x['qs'])]))
    flows = (D / f'flows-{key}.json').read_text(); gauges = json.loads((D / f'gauges-{key}.json').read_text()); names = {int(k): v[0] for h in {h[:6] for h in p.hucs} for k, v in json.loads((D / f'rivers-{h}.json').read_text()).items()}; claims = json.loads((P / f'claims-{key}.json').read_text()); full = json.loads(flows)
    v = gdal.OpenEx(str(P / 'parts' / f'{key}-blocks.fgb')); blocks = v.GetLayer(0)
    def one(k):
        q = tiles[k]; b = box(q); o = dict(format='GTiff', outputBounds=b, xRes=5, yRes=5, resampleAlg='near', creationOptions=opt); big = k[len(AREA[key]['short'])] == 'd'
        for y in YEARS: gdal.Warp(str(D / f'{k}-all-{y}.tif'), str(D / f'{key}-all-{y}.tif'), **o).Close()
        for n, src in (('fema', fine), ('seen', D / f'{key}-seen.tif'), *((n, D / f'{key}-{n}.tif') for n in CUT if big)):
            if n != 'seen' or big: gdal.Warp(str(D / f'{k}-{n}.tif'), str(src), **o).Close()
        see = ogr.CreateGeometryFromWkt('POLYGON((%f %f,%f %f,%f %f,%f %f,%f %f))' % (b[0], b[1], b[2], b[1], b[2], b[3], b[0], b[3], b[0], b[1])); here = [i for i, g in lines.items() if g.Intersects(see)]; mine = {names.get(i) for i in here}
        (D / f'flows-{k}.json').write_text(json.dumps({i: full[str(i)] for i in here if str(i) in full})); (D / f'gauges-{k}.json').write_text(json.dumps([g for g in gauges if g['river'] in mine])); (S / f'ends-{k}.json').write_text(json.dumps([x for i in here for x in part.get(i, ())]))
        if big:
            z = gdal.Open(str(D / f'{k}-fema.tif')).ReadAsArray(); out = {'raw100': score(k, atlas.depth(k, 100)[0] > 0, z, 100, 5), **{n: score(k, gdal.Open(str(D / f'{k}-{n}.tif')).ReadAsArray() > 0, z, 100, 5) for n in CUT}, 'sub': sub}; (S / f'score-{k}.json').write_text(json.dumps(out))
            w, _ = frame(q, WIDE, WIDE, SCALES); blocks.SetSpatialFilterRect(*w); ids = {f['geoid'] for f in blocks}; (P / f'claims-{k}.json').write_text(json.dumps([r for r in claims if r[0] in ids]))
    for n, k in enumerate(tiles, 1):
        one(k)
        if n % 10 == 0 or n == len(tiles): print(key, n, 'of', len(tiles), 'sheets', f'{time.time() - t0:.0f} s', flush=True)


def recut(key):
    """After a new HAND 2.0 map: only that map and the scores of the districts."""
    from osgeo import gdal
    from maps.atlas_places import PLACES, box
    gdal.UseExceptions()
    for k, q in PLACES.items():
        if q.of != key or not (f := S / f'score-{k}.json').exists(): continue
        gdal.Warp(str(D / f'{k}-lab100.tif'), str(D / f'{key}-lab100.tif'), format='GTiff', outputBounds=box(q), xRes=5, yRes=5, resampleAlg='near', creationOptions=['COMPRESS=DEFLATE', 'TILED=YES']).Close(); out = json.loads(f.read_text()); read = lambda n: gdal.Open(str(D / f'{k}-{n}.tif')).ReadAsArray()      # noqa: E731
        out['lab100'] = score(k, read('lab100') > 0, read('fema'), 100, 5); f.write_text(json.dumps(out)); print(k, 'HAND 2.0 cut again', flush=True)


if __name__ == '__main__':
    what, *names = sys.argv[1:]
    if what in ('plan',): plan()
    elif what == 'get': get(names)
    else:
        for n in names or AREA: globals()[what](n)
