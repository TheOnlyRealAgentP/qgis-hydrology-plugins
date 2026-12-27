"""HAND 2.0 for a whole metropolitan area: the corrections worked out by hand on the Provo River, now on every river FEMA has cross sections for.

    hand2.py stage PLACES...    how high NOAA's rating curves put the 1% flood          (QGIS's Python)
    hand2.py rare PLACES...     every river taught by its 1% cross sections, judged on the 0.2% flood
    hand2.py pick PLACES...     how small a river still gets the check of the ground beside it, chosen in the other area
    hand2.py run PLACES...      the maps and their scores                               (geopandas, scipy; after metro.py sections)
What changed there, and what it means here:
  1. The real channel. A river line from the national data lies beside the river, not in it. River cells get the lowest ground within 45 m.
  2. The water surface. Not a height above the stream but an elevation above the sea, carried from section to section along the river.
  3. Near the river, the ground itself. Within 300 m a cell floods if it is lower than the closest water, wherever it drains to.
Every version is scored against FEMA's 1% zone in the same places. FEMA's own water surface made that zone, so its score shows how well the MAPPING works,
not how well the flood is predicted. The versions that use NOAA's flow and curves have not seen FEMA's zone.
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]; W = Path(os.environ['ATLAS']); D, S = W / 'data', W / 'study'
import numpy as np                                                                    # noqa: E402

KEEP = {'fema': 'lab'}                                                                 # kept as a map; `pick` adds the best one with NOAA's flow
LEAST = (0, 3, 10, 30, 100, 300)                                                       # m3/s: how large a river must be for the check of the ground beside it
FT = 0.3048; CHANNEL, NEAR, AROUND, GAP = 45.0, 300.0, 3000.0, 3000.0                   # m: how far the real channel may lie, the check beside the river, the part that is scored, the longest way without a section


def stage(key):
    """{feature_id: [height above the channel in the 2, 100 and 500-year flood]}, the river's own branch before branch 0."""
    from maps.atlas_places import PLACES, YEARS
    from maps.atlas import curves
    flows = {int(k): v for k, v in json.loads((D / f'flows-{key}.json').read_text()).items()}; own, rest = {}, {}
    for huc in PLACES[key].hucs:
        for name, r in curves(D / 'huc' / huc).items():
            for i, f in r.feature.items():
                if f in flows and i in r.curve and i not in r.lake: (rest if name == '0' else own).setdefault(f, []).append([r.stage(i, flows[f][YEARS.index(y)]) for y in (2, 100, 500)])
    out = {f: [round(float(v), 3) for v in np.median(a, 0)] for f, a in (rest | own).items()}; (S / f'stage-{key}.json').write_text(json.dumps(out)); print(key, len(out), 'rivers', flush=True)


def network(key, crs, frame):
    """Every river of the model on the map, joined into stems: from the head of each river to the place where it ends in a larger one."""
    import geopandas as gpd
    from shapely.ops import linemerge
    import types; sys.modules.setdefault('osgeo', types.ModuleType('osgeo')); sys.modules['osgeo'].osr = None
    from maps.atlas_places import PLACES
    q = {int(k): v[6] for k, v in json.loads((D / f'flows-{key}.json').read_text()).items()}; line, down = {}, {}
    for h in PLACES[key].hucs:
        g = gpd.read_file(D / 'huc' / h / 'nwm_subset_streams.gpkg').to_crs(crs)
        for i, to, s in zip(g['ID'], g['to'], g.geometry):
            s = linemerge(s) if s.geom_type == 'MultiLineString' else s
            if s.geom_type == 'LineString': line[int(i)] = s; down[int(i)] = int(to or 0)
    up = {}
    for i, t in down.items(): up.setdefault(t, []).append(i)
    main = {t: max(v, key=lambda i: q.get(i, 0)) for t, v in up.items()}; stems = []
    for i in line:
        if main.get(down[i]) == i and down[i] in line: continue                        # not the lower end of a stem
        one = [i]
        while (u := main.get(one[-1])) in line: one.append(u)
        stems.append(one[::-1])                                                       # head first
    return line, stems, q


def points(line, stem, step=5.0):
    """Points every few meters down a stem: (x, y, meters from its head, feature)."""
    out, at = [], 0.0
    for i in stem:
        s = line[i]; n = max(int(s.length / step), 1); d = np.linspace(0, s.length, n + 1)
        from shapely import get_coordinates, line_interpolate_point
        c = get_coordinates(line_interpolate_point(s, d))
        if out and np.hypot(*(c[0] - out[-1][-1, :2])) > np.hypot(*(c[-1] - out[-1][-1, :2])) + 20: c = c[::-1]      # drawn upstream
        out.append(np.c_[c, at + d, np.full(len(c), i)]); at += s.length
    return np.concatenate(out)


