"""Turns the downloads into the light layers the posters draw. Needs only numpy and GDAL; get_posters.sh fetches the data first.

Usage: prepare_posters.py [bonneville bear rivers ridges fire timp]      (nothing: all of them)
"""
import csv
import json
import sys
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, osr

gdal.UseExceptions(); ogr.UseExceptions(); osr.UseExceptions()
DATA = Path(__file__).resolve().parent / 'data'; OUT = DATA / 'posters'; FT = 1 / 0.3048
WORLD = next((p for p in ('/app/share/qgis/resources/data/world_map.gpkg', '/usr/share/qgis/resources/data/world_map.gpkg') if Path(p).exists()), None)


def srs(code):
    s = osr.SpatialReference(); s.SetFromUserInput(code if isinstance(code, str) else f'EPSG:{code}'); s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER); return s


def project(a, b, pts):
    return np.array(osr.CoordinateTransformation(srs(a), srs(b)).TransformPoints([tuple(map(float, p[:2])) for p in pts]))[:, :2]


def raster(path, a, t, crs, nodata=None, **opt):
    kind = {np.dtype('float32'): gdal.GDT_Float32, np.dtype('uint8'): gdal.GDT_Byte, np.dtype('int16'): gdal.GDT_Int16}[a.dtype]
    Path(path).unlink(missing_ok=True); Path(f'{path}.aux.xml').unlink(missing_ok=True)
    pred = 3 if a.dtype == np.float32 else 2
    d = gdal.GetDriverByName('GTiff').Create(str(path), a.shape[1], a.shape[0], 1, kind, ['COMPRESS=DEFLATE', f'PREDICTOR={pred}', 'TILED=YES', *opt.get('extra', [])])
    d.SetGeoTransform(t); d.SetProjection(srs(crs).ExportToWkt()); d.GetRasterBand(1).WriteArray(a)
    if nodata is not None:
        d.GetRasterBand(1).SetNoDataValue(nodata)
    d = None


class Pack:
    """A GeoPackage that is filled layer by layer."""
    def __init__(self, path, crs):
        Path(path).unlink(missing_ok=True); self.ds = ogr.GetDriverByName('GPKG').CreateDataSource(str(path)); self.crs = srs(crs)

    def add(self, name, kind, fields, rows):
        """fields: {name: OGR type}; rows: (geometry, values...)"""
        l = self.ds.CreateLayer(name, self.crs, kind)
        for f, k in fields.items():
            l.CreateField(ogr.FieldDefn(f, k))
        l.StartTransaction(); n = 0
        for g, *values in rows:
            f = ogr.Feature(l.GetLayerDefn()); f.SetGeometry(g)
            for i, v in enumerate(values):
                if v is not None:
                    f.SetField(i, v)
            l.CreateFeature(f); n += 1
        l.CommitTransaction(); return n


def path_(pts, kind=ogr.wkbLineString):
    g = ogr.Geometry(kind)
    for p in pts:
        g.AddPoint_2D(float(p[0]), float(p[1]))
    return g


def dot(x, y):
    g = ogr.Geometry(ogr.wkbPoint); g.AddPoint_2D(float(x), float(y)); return g


def hillshade(path, out, z, **o):
    gdal.DEMProcessing(str(out), str(path), 'hillshade', multiDirectional=True, zFactor=z, creationOptions=['COMPRESS=DEFLATE', 'TILED=YES'], **o)


def states(where):
    w = ogr.Open(WORLD); r = w.ExecuteSQL(f"SELECT * FROM states_provinces WHERE {where}"); out = [(f['name'], f.GetGeometryRef().Clone()) for f in r]; w.ReleaseResultSet(r)
    return out


