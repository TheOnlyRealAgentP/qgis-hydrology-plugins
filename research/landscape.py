"""Step 8a of the HAND study: what kind of land is each sub-watershed? (HUC12 of the Watershed Boundary Dataset)

    landscape.py PLACES...    (runs in QGIS's Python; after maps/print_data.py map)
Slope, relief, flat land and how high the ground lies come from USGS elevation at 30 m, land cover from NLCD 2021, streams from the National Water Model.
All of it is known for every sub-watershed of the country, with or without a flood study. Writes study/landscape-PLACE.json.
"""
import json
import math
import os
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); W = Path(os.environ['ATLAS'])
import numpy as np                                                                    # noqa: E402
from osgeo import gdal, ogr, osr                                                      # noqa: E402

from maps.atlas_places import PLACES                                                  # noqa: E402

gdal.UseExceptions(); ogr.UseExceptions(); DEM = '/vsicurl/https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/1/TIFF/USGS_Seamless_DEM_1.vrt'
COVER = 'https://www.mrlc.gov/geoserver/ows?service=WCS&version=2.0.1&request=GetCoverage&coverageId=mrlc_download__NLCD_2021_Land_Cover_L48&subset=X({:.0f},{:.0f})&subset=Y({:.0f},{:.0f})&format=image/geotiff'
gdal.SetConfigOption('GDAL_DISABLE_READDIR_ON_OPEN', 'EMPTY_DIR'); gdal.SetConfigOption('GDAL_HTTP_MAX_RETRY', '5'); gdal.SetConfigOption('GDAL_HTTP_RETRY_DELAY', '2')


def srs(epsg): s = osr.SpatialReference(); s.ImportFromEPSG(epsg); s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER); return s


def cover(b):
    for i in range(6):
        try:
            data = urllib.request.urlopen(COVER.format(b[0], b[2], b[1], b[3]), timeout=90).read(); gdal.FileFromMemBuffer('/vsimem/cover.tif', data); d = gdal.Open('/vsimem/cover.tif'); a, t = d.ReadAsArray(), d.GetGeoTransform(); d = None; return a, t
        except Exception:                                                             # noqa: BLE001
            if i == 5: raise
            time.sleep(3 + 4 * i)


def inside(shape, t, geom):
    m = gdal.GetDriverByName('MEM').Create('', shape[1], shape[0], 1, gdal.GDT_Byte); m.SetGeoTransform(t); m.SetProjection(srs(5070).ExportToWkt()); v = ogr.GetDriverByName('MEM' if ogr.GetDriverByName('MEM') else 'Memory').CreateDataSource('x'); l = v.CreateLayer('x', srs(5070), ogr.wkbUnknown); f = ogr.Feature(l.GetLayerDefn()); f.SetGeometry(geom); l.CreateFeature(f); gdal.RasterizeLayer(m, [1], l, burn_values=[1]); return m.ReadAsArray() > 0


def main():
    for key in sys.argv[1:] or PLACES:
        out = W / 'study' / f'landscape-{key}.json'
        if out.exists(): continue
        t0, p = time.time(), PLACES[key]; d = ogr.Open(str(W / 'print' / f'{key}.gpkg')); to = osr.CoordinateTransformation(srs(p.epsg), srs(5070)); subs = []
        for f in d.GetLayer('sub'): g = f.GetGeometryRef().Clone(); g.Transform(to); subs.append((f['huc12'], f['name'], f['areasqkm'], f['tohuc'], g))
        f = d = None; e = [g.GetEnvelope() for *_, g in subs]; b = [min(v[0] for v in e) - 90, min(v[2] for v in e) - 90, max(v[1] for v in e) + 90, max(v[3] for v in e) + 90]; b = [math.floor(v / 30) * 30 for v in b]
        r = gdal.Warp('', DEM, format='MEM', dstSRS='EPSG:5070', outputBounds=b, xRes=30, yRes=30, resampleAlg='bilinear', dstNodata=-9999); z = r.ReadAsArray().astype('f4'); t = r.GetGeoTransform(); z[z < -1000] = np.nan
        gy, gx = np.gradient(z, 30); slope = np.hypot(gx, gy) * 100; land, lt = cover(b); streams = []
        for huc in p.hucs:
            s = ogr.Open(str(W / 'data' / 'huc' / huc / 'nwm_subset_streams.gpkg')); l = s.GetLayer(0); q = l.GetSpatialRef(); q.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER); c = osr.CoordinateTransformation(q, srs(5070))
            for f in l: g = f.GetGeometryRef().Clone(); g.Transform(c); m = g.Centroid(); streams.append((int(f['ID']), g.Length(), int(f['order_'] or 1), m.GetX(), m.GetY()))
            f = l = s = None
        rows = {}
        for huc, name, area, down, g in subs:
            k = inside(z.shape, t, g) & np.isfinite(z); h, s = z[k], slope[k]; n = inside(land.shape, lt, g); c = land[n]; w = g.GetEnvelope(); mine = [x for x in streams if w[0] <= x[3] <= w[1] and w[2] <= x[4] <= w[3] and g.Contains(ogr.CreateGeometryFromWkt(f'POINT({x[3]} {x[4]})'))]; lo, mid, hi = np.percentile(h, [5, 50, 95]); share = lambda *v: float(np.isin(c, v).mean())      # noqa: E731
            rows[huc] = dict(name=name, km2=area, down=down, height=float(mid), relief=float(hi - lo), slope=float(np.nanmean(s)), flat=float((s < 2).mean()), steep=float((s > 15).mean()), hollow=float((h.mean() - lo) / max(hi - lo, 1)), streams=sum(x[1] for x in mine) / 1000 / max(k.sum() * 0.0009, 1), order=max([x[2] for x in mine], default=0),
                             town=share(21, 22, 23, 24), paved=share(23, 24), forest=share(41, 42, 43), wet=share(90, 95), crops=share(81, 82), dry=share(31, 52, 71), water=share(11), reaches=[x[0] for x in mine])
        out.write_text(json.dumps(rows)); print(key, len(rows), 'sub-watersheds', f'{time.time() - t0:.0f} s', flush=True)


if __name__ == '__main__':
    main()
