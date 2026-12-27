"""Step 8 of the HAND study: let the water of a big river spread over the land beside it, whatever small stream that land drains to.

    spread.py [area PLACES...]       (numba, rasterio; needs data/PLACE-dem.tif, USGS elevation at 10 m)
HAND floods a cell only from the stream it drains to. Here every spot near a large river also gets the level of the nearest point on that river,
if that is above the ground and connected. Two settings, how large and how near, are chosen in the other cities only.
"""
import json
import sys
import types
from pathlib import Path

import numpy as np
import rasterio
from numba import njit
from scipy.ndimage import distance_transform_edt, label

from correlate import W

D = W / 'data'; FLOWS, REACH = (50, 150, 500, 1500), (1000, 3000, 10000); FT = 0.3048
sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]; sys.modules.setdefault('osgeo', types.ModuleType('osgeo')); sys.modules['osgeo'].osr = None
from maps.atlas_places import PLACES                                                  # noqa: E402

HUCS = {k: p.hucs for k, p in PLACES.items()}
CITIES = 'provo saltlake stgeorge ogden logan kerrville braunfels houston dallas austin tuscaloosa montgomery selma elba huntsville'.split()


@njit(cache=True)
def along(level, line, half):
    """The river's own water level at every cell of its line: the median of the wet cells around it."""
    n, m = level.shape; out = np.full((n, m), np.nan)
    for r in range(n):
        for c in range(m):
            if line[r, c]:
                w = level[max(r - half, 0):r + half + 1, max(c - half, 0):c + half + 1].copy().ravel(); w = w[w > -1e8]
                if w.size >= 20: out[r, c] = np.median(w)
    return out


def rivers(key, at, shape, year=100):
    """The 1% flow (m3/s) of the river on each cell of its line, the largest first. 0: no river."""
    import geopandas as gpd
    from rasterio.features import rasterize
    flow = {int(k): v[6] for k, v in json.loads((D / f'flows-{key}.json').read_text()).items()}; parts = []; t = at['transform']; n, m = shape
    for h in HUCS[key]:
        g = gpd.read_file(D / 'huc' / h / 'nwm_subset_streams.gpkg').to_crs(at['crs']); g = g.cx[t.c:t.c + m * t.a, t.f + n * t.e:t.f]; parts += [(x, flow.get(int(i), 0)) for x, i in zip(g.geometry, g['ID'])]
    parts = sorted((p for p in parts if p[1] > 0), key=lambda p: p[1]); return rasterize(parts, shape, transform=t, fill=0, dtype='float64')


def spread(depth, ground, line, least, reach):
    """HAND's flood plus the land a large river (1% flow of at least `least` m3/s) would fill sideways, up to `reach` meters away."""
    level = along(surface(depth, ground), line >= least, 12); have = np.isfinite(level)
    if not have.any(): return depth > 0, level
    far, at = distance_transform_edt(~have, return_indices=True); flat = level[at[0], at[1]]; low = (flat > ground + 0.03) & (far * 10 <= reach)
    part, _ = label(low, np.ones((3, 3))); keep = np.unique(part[have & low]); return (depth > 0) | np.isin(part, keep[keep > 0]), np.where(low, flat, np.nan)


def load(key, run):
    """Depth in meters on the 10 m grid of the ground. run: 100, 500, or the name of a corrected flood."""
    with rasterio.open(D / f'{key}-dem.tif') as d: ground, at = d.read(1).astype(np.float64), d.profile
    if (f := D / f'{key}-all-{run}.tif').exists():                                      # a large area, already put together by metro.py: single precision, or it does not fit
        with rasterio.open(f) as d: a = d.read(1, out_shape=ground.shape); return np.where(np.isfinite(a) & (a > 0), a, 0).astype(np.float32), ground.astype(np.float32), at
    names = [D / f'{key}-{run}.tif'] if not str(run).isdigit() else sorted(D.glob(f'{key}-[01]*-{run}.tif')); best = None
    for f in names:
        with rasterio.open(f) as d: a = d.read(1, masked=True).filled(0); a = np.where(np.isfinite(a) & (a > 0), a, 0)
        best = a if best is None else np.maximum(best, a)
    if not str(run).isdigit(): best = best * FT
    n, m = ground.shape; return best[:2 * n, :2 * m].reshape(n, 2, m, 2).max((1, 3)), ground, at


def zone(key, shape):
    with rasterio.open(D / f'{key}-fema.tif') as d: f = d.shape[0] // shape[0]; return d.read(1)[:f * shape[0]:f, :f * shape[1]:f]