# --- the ice-age lake ------------------------------------------------------------------------------------------------
def bonneville():
    level = 5090 / FT                                                          # the sill at Red Rock Pass before it gave way
    dem = str(OUT / 'bonneville_dem.tif')
    gdal.Warp(dem, [str(p) for p in sorted((DATA / 'tiles').glob('n*w*.tif'))], dstSRS='EPSG:26912', outputBounds=(60000, 4120000, 620000, 4740000), xRes=150, yRes=150, resampleAlg='average', outputType=gdal.GDT_Float32,
              creationOptions=['COMPRESS=DEFLATE', 'PREDICTOR=3', 'TILED=YES']).FlushCache()
    d = gdal.Open(dem); a = d.ReadAsArray(); t = d.GetGeoTransform(); wet = (a <= level) & (a > 0)
    (_, dam), = project(4326, 26912, [(-112.05, 42.355)]); wet[:int((dam - t[3]) / t[5]) + 1] = False           # the pass is lower now: put the dam back
    m = gdal.GetDriverByName('MEM').Create('', a.shape[1], a.shape[0], 1, gdal.GDT_Byte); m.SetGeoTransform(t); m.SetProjection(d.GetProjection()); m.GetRasterBand(1).WriteArray(wet.astype(np.uint8))
    v = gdal.GetDriverByName('MEM').Create('', 0, 0, 0, gdal.GDT_Unknown); l = v.CreateLayer('x', srs(26912), ogr.wkbPolygon); l.CreateField(ogr.FieldDefn('v', ogr.OFTInteger)); gdal.Polygonize(m.GetRasterBand(1), m.GetRasterBand(1), l, 0)
    here = dot(*project(4326, 26912, [(-112.5, 41.1)])[0]); lake = next(f.GetGeometryRef().Clone() for f in l if f.GetGeometryRef().Contains(here))
    area = lake.GetArea() / 1e6; m.GetRasterBand(1).Fill(0); one = v.CreateLayer('y', srs(26912), ogr.wkbPolygon); f = ogr.Feature(one.GetLayerDefn()); f.SetGeometry(lake); one.CreateFeature(f); gdal.RasterizeLayer(m, [1], one, burn_values=[1])
    inside = m.ReadAsArray() == 1; depth = np.where(inside, (level - a) * FT, -9999).astype(np.float32); raster(OUT / 'bonneville_depth.tif', np.round(depth), t, 26912, -9999)
    hillshade(dem, OUT / 'bonneville_shade.tif', 5); raster(OUT / 'bonneville_ft.tif', np.round(a * FT).astype(np.float32), t, 26912)
    p = Pack(OUT / 'bonneville.gpkg', 26912); smooth = lake.SimplifyPreserveTopology(200)
    rings = [smooth.GetGeometryRef(i) for i in range(smooth.GetGeometryCount())]; rings = [r for r in rings if abs(r.Area()) > 2e6]                 # islands under 2 km2 are noise at this scale
    g = ogr.Geometry(ogr.wkbPolygon)
    for r in rings:
        g.AddGeometry(r)
    p.add('lake', ogr.wkbPolygon, {}, [(g,)])
    towns = [('Salt Lake City', 40.7608, -111.8910), ('Provo', 40.2338, -111.6585), ('Ogden', 41.2230, -111.9738), ('Logan', 41.7370, -111.8338), ('Tooele', 40.5308, -112.2983), ('Delta', 39.3522, -112.5772), ('Wendover', 40.7372, -114.0375), ('Milford', 38.3969, -113.0108), ('Tremonton', 41.7119, -112.1655)]
    rows = []
    for (n, la, lo), (x, y) in zip(towns, project(4326, 26912, [(lo, la) for _, la, lo in towns])):
        c, r = int((x - t[0]) / t[1]), int((y - t[3]) / t[5]); q = float(depth[r, c]); print('  ', n, round(a[r, c] * FT), 'ft, water', q); rows.append((dot(x, y), n, round(q / 10) * 10 if q > 0 else 0))
    p.add('towns', ogr.wkbPoint, {'name': ogr.OFTString, 'depth': ogr.OFTInteger}, rows)
    x, y = project(4326, 26912, [(-112.05, 42.355)])[0]; p.add('pass', ogr.wkbPoint, {'name': ogr.OFTString}, [(dot(x, y), 'Red Rock Pass')])
    tr = osr.CoordinateTransformation(srs(4326), srs(26912)); rows = []
    for n, g in states("name IN ('Utah','Nevada','Idaho','Wyoming','Arizona','Colorado') AND iso_a2 = 'US'"):
        g.Transform(tr); rows.append((ogr.ForceToMultiPolygon(g), n))
    p.add('states', ogr.wkbMultiPolygon, {'name': ogr.OFTString}, rows)
    rows = []; big = ogr.Open(f'/vsizip/{DATA / "ne_lakes.zip"}'); q = big.GetLayer(0); q.SetSpatialFilterRect(-114.2, 38.0, -111.5, 41.9)
    for f in q:
        g = f.GetGeometryRef().Clone(); g.Transform(tr); rows.append((ogr.ForceToMultiPolygon(g), f['name'])); print('   today:', f['name'], round(g.GetArea() / 1e6), 'km2')
    p.add('today', ogr.wkbMultiPolygon, {'name': ogr.OFTString}, rows)
    print('lake', round(area), 'km2 =', round(area / 2.589988), 'sq mi; deepest', depth.max(), 'ft; islands', len(rings) - 1)


