"""Step 1 of the HAND study: for every river reach, how much of each 0.1 m of height above the stream lies in areas that flood statistically.

    reaches.py PLACES...    (JOBS: how many watersheds at the same time; runs in QGIS's Python; needs the atlas folder ATLAS with flows, NOAA's HAND data and FEMA's zones)
Areas that flood statistically: FEMA's zones with a 1% and a 0.2% chance a year, and where satellites saw water in at least half of the years.
Writes reaches-PLACE.json (whole reaches, for the study) and part-PLACE.json (all on the map, for finished maps): per reach the histograms, the stage NOAA's rating curve gives for our 2, 100 and 500-year flow, slope and size.
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]; W = Path(os.environ['ATLAS']); D = W / 'data'
import numpy as np                                                                    # noqa: E402
from osgeo import gdal, ogr, osr                                                      # noqa: E402

from areas import AREAS as PLACES                                                     # noqa: E402
from maps.atlas import curves                                                         # noqa: E402
from maps.atlas_places import YEARS, box                                              # noqa: E402
from plugins.hand_modeler import model                                                # noqa: E402

gdal.UseExceptions(); gdal.PushErrorHandler('CPLQuietErrorHandler'); STEP, BINS = 0.1, 300                                              # up to 30 m
PART = 0.05                                                                           # how much of a reach must be on the map for finished maps. The study takes those that are whole on it


def zones(key, t, shape, wkt, place=None):
    """1: a 1% chance a year, 2: 0.2%, 3: mapped as dry, 0: not studied (or open water with no flood zone)."""
    m = gdal.GetDriverByName('MEM').Create('', shape[1], shape[0], 1, gdal.GDT_Byte); m.SetGeoTransform(t); m.SetProjection(wkt)
    v = gdal.VectorTranslate(f'/vsimem/{key}.gpkg', str(W / 'fema' / f'{place or key}.geojson'), format='GPKG', dstSRS=wkt, layerName='z', makeValid=True); l = v.GetLayer(0)
    for code, where in ((3, "FLD_ZONE = 'X'"), (2, "ZONE_SUBTY LIKE '0.2 PCT%'"), (1, "SFHA_TF = 'T'"), (0, "FLD_ZONE = 'VE' OR ZONE_SUBTY LIKE '%COASTAL%' OR FLD_ZONE IN ('OPEN WATER', 'D')")):      # waves on a lake are no river flood
        l.SetAttributeFilter(where); gdal.RasterizeLayer(m, [1], l, burn_values=[code])
    detail = gdal.GetDriverByName('MEM').Create('', shape[1], shape[0], 1, gdal.GDT_Byte); detail.SetGeoTransform(t); detail.SetProjection(wkt)
    l.SetAttributeFilter("SFHA_TF = 'T' AND FLD_ZONE IN ('AE','AH','AO')"); gdal.RasterizeLayer(detail, [1], l, burn_values=[1])
    a, b = m.ReadAsArray(), detail.ReadAsArray(); l = v = None; gdal.Unlink(f'/vsimem/{key}.gpkg'); return a, b


def streams(root):
    """{feature_id: (slope, order)} from the river lines that come with the data."""
    d = ogr.Open(str(root / 'nwm_subset_streams.gpkg')); l = d.GetLayer(0); names = [f.GetName() for f in l.schema]; low = {n.lower(): n for n in names}; out = {}
    a, s, o = low.get('id') or low.get('feature_id'), low.get('slope') or low.get('so'), low.get('order_')
    if a is None: raise SystemExit(names)
    for f in l: out[int(f[a])] = (float(f[s]) if s and f[s] is not None else None, int(f[o]) if o and f[o] is not None else None)
    return out


def watershed(job):
    """All reaches of one watershed that are on the map: [(how much of it is there, its row)]"""
    key, huc = job; p = PLACES[key]; flows = {int(k): v for k, v in json.loads((D / f'flows-{key}.json').read_text()).items()}; out = []; root = D / 'huc' / huc; tab = curves(root); line = streams(root); big = None
    for name, rem, cat, _, whole in model._branches(model.find(root)):
        if not whole or name not in tab: continue
        h, c = gdal.Open(str(rem)), gdal.Open(str(cat)); t, wkt = h.GetGeoTransform(), h.GetProjection(); a, b = osr.SpatialReference(), osr.SpatialReference(wkt); a.ImportFromEPSG(p.epsg)
        for s in (a, b): s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        x0, y0, x1, y1 = osr.CoordinateTransformation(a, b).TransformBounds(*box(p), 21); c0, c1, r0, r1 = (int(v) for v in ((x0 - t[0]) / t[1], (x1 - t[0]) / t[1], (y1 - t[3]) / t[5], (y0 - t[3]) / t[5]))
        c0, r0, c1, r1 = max(c0, 0), max(r0, 0), min(c1, h.RasterXSize), min(r1, h.RasterYSize)
        if c1 - c0 < 5 or r1 - r0 < 5: continue
        code = c.ReadAsArray(c0, r0, c1 - c0, r1 - r0)
        if not (code > 0).any(): continue
        hb = h.GetRasterBand(1); z = h.ReadAsArray(c0, r0, c1 - c0, r1 - r0); bad = z == hb.GetNoDataValue(); z = z * (0.001 if hb.DataType == gdal.GDT_Int16 else 1.0); tw = (t[0] + c0 * t[1], t[1], 0, t[3] + r0 * t[5], 0, t[5])
        def answers(tw, shape):
            zone, fine = zones(f'{key}-{huc}', tw, shape, wkt, key); s = gdal.Warp('', str(D / f'{key}-seen.tif'), format='MEM', dstSRS=wkt, outputBounds=(tw[0], tw[3] + shape[0] * t[5], tw[0] + shape[1] * t[1], tw[3]), width=shape[1], height=shape[0], resampleAlg='near').ReadAsArray(); return zone, fine, (s >= 50) & (s <= 100)
        if big is None and name == '0': big = tw, z.shape, answers(tw, z.shape)       # branch 0 is the whole watershed: the zones are burned once, and the others cut from it
        zone = None
        if big:
            dc, dr = (tw[0] - big[0][0]) / t[1], (tw[3] - big[0][3]) / t[5]; ic, ir = round(dc), round(dr)
            if abs(dc - ic) < 0.05 and abs(dr - ir) < 0.05 and ic >= 0 and ir >= 0 and ir + z.shape[0] <= big[1][0] and ic + z.shape[1] <= big[1][1]: zone, fine, wet = (v[ir:ir + z.shape[0], ic:ic + z.shape[1]] for v in big[2])
        if zone is None: zone, fine, wet = answers(tw, z.shape)
        whole_count = np.bincount(np.clip(c.ReadAsArray(), 0, None).ravel().astype(np.int64)); rating = tab[name]; rating.fit(c.GetRasterBand(1).ComputeRasterMinMax(False)[1]); back = {rating.code[i]: i for i in rating.curve}
        ok = (code > 0) & ~bad; k = code[ok].astype(np.int64); bins = np.minimum(z[ok] / STEP, BINS).astype(np.int64); zone, fine, wet = zone[ok], fine[ok], wet[ok]; here = np.unique(k); at = np.searchsorted(here, k); n = len(here) * (BINS + 1)
        hist = lambda m: np.bincount((at * (BINS + 1) + bins)[m], minlength=n).reshape(len(here), -1)      # noqa: E731
        one, two, dry, seen, det = hist(zone == 1), hist(zone == 2), hist(zone == 3), hist(wet), hist(fine == 1); total = np.bincount(at, minlength=len(here))
        for j, q in enumerate(here):
            i = back.get(int(q)); f = rating.feature.get(i) if i is not None else None
            if i is None or f not in flows or i in rating.lake or total[j] < PART * whole_count[q] or one[j].sum() + two[j].sum() == 0: continue
            st, qs = rating.curve[i]; g = np.isfinite(qs); slope, order = line.get(f, (None, None))
            out.append((total[j] / whole_count[q], dict(place=key, huc=huc, branch=name, reach=i, feature=f, slope=slope, order=order, cells=int(total[j]), whole=int(whole_count[q]), cell=abs(t[1] * t[5]), q=[flows[f][YEARS.index(y)] for y in (2, 100, 500)], stage=[rating.stage(i, flows[f][YEARS.index(y)]) for y in (2, 100, 500)],
                                                        st=[round(float(v), 3) for v in st[g]], qs=[round(float(v), 4) for v in qs[g]], one=one[j].tolist(), two=two[j].tolist(), dry=dry[j].tolist(), seen=seen[j].tolist(), fine=int(det[j].sum()))))
    print(' ', key, huc, len(out), 'reaches', flush=True); return out


def main():
    keys = sys.argv[1:] or list(PLACES); jobs = [(k, h) for k in keys for h in PLACES[k].hucs]; n = int(os.environ.get('JOBS', 1)); (W / 'study').mkdir(exist_ok=True)
    if n == 1: got = list(map(watershed, jobs))
    else:
        with ProcessPoolExecutor(n) as pool: got = list(pool.map(watershed, jobs))
    for key in keys:
        rows = [r for (k, _), v in zip(jobs, got) if k == key for r in v]
        for name, least in (('reaches', 0.95), ('part', PART)): out = [r for share, r in rows if share >= least]; (W / 'study' / f'{name}-{key}.json').write_text(json.dumps(out)); print(key, name, len(out), 'reaches', sum(r['fine'] > 0 for r in out), 'studied in detail', flush=True)


if __name__ == '__main__':
    main()