def surface(depth, ground):
    wet = depth > 0; s = np.where(wet, ground + depth, np.nan); return np.where(wet, s, -1e9)


def score(wet, z, year):
    yes = (z == 1) | ((z == 2) & (year == 500)); k = (z > 0) & (z < 4); return np.array([(wet & yes & k).sum(), (wet & ~yes & k).sum(), (~wet & yes & k).sum()], float) * 1e-4


csi = lambda c: c[0] / c.sum()      # noqa: E731
def one(key):
    depth, ground, at = load(key, 100); z = zone(key, ground.shape); line = rivers(key, at, ground.shape); r = {'raw': score(depth > 0, z, 100).tolist()}
    for q in FLOWS:
        for d in REACH: r[f'{q} {d}'] = score(spread(depth, ground, line, q, d)[0], z, 100).tolist()
    print(f'{key:11}', *(f'{k} {csi(np.array(v)):.2f}|' for k, v in r.items()), flush=True); return r


def area(key):
    """A large area with the setting that was best in the fifteen cities → data/PLACE-spread100.tif (feet)"""
    res = json.loads((W / 'study' / 'spread-cities.json').read_text()); q, d = map(int, max((k for k in res['provo'] if k != 'raw'), key=lambda k: csi(sum(np.array(v[k]) for v in res.values()))).split()); depth, ground, at = load(key, 100); z = zone(key, ground.shape); wet, flat = spread(depth, ground, rivers(key, at, ground.shape), q, d)
    a, b = score(depth > 0, z, 100), score(wet, z, 100); print(f'{key}: rivers over {q} m3/s, up to {d} m: overlap {csi(a):.3f} -> {csi(b):.3f}', flush=True); at.update(dtype='float32', nodata=0, compress='deflate', tiled=True, blockxsize=256, blockysize=256)
    with rasterio.open(D / f'{key}-spread100.tif', 'w', **at) as f: f.write(np.where(wet, np.maximum(depth, np.nan_to_num(flat - ground)) / FT, 0).clip(0).astype(np.float32), 1)
    (W / 'study' / f'spread-{key}.json').write_text(json.dumps(dict(flow=q, reach=d, raw=a.tolist(), new=b.tolist())))


if __name__ == '__main__' and sys.argv[1:2] == ['area']:
    for k in sys.argv[2:]: area(k)
elif __name__ == '__main__':
    from concurrent.futures import ProcessPoolExecutor
    along(np.zeros((3, 3)), np.zeros((3, 3), bool), 1)                                 # compile once
    with ProcessPoolExecutor(4) as pool: res = dict(zip(CITIES, pool.map(one, CITIES)))
    (W / 'study' / 'spread.json').write_text(json.dumps(res))
    for k in res['provo']: c = sum(np.array(res[x][k]) for x in CITIES); print(f'{k:12} overlap {csi(c):.3f}  found {c[0] / (c[0] + c[2]):.0%}  false {c[1] / (c[0] + c[1]):.0%}')
    left = [];
    for x in CITIES: best = max((k for k in res[x]), key=lambda k: csi(sum(np.array(res[y][k]) for y in CITIES if y != x))); left.append(np.array(res[x][best])); print(f'  {x:11} setting from the others: {best:10} {csi(np.array(res[x]["raw"])):.2f} -> {csi(left[-1]):.2f}')
    c = sum(left); print(f'chosen without the city itself: overlap {csi(c):.3f}  found {c[0] / (c[0] + c[2]):.0%}  false {c[1] / (c[0] + c[1]):.0%}')
    import rasterio.transform                                                          # for the map of Selma: the setting comes from the other 14 cities
    key, (q, d) = 'selma', map(int, max((k for k in res['selma'] if k != 'raw'), key=lambda k: csi(sum(np.array(res[y][k]) for y in CITIES if y != 'selma'))).split()); depth, ground, at = load(key, 100); wet, _ = spread(depth, ground, rivers(key, at, ground.shape), q, d)
    with rasterio.open(D / f'{key}-fema.tif') as f: p = f.profile; big = np.zeros(f.shape, np.float32)
    a = np.repeat(np.repeat(wet, 2, 0), 2, 1)[:big.shape[0], :big.shape[1]]; big[:a.shape[0], :a.shape[1]] = a; p.update(dtype='float32', nodata=0)
    with rasterio.open(D / f'{key}-spread100.tif', 'w', **p) as f: f.write(big, 1)
    (W / 'study' / 'spread-chosen.json').write_text(json.dumps(dict(flow=q, reach=d, raw=res[key]['raw'], new=res[key][f'{q} {d}'])))