# --- old channels of the Bear River ----------------------------------------------------------------------------------
def bear():
    v = gdal.BuildVRT('/vsimem/bear.vrt', [str(OUT / f'bear_{k}.tif') for k in ('nw', 'ne', 'sw', 'se', 'see', 'nee1', 'nee2')]); a = v.ReadAsArray().astype(np.float32); t = v.GetGeoTransform(); print('  ', a.shape, a.min(), a.max(), t)
    ways = [np.array([(p['lon'], p['lat']) for p in e['geometry']]) for e in json.load(open(DATA / 'bear.json'))['elements'] if e['type'] == 'way' and e.get('tags', {}).get('name') == 'Bear River']
    river = [project(4326, 26912, w) for w in ways]; pts = []
    for w in river:                                                            # a point every 25 m
        s = np.r_[0, np.cumsum(np.hypot(*np.diff(w, axis=0).T))]; q = np.arange(0, s[-1], 25); pts.append(np.c_[np.interp(q, s, w[:, 0]), np.interp(q, s, w[:, 1])])
    pts = np.vstack(pts); c, r = ((pts[:, 0] - t[0]) / t[1]).astype(int), ((pts[:, 1] - t[3]) / t[5]).astype(int); ok = (c > 5) & (r > 5) & (c < a.shape[1] - 6) & (r < a.shape[0] - 6); pts, c, r = pts[ok], c[ok], r[ok]
    z = np.array([a[j - 4:j + 5, i - 4:i + 5].min() for i, j in zip(c, r)], np.float32); print('   river points', len(pts), 'level', z.max(), 'to', z.min(), 'm')
    n = 10; h, w = a.shape[0] // n, a.shape[1] // n; gx, gy = np.meshgrid(t[0] + (np.arange(w) + .5) * n * t[1], t[3] + (np.arange(h) + .5) * n * t[5]); level = np.empty(h * w, np.float32); flat = np.c_[gx.ravel(), gy.ravel()]
    for i in range(0, len(flat), 4000):                                        # the river's level carried sideways: near points count most
        d2 = ((flat[i:i + 4000, None, :] - pts[None]) ** 2).sum(2); k = 1 / (d2 + 150 ** 2) ** 1.25; level[i:i + 4000] = (k * z).sum(1) / k.sum(1)
    m = gdal.GetDriverByName('MEM').Create('', w, h, 1, gdal.GDT_Float32); m.SetGeoTransform((t[0], n * t[1], 0, t[3], 0, n * t[5])); m.GetRasterBand(1).WriteArray(level.reshape(h, w))
    full = gdal.Translate('', m, format='MEM', width=a.shape[1], height=a.shape[0], resampleAlg='cubicspline').ReadAsArray(); rem = (a - full) * FT
    print('   height above river, ft:', [round(float(q), 1) for q in np.percentile(rem, (1, 5, 25, 50, 75, 95))]); raster(OUT / 'bear_height.tif', np.round(np.clip(rem, -10, 400), 2).astype(np.float32), t, 26912)
    raster('/vsimem/bear_z.tif', a, t, 26912); hillshade('/vsimem/bear_z.tif', OUT / 'bear_shade.tif', 4)
    p = Pack(OUT / 'bear.gpkg', 26912); p.add('river', ogr.wkbLineString, {}, [(path_(w),) for w in river]); x, y = project(4326, 26912, [(-111.1847262, 41.6657227)])[0]; p.add('towns', ogr.wkbPoint, {'name': ogr.OFTString}, [(dot(x, y), 'Randolph')])
    inside = lambda w: (w[:, 0] > t[0]) & (w[:, 0] < t[0] + a.shape[1] * t[1]) & (w[:, 1] < t[3]) & (w[:, 1] > t[3] + a.shape[0] * t[5])
    print('   river on the sheet, km', round(sum(np.hypot(*np.diff(w, axis=0).T)[inside(w)[1:]].sum() for w in river) / 1000, 1))