def rare(key): run(key, True)


def run(key, rare=False):
    import geopandas as gpd
    import rasterio
    from rasterio.features import rasterize
    from scipy.ndimage import distance_transform_edt, minimum_filter, label
    from shapely import STRtree
    from hydro import core
    t0 = time.time()
    with rasterio.open(D / f'{key}-dem.tif') as d: z, prof = d.read(1).astype(np.float32), d.profile; T, crs = d.transform, d.crs
    z[z < -100] = np.nan; n, m = z.shape; cell = T.a; k = int(CHANNEL / cell); disk = np.hypot(*np.mgrid[-k:k + 1, -k:k + 1]) * cell <= CHANNEL; low = minimum_filter(np.where(np.isfinite(z), z, 1e6), footprint=disk).astype(np.float32)
    line, stems, q = network(key, crs, None); height = {int(a): b for a, b in json.loads((S / f'stage-{key}.json').read_text()).items()}
    xs = gpd.read_file(W / 'fema' / f'{key}-sections.geojson').to_crs(crs); ids = list(line); tree = STRtree([line[i] for i in ids]); a, b = tree.query(xs.geometry.values, predicate='intersects'); pick = {}
    for s, j in zip(a, b):
        if q.get(ids[j], 0) > q.get(pick.get(s, -1), -1): pick[int(s)] = ids[j]        # a section crosses the largest river it touches
    where = {}
    for s, i in pick.items():
        x = xs.geometry.iloc[s].intersection(line[i]).centroid; where.setdefault(i, []).append((x.x, x.y, float(xs['WSEL_REG'].iloc[s]) * (FT if str(xs['LEN_UNIT'].iloc[s]).lower().startswith('f') else 1), s))
    P, check = [], []                                                                  # P: row, column, FEMA's surface, NOAA's surface, channel, feature
    for stem in stems:
        p = points(line, stem); c, r = ((p[:, 0] - T.c) / cell).astype(int), ((T.f - p[:, 1]) / cell).astype(int); ok = (c >= 0) & (c < m) & (r >= 0) & (r < n)
        if not ok.any(): continue
        bed = np.full(len(p), np.nan); bed[ok] = low[r[ok], c[ok]]; bed[bed > 1e5] = np.nan; bed = np.fmin.accumulate(np.where(np.isfinite(bed), bed, np.inf)); bed[~np.isfinite(bed)] = np.nan      # a river never climbs
        noaa = bed + np.array([height.get(int(f), (np.nan,) * 3)[1] for f in p[:, 3]]); marks = []
        for i in stem:
            for x, y, w, s in where.get(i, ()):
                j = np.argmin((p[:, 0] - x) ** 2 + (p[:, 1] - y) ** 2)
                if np.isfinite(bed[j]) and -0.5 < w - bed[j] < 30: marks.append((p[j, 2], w)); check.append((i, w - bed[j], height.get(i, (np.nan,) * 3)[1], q.get(i, 0), x, y))
        fema = np.full(len(p), np.nan)
        if len(marks) >= 2:
            marks = np.array(sorted(marks)); g = np.searchsorted(marks[:, 0], p[:, 2]); inside = (g > 0) & (g < len(marks)); j = np.clip(g, 1, len(marks) - 1); near = marks[j, 0] - marks[j - 1, 0] <= GAP; fema = np.where(inside & near, np.interp(p[:, 2], *marks.T), np.nan)
        P.append(np.c_[r, c, fema, noaa, bed, p[:, 3]][ok])
    P = np.concatenate(P); check = np.array(check); print(f'{key}: {len(xs)} sections, {len(check)} on a river of the model, {len(np.unique(check[:, 0]))} reaches; {np.isfinite(P[:, 2]).sum() * 5 / 1000:.0f} km of river with FEMA\'s surface, {time.time() - t0:.0f} s', flush=True)
    # the number each reach's level is off by, from other reaches of the same sub-watershed
    land = json.loads((S / f'landscape-{key}.json').read_text()); sub = {i: h for h, s in land.items() for i in s['reaches']}; good = np.isfinite(check[:, 2]) & (check[:, 2] > 0.05) & (check[:, 1] > 0.05); f = check[good, 0].astype(int); y = np.log(check[good, 1] / check[good, 2]); each = {i: np.median(y[f == i]) for i in np.unique(f)}; by = {}
    for i, v in each.items(): by.setdefault(sub.get(i), []).append((i, v))
    everything = np.median(list(each.values())); by.pop(None, None)
    def shift(i): v = [w for j, w in by.get(sub.get(i), ()) if j != i]; return float((np.sum(v) + 2 * everything) / (len(v) + 2)) if v else 0.0      # two reaches' worth of "like everywhere else"; where nothing was studied, NOAA's level stays
    move = {i: np.exp(shift(i)) for i in line}
    flow = np.array([q.get(int(i), 0.0) for i in P[:, 5]])
    def cells(surface, good):
        """The river cells and their water: where rivers share a cell the higher one counts."""
        r, c, v = P[good, 0].astype(int), P[good, 1].astype(int), surface[good].astype(np.float32); reach = np.zeros((n, m), np.int32); order = np.argsort(v); reach[r[order], c[order]] = np.arange(1, len(v) + 1); return reach, np.r_[np.nan, v[order]].astype(np.float32)
    def drains(surface):
        """Depth from the river each cell drains to, in meters; surface: the elevation of the water on every point of P, NaN where unknown."""
        reach, level = cells(surface, np.isfinite(surface)); fixed = np.where(reach > 0, low, z).astype(np.float32); rim, way = core.flow(core.burn(fixed, reach > 0), cell, cell); to = core.hand(fixed, way, reach, cell, cell)[2]; w = level[to]; d = np.nan_to_num(w - z).clip(0).astype(np.float32); d[(w <= rim) & (reach == 0)] = 0; return d, reach > 0      # a hollow stays dry until the water stands above the lowest rim on the way in
    def beside(surface, least):
        """Depth from the closest river of at least this 1% flow, up to 300 m away."""
        reach, level = cells(surface, np.isfinite(surface) & (flow >= least)); far, at = distance_transform_edt(reach == 0, return_indices=True); w = level[reach[at[0], at[1]]] - z; w[far * cell > NEAR] = 0; return np.nan_to_num(w).clip(0).astype(np.float32)
    if rare:                                                                           # each river's curve moved to the level of its own 1% cross sections, then judged on the 0.2% flood
        three = np.array([height.get(int(i), (np.nan,) * 3) for i in P[:, 5]]); own = (P[:, 2] - P[:, 4]) / three[:, 1]; own = np.where(np.isfinite(own) & (own > 0), np.clip(own, 0.2, 10), np.array([move.get(int(i), 1.0) for i in P[:, 5]])); surface = P[:, 4] + three[:, 2] * own; a, _ = drains(surface); chosen = json.loads((S / f'hand2-{key}.json').read_text()); wet = np.maximum(a, beside(surface, chosen.get('least', 30)))
        on = np.zeros((n, m), bool); k_ = np.isfinite(P[:, 2]); on[P[k_, 0].astype(int), P[k_, 1].astype(int)] = True; around = distance_transform_edt(~on) * cell <= AROUND; lake = D / f'{key}-lake.gpkg'; dry = rasterize(gpd.read_file(lake).to_crs(crs).geometry, (n, m), transform=T, fill=0, default_value=1).astype(bool) if lake.exists() else np.zeros((n, m), bool)
        with rasterio.open(D / f'{key}-fema.tif') as d: zone = d.read(1, out_shape=(n, m))
        wet[dry] = 0; known = (zone > 0) & (zone < 4) & around & ~dry; yes = (zone == 1) | (zone == 2); maps = {'sections': wet > 0, 'zone100': zone == 1}
        for name, f in (('noaa', f'{key}-all-500'), ('own', f'{key}-own500'), ('sub', f'{key}-ws2500'), ('mix', f'{key}-mix500')):
            with rasterio.open(D / f'{f}.tif') as d: v = d.read(1, out_shape=(n, m), masked=True).filled(0); maps[name] = np.isfinite(v) & (v > 0)
        chosen['rare'] = {k: {q: float((w & known).sum() * cell * cell * 1e-6) for q, w in (('hit', v & yes), ('false', v & ~yes), ('miss', ~v & yes))} for k, v in maps.items()}
        for k, c in chosen['rare'].items(): print(f'  0.2% flood, {k:10} overlap {c["hit"] / sum(c.values()):.3f}  found {c["hit"] / (c["hit"] + c["miss"]):.0%}  false {c["false"] / (c["hit"] + c["false"]):.0%}', flush=True)
        prof.update(dtype='float32', nodata=0, compress='deflate', tiled=True, blockxsize=256, blockysize=256)
        with rasterio.open(D / f'{key}-lab500.tif', 'w', **prof) as d: d.write((wet / FT).astype(np.float32), 1)
        (S / f'hand2-{key}.json').write_text(json.dumps(chosen)); return
    old = None
    for f_ in sorted(D.glob(f'{key}-all-100.tif')) or sorted(D.glob(f'{key}-[01]*-100.tif')):
        with rasterio.open(f_) as d: v = d.read(1, out_shape=(n, m), masked=True).filled(0)
        v = np.where(np.isfinite(v) & (v > 0), v, 0).astype(np.float32); old = v if old is None else np.maximum(old, v)
    with rasterio.open(D / f'{key}-fema.tif') as d: zone = d.read(1, out_shape=(n, m))
    first, on = drains(P[:, 2]); around = distance_transform_edt(~on) * cell <= AROUND; known = (zone > 0) & (zone < 4); keep = {'noaa': old, 'fema drain': first, 'fema': np.maximum(first, beside(P[:, 2], 0))}; print(f'  FEMA\'s level mapped, {time.time() - t0:.0f} s', flush=True)
    keep['noaa channel'] = a = drains(P[:, 3])[0]; keep['noaa near'] = np.maximum(a, beside(P[:, 3], 0)); moved = P[:, 4] + (P[:, 3] - P[:, 4]) * np.array([move.get(int(i), 1.0) for i in P[:, 5]]); keep['noaa moved'] = a = drains(moved)[0]
    for least in LEAST: keep[f'noaa moved {least}'] = np.maximum(a, beside(moved, least))
    lake = D / f'{key}-lake.gpkg'; dry = np.zeros((n, m), bool)
    if lake.exists(): dry = rasterize(gpd.read_file(lake).to_crs(crs).geometry, (n, m), transform=T, fill=0, default_value=1).astype(bool)
    out = dict(sections=len(xs), used=len(check), reaches=len(each), km=float(np.isfinite(P[:, 2]).sum() * 5 / 1000), ratio=float(np.exp(everything)), middle=[float(v) for v in np.exp(np.percentile(list(each.values()), [25, 75]))], score={}, area={})
    area = {'near the studied rivers': known & around & ~dry}
    if (extra := W / 'lab12' / f'{key}-study.fgb').exists(): area['the first test square'] = known & ~dry & rasterize(gpd.read_file(extra).to_crs(crs).geometry, (n, m), transform=T, fill=0, default_value=1).astype(bool)
    for name, v in keep.items():
        v[dry] = 0; wet = v > 0
        for place, k_ in area.items(): h, fa, mi = (float((x & k_).sum() * cell * cell * 1e-6) for x in (wet & (zone == 1), wet & (zone != 1), ~wet & (zone == 1))); out['score'].setdefault(place, {})[name] = dict(hit=h, false=fa, miss=mi); print(f'  {place:24} {name:14} overlap {h / (h + fa + mi):.3f}  found {h / (h + mi):.0%}  false {fa / max(h + fa, 1e-9):.0%}', flush=True)
        if name in KEEP or name.startswith('noaa moved '):
            prof.update(dtype='float32', nodata=0, compress='deflate', tiled=True, blockxsize=256, blockysize=256)
            with rasterio.open(D / (f'{key}-{KEEP[name]}100.tif' if name in KEEP else f'{key}-moved{name[11:]}.tif'), 'w', **prof) as d: d.write((v / FT).astype(np.float32), 1)
    (S / f'hand2-{key}.json').write_text(json.dumps(out)); np.savez(S / f'hand2-{key}.npz', check=check); print(f'  FEMA\'s level is {out["ratio"]:.2f} times NOAA\'s (middle half {out["middle"][0]:.2f} to {out["middle"][1]:.2f}); {time.time() - t0:.0f} s', flush=True)


def pick(*keys):
    """The smallest river that gets the check beside it, for each area as it was best in the others: no area chooses for itself."""
    import shutil
    H = {k: json.loads((S / f'hand2-{k}.json').read_text()) for k in keys}; place = 'near the studied rivers'; csi = lambda r: r['hit'] / (r['hit'] + r['false'] + r['miss'])      # noqa: E731
    for k in keys:
        least = max(LEAST, key=lambda v: np.mean([csi(H[o]['score'][place][f'noaa moved {v}']) for o in keys if o != k])); H[k]['least'] = least; H[k]['score'][place]['noaa chosen'] = H[k]['score'][place][f'noaa moved {least}']; shutil.copy(D / f'{k}-moved{least}.tif', D / f'{k}-labmove100.tif'); (S / f'hand2-{k}.json').write_text(json.dumps(H[k])); print(k, 'check beside rivers of', least, 'm3/s and more: overlap', round(csi(H[k]['score'][place]['noaa chosen']), 3), {v: round(csi(H[k]['score'][place][f'noaa moved {v}']), 3) for v in LEAST})


if __name__ == '__main__':
    what, *keys = sys.argv[1:]
    if what == 'pick': pick(*keys)
    else:
        for k_ in keys: globals()[what](k_)
