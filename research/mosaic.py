"""Step 7b of the HAND study: finished flood maps, corrected and not, against FEMA's zones, cell by cell.

    mosaic.py PLACES...    (runs in QGIS's Python; after export.py)
The reaches of a finished map overlap: a cell can flood from any river, the deepest counts. That is what a person sees, so this is the fairest score.
  raw 100, raw 500   NOAA's curves as they are
  rule 100           corrected by a rule learned in the other cities, judged on FEMA's 1% zone
  own 500            each reach corrected with its own 1% zone, judged on the 1% and 0.2% zones together
Writes study/mosaic-PLACE.json and, for the maps, data/PLACE-RUN.tif (feet) and data/PLACE-fema.tif.
"""
import json
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]; W = Path(os.environ['ATLAS']); D = W / 'data'
import numpy as np                                                                    # noqa: E402
from osgeo import gdal                                                                # noqa: E402

from maps import atlas                                                                # noqa: E402
from maps.atlas_places import PLACES, YEARS, box                                      # noqa: E402
from plugins.hand_modeler import model                                                # noqa: E402
from reaches import zones                                                             # noqa: E402

gdal.UseExceptions(); factor = json.loads((W / 'study' / 'factors.json').read_text()); down = {int(k): v for k, v in json.loads((W / 'study' / 'topology.json').read_text()).items()}


def grid(key, src): return gdal.Warp('', src, format='MEM', dstSRS=f'EPSG:{PLACES[key].epsg}', outputBounds=box(PLACES[key]), xRes=PLACES[key].cell, yRes=PLACES[key].cell, resampleAlg='near', multithread=True)


def flood(key, kind, year):
    """Feet of water with every curve moved by its factor. Reaches without one stay as they are."""
    out = D / f'{key}-{kind}{year}.tif'; p = PLACES[key]; flows = {int(k): v for k, v in json.loads((D / f'flows-{key}.json').read_text()).items()}; best = None
    if out.exists() and out.stat().st_mtime > max((W / 'study' / 'factors.json').stat().st_mtime, (D / f'flows-{key}.json').stat().st_mtime): d = gdal.Open(str(out)); return d.ReadAsArray(), (d.GetGeoTransform(), d.GetProjection())
    for huc in p.hucs:
        root = str(D / 'huc' / huc); tab = atlas.curves(root); ids = [i for i in model.features(tab) if i in flows]
        for name, r in tab.items():
            for i, f in factor[key].get(f'{huc} {name}', {}).items():
                m = f.get(kind)
                if m: s, q = r.curve[int(i)]; r.curve[int(i)] = s, q / m
        tmp = str(D / f'tmp-{key}-{kind}.tif'); model.noaa_flood(root, tmp, {i: flows[i][YEARS.index(year)] for i in ids}, None, tab); g = grid(key, tmp); a = g.ReadAsArray(); a = np.where(np.isfinite(a) & (a > 0), a, 0) * np.float32(atlas.FT); at = g.GetGeoTransform(), g.GetProjection(); best = a if best is None else np.maximum(best, a); g = None; os.remove(tmp)
    lake = atlas.lake(key, at, best.shape)
    if lake is not None: best[lake] = 0
    atlas.write(out, best.astype(np.float32), at); return best, at


def near(key, shape, reach=5000.0, times=5.0):
    """Where the closest stream is one that joins a river at least five times as large within 5 km, and where HAND has a river at all: reservoirs are cut out of it."""
    p = PLACES[key]; has = np.zeros(shape, bool); q = {int(k): v[6] for k, v in json.loads((D / f'flows-{key}.json').read_text()).items()}; out = np.zeros(shape, bool)
    def bigger(f):
        own, at, far = q.get(f), f, 0.0
        while own and at in down and far < reach:
            to, _, length, _ = down[at]; far += length if at != f else 0
            if q.get(to, 0) >= times * own: return True
            at = to
        return False
    for huc in p.hucs:
        root = model.find(D / 'huc' / huc); r = model.ratings(root)['0']; cat = next(c for n, _, c, _, _ in model._branches(root) if n == '0'); c = gdal.Open(str(cat)); r.fit(c.GetRasterBand(1).ComputeRasterMinMax(False)[1]); a = grid(key, c).ReadAsArray(); table = np.zeros(max(int(a.max()), max(r.code.values())) + 1, bool); live = table.copy(); known = {}
        for i, f in r.feature.items(): table[r.code[i]] = known.setdefault(f, bigger(f)); live[r.code[i]] = i not in r.lake
        out |= table[np.clip(a, 0, None)] & (a > 0); has |= live[np.clip(a, 0, None)] & (a > 0)
    return out, has


def main():
    for key in sys.argv[1:] or PLACES:
        if not factor.get(key): print('no factors for', key); continue
        raw100, at = atlas.depth(key, 100); raw500, _ = atlas.depth(key, 500); zone, fine = zones(key, at[0], raw100.shape, at[1]); atlas.write(D / f'{key}-fema.tif', np.where((zone == 1) & (fine == 0), 4, zone).astype(np.uint8), at)      # 4: a rough zone without a study
        area = PLACES[key].cell ** 2 * 1e-6; out, (side, has) = {}, near(key, zone.shape); known = (zone > 0) & ~((zone == 1) & (fine == 0))
        for name, a, year in (('raw100', raw100, 100), ('rule100', flood(key, 'rule', 100)[0], 100), ('own100', flood(key, 'own', 100)[0], 100), ('raw500', raw500, 500), ('own500', flood(key, 'own', 500)[0], 500), ('zone100 as 500', (zone == 1) * 1.0, 500)):
            yes = (zone == 1) | ((zone == 2) & (year == 500)); wet = a > 0; hit, false, miss = (float((m & known).sum() * area) for m in (wet & yes, wet & ~yes, ~wet & yes)); out[name] = dict(hit=hit, false=false, miss=miss, miss_near=float((~wet & yes & known & side & has).sum() * area), miss_gone=float((~wet & yes & known & ~has).sum() * area), yes_near=float((yes & known & side).sum() * area)); print(f'{key:11} {name:15} overlap {hit / (hit + false + miss):.2f}  found {hit / (hit + miss):.0%}  false {false / max(hit + false, 1e-9):.0%}', flush=True)
        out['has two'] = bool((zone == 2).any()); (W / 'study' / f'mosaic-{key}.json').write_text(json.dumps(out))
    sys.stdout.flush(); os._exit(0)


if __name__ == '__main__':
    main()