# --- every river, by where it ends -----------------------------------------------------------------------------------
def rivers():
    src = ogr.Open(f'/vsizip/{DATA / "hydrorivers_na.zip"}/HydroRIVERS_v10_na_shp/HydroRIVERS_v10_na.shp'); l = src.GetLayer(0)
    mem = gdal.GetDriverByName('MEM').Create('', 0, 0, 0, gdal.GDT_Unknown); s = mem.CreateLayer('s', srs(4326), ogr.wkbMultiPolygon)
    for _, q in states("iso_a2 = 'US' AND name NOT IN ('Alaska', 'Hawaii')"):
        g = ogr.Feature(s.GetLayerDefn()); g.SetGeometry(ogr.ForceToMultiPolygon(q)); s.CreateFeature(g)
    x0, y1, c = -125.5, 50.0, 0.01; m = gdal.GetDriverByName('MEM').Create('', 5950, 2600, 1, gdal.GDT_Byte); m.SetGeoTransform((x0, c, 0, y1, 0, -c)); m.SetProjection(srs(4326).ExportToWkt()); gdal.RasterizeLayer(m, [1], s, burn_values=[1], options=['ALL_TOUCHED=TRUE']); us = m.ReadAsArray() == 1
    names = l.GetLayerDefn(); at = {n: names.GetFieldIndex(n) for n in ('MAIN_RIV', 'HYRIV_ID', 'ENDORHEIC', 'DIS_AV_CMS')}; end = {}
    l.SetAttributeFilter('HYRIV_ID = MAIN_RIV')                                # the last reach of every river system
    for f in l:
        g = f.GetGeometryRef(); q = g.GetPoint_2D(g.GetPointCount() - 1); end[f.GetFieldAsInteger64(at['MAIN_RIV'])] = goes(*q, f.GetFieldAsInteger(at['ENDORHEIC']), f.GetFieldAsInteger64(at['MAIN_RIV']))
    l.SetAttributeFilter(None); l.SetSpatialFilterRect(-125.5, 24.0, -66.0, 50.0); to = osr.CoordinateTransformation(srs(4326), srs(5070)); groups, km, n, systems = {}, {}, 0, set()
    for f in l:
        g = f.GetGeometryRef(); x, y, *_ = g.GetPoint_2D(g.GetPointCount() // 2); i, j = int((x - x0) / c), int((y1 - y) / c)
        if not (0 <= i < 5950 and 0 <= j < 2600 and us[j, i]):
            continue
        main = f.GetFieldAsInteger64(at['MAIN_RIV']); where = end[main]; size = int(np.digitize(f.GetFieldAsDouble(at['DIS_AV_CMS']), SIZES)); g = g.Clone(); g.Transform(to); km[where] = km.get(where, 0) + g.Length() / 1000
        groups.setdefault((where, size, int(x // 2), int(y // 2)), []).append(g.Simplify(350)); n += 1; systems.add(main)
    rows = []
    for (where, size, *_), parts in sorted(groups.items(), key=lambda q: q[0][1]):   # thousands of reaches per feature: quick to draw
        m = ogr.Geometry(ogr.wkbMultiLineString)
        for g in parts:
            m.AddGeometry(g)
        rows.append((m, where, size))
    p = Pack(OUT / 'rivers.gpkg', 5070); src2 = ogr.Open(f'/vsizip/{DATA / "ne_lakes.zip"}'); big = src2.GetLayer(0); lakes = []   # the network runs straight through the Great Lakes: they are drawn over it
    for f in big:
        if f['name'] in ('Lake Superior', 'Lake Michigan', 'Lake Huron', 'Lake Erie', 'Lake Ontario'):
            g = f.GetGeometryRef().Clone(); g.Transform(to); lakes.append((ogr.ForceToMultiPolygon(g), f['name']))
    print('   lakes', p.add('lakes', ogr.wkbMultiPolygon, {'name': ogr.OFTString}, lakes)); print('   features', p.add('rivers', ogr.wkbMultiLineString, {'ends': ogr.OFTString, 'size': ogr.OFTInteger}, rows), 'reaches', n, 'systems', len(systems)); total = sum(km.values()); print('   length km', round(total), 'miles', round(total / 1.609344))
    for k in sorted(km, key=km.get, reverse=True):
        print('  ', k, round(km[k]), 'km', round(100 * km[k] / total, 1), '%')


SIZES = [0.3, 1, 3, 10, 30, 100, 300, 1000, 3000]                              # mean flow in m3/s: the limits between the line widths


def goes(x, y, closed, main):
    """Where a river system ends, from its last point."""
    if main in (70814357, 70765249, 70386275, 70367865):
        return {70814357: 'mississippi', 70765249: 'colorado', 70386275: 'columbia', 70367865: 'lakes'}[main]
    if closed:
        return 'nowhere'
    if y > 50.5 and x > -110:
        return 'hudson'
    if x < -108:
        return 'pacific'
    return 'gulf' if y < 31.2 and x < (-81.7 if y > 27.5 else -81.1) else 'atlantic'


# --- Utah in lines ---------------------------------------------------------------------------------------------------
def ridges(count=104, lift=17.0):
    d = gdal.Open(str(DATA / 'utah_dem.tif')); a = d.ReadAsArray().astype(np.float32); t = d.GetGeoTransform(); (_, g), = states("name = 'Utah'"); g.Transform(osr.CoordinateTransformation(srs(4326), srs(26912)))
    x0, x1, y0, y1 = g.GetEnvelope(); xs = np.arange(x0, x1, 400.0); gap = (y1 - y0) / count; horizon = np.full(len(xs), -np.inf); rows = []; base = float(np.percentile(a[a > 0], 1))
    mem = gdal.GetDriverByName('MEM').Create('', a.shape[1], a.shape[0], 1, gdal.GDT_Byte); mem.SetGeoTransform(t); mem.SetProjection(d.GetProjection()); v = gdal.GetDriverByName('MEM').Create('', 0, 0, 0, gdal.GDT_Unknown); s = v.CreateLayer('s', srs(26912), ogr.wkbMultiPolygon); q = ogr.Feature(s.GetLayerDefn()); q.SetGeometry(ogr.ForceToMultiPolygon(g.Clone())); s.CreateFeature(q); gdal.RasterizeLayer(mem, [1], s, burn_values=[1]); utah = mem.ReadAsArray() == 1
    for k in range(count):                                                     # from the front (south) to the back: a line shows only where nothing before it is higher
        y = y0 + (k + .5) * gap; j = int((y - t[3]) / t[5]); i = ((xs - t[0]) / t[1]).astype(int); z = np.mean([a[j + o][i] for o in (-3, -1, 1, 3)], axis=0); z = np.convolve(np.pad(z, 1, 'edge'), [.25, .5, .25], 'valid')
        top = y + (z - base) * lift; here = utah[j][i]; seen = here & (top > horizon); horizon = np.where(here, np.maximum(horizon, top), horizon); edge = np.flatnonzero(np.diff(np.r_[0, seen.astype(int), 0]))
        for b, e in zip(edge[::2], edge[1::2]):
            for u in range(b, e - 1, 4):                                       # short pieces, so each can have the color of its height
                n = min(u + 5, e); rows.append((path_(np.c_[xs[u:n], top[u:n]]), k, float(z[u:n].mean() * FT)))
    p = Pack(OUT / 'ridges.gpkg', 26912); n = p.add('lines', ogr.wkbLineString, {'row': ogr.OFTInteger, 'ft': ogr.OFTReal}, rows); print('   pieces', n, 'spacing km', round(gap / 1000, 2), 'x', x0, x1, 'y', y0, y1, 'top', horizon.max(), 'ft', min(q[2] for q in rows), max(q[2] for q in rows))
    where = [('Great Salt Lake', -112.55, 41.15), ('Kings Peak', -110.3729, 40.7763), ('Mount Timpanogos', -111.6459, 40.3908), ('Lake Powell', -110.75, 37.3), ('La Sal Mountains', -109.23, 38.44)]; rows = []
    for (n, lo, la), (x, y) in zip(where, project(4326, 26912, [(lo, la) for _, lo, la in where])):
        z = float(a[int((y - t[3]) / t[5]), int((x - t[0]) / t[1])]); rows.append((dot(x, y + (z - base) * lift), n))
    p.add('names', ogr.wkbPoint, {'name': ogr.OFTString}, rows)


# --- fifty years of earthquakes --------------------------------------------------------------------------------------
PACIFIC = '+proj=eqearth +lon_0=-160 +datum=WGS84 +units=m +no_defs'


def fire():
    cut = 20.0; to = osr.CoordinateTransformation(srs(4326), srs(PACIFIC)); w = ogr.Open(WORLD); l = w.GetLayer('countries'); e = 1e-4; rows = []
    halves = [ogr.CreateGeometryFromWkt(f'POLYGON(({a} -89.9,{b} -89.9,{b} 89.9,{a} 89.9,{a} -89.9))') for a, b in ((-180, cut - e), (cut + e, 180))]
    for f in l:
        for h in halves:                                                       # the map is cut at 20 degrees east, so the land has to be cut there too
            try:
                g = f.GetGeometryRef().MakeValid().Intersection(h)
            except RuntimeError:
                continue
            if g is None or g.IsEmpty():
                continue
            g = g.Clone(); g.Segmentize(1.0); g.Transform(to); g = ogr.ForceToMultiPolygon(g) if g.GetGeometryType() in (ogr.wkbPolygon, ogr.wkbMultiPolygon) else None
            if g:
                rows.append((g,))
    p = Pack(OUT / 'fire.gpkg', PACIFIC); print('   land pieces', p.add('land', ogr.wkbMultiPolygon, {}, rows))
    edge = [(cut + e, la) for la in np.arange(-90, 90.1, 1)] + [(cut - e, la) for la in np.arange(90, -90.1, -1)]; ring = path_(project(4326, PACIFIC, edge), ogr.wkbLinearRing); ring.CloseRings(); g = ogr.Geometry(ogr.wkbPolygon); g.AddGeometry(ring); p.add('sea', ogr.wkbPolygon, {}, [(g,)])
    rows, seen = [], set()
    for q in sorted(OUT.glob('q*.csv')):
        for r in csv.DictReader(open(q)):
            if r['id'] not in seen and r['type'] == 'earthquake':
                seen.add(r['id']); rows.append((float(r['longitude']), float(r['latitude']), float(r['mag']), float(r['depth'] or 10), r['time'][:10], r['place']))
    xy = project(4326, PACIFIC, [(a, b) for a, b, *_ in rows]); deep = [('shallow' if r[3] < 70 else 'middle' if r[3] < 300 else 'deep') for r in rows]
    p.add('quakes', ogr.wkbPoint, {'mag': ogr.OFTReal, 'km': ogr.OFTReal, 'day': ogr.OFTString, 'place': ogr.OFTString, 'depth': ogr.OFTString}, [(dot(*q), r[2], r[3], r[4], r[5], d) for q, r, d in zip(xy, rows, deep)])
    print('   quakes', len(rows), rows[0][4], 'to', rows[-1][4], {k: deep.count(k) for k in set(deep)}); print('\n'.join(f'   M{r[2]} {r[4]} {r[3]} km {r[5]}' for r in sorted(rows, key=lambda r: -r[2])[:14]))
    ring = np.array([(r[0] > 90 or r[0] < -60) for r in rows]); print('   share on the Pacific side of 90E..60W', round(ring.mean(), 3))


# --- Timpanogos at sunrise -------------------------------------------------------------------------------------------
def timp(azimuth=100, heights=(11, 14, 17)):
    d = gdal.Open(str(DATA / 'timp_wide.tif')); a = d.ReadAsArray().astype(np.float32); t = d.GetGeoTransform(); c = t[1]; east, north = np.sin(np.radians(azimuth)), np.cos(np.radians(azimuth)); gy, gx = np.gradient(a, c); gy = -gy
    light = np.zeros_like(a)
    far = np.full((len(heights), *a.shape), -np.inf, np.float32); top = a.max() - a.min(); tan = [np.tan(np.radians(h)) for h in heights]; k = 1.0
    while k * c * tan[0] < top:                                                # march toward the sun: is there ground above the ray?
        dx, dy = int(round(east * k)), int(round(-north * k)); s = np.full_like(a, -9e9); H, W = a.shape
        s[max(0, -dy):H - max(0, dy), max(0, -dx):W - max(0, dx)] = a[max(0, dy):H - max(0, -dy), max(0, dx):W - max(0, -dx)]
        for i, q in enumerate(tan):
            np.maximum(far[i], s - np.float32(k * c * q), out=far[i])
        k = max(k + 1, k * 1.02)
    for i, h in enumerate(heights):
        r = np.radians(h); lit = np.clip((-gx * east - gy * north) * np.cos(r) + np.sin(r), 0, None) / np.sqrt(1 + gx ** 2 + gy ** 2); light += lit * np.clip(1 - (far[i] - a) / 25, 0, 1) / len(heights)
    hillshade(DATA / 'timp_wide.tif', '/vsimem/sky.tif', 1.3); soft = gdal.Open('/vsimem/sky.tif').ReadAsArray().astype(np.float32) / 255
    a, light, soft = (q[:3000, :2750] for q in (a, light, soft))                  # and now only the sheet
    out = 0.70 * np.clip(light / 0.72, 0, 1) ** 0.8 + 0.30 * np.clip((soft - 0.25) / 0.6, 0, 1); print('   light', [round(float(q), 2) for q in np.percentile(out, (1, 10, 50, 90, 99))]); raster(OUT / 'timp_light.tif', (out * 1000).astype(np.int16), t, 26912)
    raster(OUT / 'timp_ft.tif', np.round(a * FT, 1).astype(np.float32), t, 26912); j, i = np.unravel_index(a.argmax(), a.shape); print('   highest', a.max() * FT, 'at', t[0] + i * c, t[3] - j * c, 'lowest', a.min() * FT)


if __name__ == '__main__':
    OUT.mkdir(parents=True, exist_ok=True)
    for n in sys.argv[1:] or ('bonneville', 'bear', 'rivers', 'ridges', 'fire', 'timp'):
        print(n); globals()[n]()
