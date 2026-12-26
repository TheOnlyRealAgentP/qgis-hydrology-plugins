"""Terrain to HAND to flood depth, in plain numpy. Nothing here needs QGIS, so the tests can run it anywhere."""
import csv
import os
from pathlib import Path

import numpy as np

from .hydro import core, raster
from .hydro.net import Stopped

STAGES = np.arange(84) * 0.3048                 # every foot up to 25 m, the same steps NOAA uses


class Terrain:
    """Everything worked out from one elevation raster."""

    def __init__(self, dem, stream_area=1.0, rivers=None, longest=1500.0, say=lambda s: None, stop=lambda: False):
        """dem: Grid in meters. stream_area: km2 that make a stream, unless `rivers` (int32, line number + 1) says where they are."""
        self.dem, z = dem, dem.array
        self.cell = dx, dy = dem.cell
        area = dx * dy
        given = rivers is not None and (rivers > 0).any()
        say('Filling hollows and finding which way water runs')
        self.filled, self.dir = core.flow(core.burn(z, rivers > 0) if given else z, dx, dy)
        if stop(): return
        say('Adding up the area upstream of every cell')
        self.area = core.accumulate(self.dir).astype(np.float32) * np.float32(area / 1e6)
        stream = (rivers > 0) if given else self.area >= stream_area
        if not (stream & np.isfinite(z)).any():
            raise ValueError('No streams were found. Use a smaller stream area.')
        if stop(): return
        say('Splitting streams into reaches')
        self.reach, self.n = core.reaches(self.dir, stream, max(1, round(longest / ((dx + dy) / 2 * 1.2))) if longest else 0)
        say('Measuring the height above the nearest stream')
        self.hand, self.base, self.catch, self.dist = core.hand(z, self.dir, self.reach, dx, dy)
        self._describe(rivers if given else None)

    def _describe(self, rivers):
        """Length, slope, area, downstream reach and river line of each reach."""
        dx, dy = self.cell; n = self.n
        cells = np.flatnonzero(self.reach)
        name = self.reach.ravel()[cells] - 1
        d = self.dir.ravel()[cells]
        step = np.array([core._length(k, dx, dy) for k in range(8)] + [min(dx, dy)] * 248)
        self.length = np.bincount(name, step[d], n)
        z = self.base.ravel()[cells]
        top, low = np.full(n, -np.inf), np.full(n, np.inf)
        np.maximum.at(top, name, z); np.minimum.at(low, name, z)
        self.drop = top - low
        area = self.area.ravel()[cells]
        down = core._down(self.dir)[cells]
        after = np.where(down == cells, 0, self.reach.ravel()[down])
        last = np.flatnonzero(after != name + 1)                     # the cell where a reach hands over to the next
        self.next, self.drains, self.end = np.zeros(n, int), np.zeros(n), np.zeros(n, int)
        self.next[name[last]], self.drains[name[last]], self.end[name[last]] = after[last], area[last], cells[last]
        self.river = np.zeros(n, int)
        if rivers is not None:                                        # the line most of its cells lie on
            on = rivers.ravel()[cells]; ok = on > 0
            pair, count = np.unique(np.stack([name[ok], on[ok]]), axis=1, return_counts=True)
            order = np.argsort(count, kind='stable')
            self.river[pair[0][order]] = pair[1][order]

    def slope(self, least=1e-4):
        return np.maximum(self.drop / self.length, least)

    def lines(self):
        """Each reach as a list of cells, head to foot, and on to the first cell of the next reach."""
        flat, down = self.reach.ravel(), core._down(self.dir)
        cells = np.flatnonzero(flat)
        fed = np.zeros(flat.size, bool)
        same = flat[down[cells]] == flat[cells]
        fed[down[cells][same & (down[cells] != cells)]] = True
        for c in cells[~fed[cells]].tolist():
            r, path = flat[c], [c]
            while down[c] != c:
                c = int(down[c]); path.append(c)
                if flat[c] != r:
                    break
            yield int(r), path

    def rating(self, n=0.06, stages=STAGES, least=1e-4):
        """Synthetic rating curves (Zheng et al. 2018): one flow for every reach and stage.

        The catchment below a stage, divided by the reach's length, gives an average cross section;
        Manning's equation turns that into a flow.
        """
        tilt = core.terrain_slope(self.dem.array, *self.cell)
        wet, volume, bed = core.rating_volumes(self.hand, self.catch, tilt, self.n, stages, self.cell[0] * self.cell[1])
        length, n = self.length[:, None], np.broadcast_to(np.asarray(n, float), self.n)[:, None]
        area, around = volume / length, bed / length
        with np.errstate(divide='ignore', invalid='ignore'):
            radius = np.where(around > 0, area / around, 0)
        flow = area * radius ** (2 / 3) * np.sqrt(self.slope(least))[:, None] / n
        flow = np.maximum.accumulate(np.where(stages > 0, flow, 0), axis=1)
        return dict(stages=stages, wet=wet, volume=volume, bed=bed, area=area, radius=radius, flow=flow, n=n[:, 0])

    def write_rating(self, path, curves, ids=None):
        """The table under NOAA's own column names, so either kind of file works in the flood tool."""
        ids, s = self.river if ids is None else ids, self.slope()
        catch_area = np.bincount(self.catch.ravel(), minlength=self.n + 1)[1:] * self.cell[0] * self.cell[1] / 1e6
        with open(path, 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['HydroID', 'feature_id', 'NextDownID', 'LENGTHKM', 'AREASQKM', 'SLOPE', 'ManningN', 'stage', 'SurfaceArea (m2)',
                        'BedArea (m2)', 'Volume (m3)', 'WetArea (m2)', 'HydraulicRadius (m)', 'discharge_cms', 'LakeID'])
            for i in range(self.n):
                for k, h in enumerate(curves['stages']):
                    w.writerow([i + 1, ids[i], self.next[i], f'{self.length[i] / 1000:.4f}', f'{catch_area[i]:.4f}', f'{s[i]:.6g}', f"{curves['n'][i]:.4g}",
                                f'{h:.4f}', *(f'{curves[c][i, k]:.6g}' for c in ('wet', 'bed', 'volume', 'area', 'radius', 'flow')), -999])


class Rating:
    """Rating curves read back from a CSV: ours, or a NOAA hydroTable."""

    def __init__(self, path):
        with open(path, newline='', encoding='utf-8-sig') as f:
            rows = csv.reader(f); head = [h.strip() for h in next(rows, [])]
            lost = [k for k in ('HydroID', 'feature_id', 'stage', 'discharge_cms') if k not in head]
            if lost:
                raise ValueError(f'{os.path.basename(str(path))} has no column named {lost[0]}.')
            want = {k: head.index(k) for k in ('HydroID', 'feature_id', 'stage', 'discharge_cms')}
            small, lake = (head.index(k) if k in head else None for k in ('HydroID Int16', 'LakeID'))
            self.curve, self.feature, self.code, self.lake = {}, {}, {}, set()
            for r in rows:
                i = int(float(r[want['HydroID']]))
                if i not in self.curve:
                    self.curve[i] = ([], []); self.feature[i] = int(float(r[want['feature_id']] or 0))
                    self.code[i] = int(float(r[small])) if small is not None and r[small] else i
                    if lake is not None and r[lake] and float(r[lake]) > 0:
                        self.lake.add(i)
                q = r[want['discharge_cms']]
                self.curve[i][0].append(float(r[want['stage']])); self.curve[i][1].append(float(q) if q and q != '-999' else np.nan)
        self.curve = {i: (np.array(s), np.array(q)) for i, (s, q) in self.curve.items()}

    @classmethod
    def branches(cls, path):
        """{branch: Rating} from NOAA's table of a whole watershed (Parquet), which is far smaller than the CSVs."""
        from osgeo import gdal
        want = ('branch_id', 'HydroID', 'feature_id', 'stage', 'discharge_cms', 'LakeID')
        ds = gdal.OpenEx(str(path), gdal.OF_VECTOR); layer = ds.GetLayer(0); names = [f.GetName() for f in layer.schema]
        layer.SetIgnoredFields([n for n in names if n not in want]); lake = 'LakeID' in names
        try:
            parts = [{k: np.asarray(v) for k, v in b.items() if k in want} for b in layer.GetArrowStreamAsNumPy(options=['USE_MASKED_ARRAYS=NO'])]
            t = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
        except (ImportError, RuntimeError, AttributeError):                  # an older GDAL
            layer.ResetReading(); rows = [[f[k] for k in want if k in names] for f in layer]; t = dict(zip([k for k in want if k in names], map(np.array, zip(*rows))))
        branch, reach, feature = (t[k].astype(np.int64) for k in want[:3]); s, q = t['stage'].astype(float), t['discharge_cms'].astype(float)
        q = np.where(q == -999, np.nan, q); lakes = t['LakeID'].astype(float) > 0 if lake else np.zeros(s.size, bool)
        order = np.lexsort((s, reach, branch)); branch, reach, feature, s, q, lakes = (v[order] for v in (branch, reach, feature, s, q, lakes))
        cut = np.flatnonzero((np.diff(branch) != 0) | (np.diff(reach) != 0)) + 1; out = {}
        for a, b in zip(np.r_[0, cut], np.r_[cut, s.size]):
            r = out.get(int(branch[a]))
            if r is None:
                r = out[int(branch[a])] = cls.__new__(cls); r.curve, r.feature, r.code, r.lake = {}, {}, {}, set()
            i = int(reach[a]); r.curve[i] = s[a:b], q[a:b]; r.feature[i] = int(feature[a]); r.code[i] = i
            if lakes[a]:
                r.lake.add(i)
        return out

    def fit(self, highest):
        """NOAA's catchment rasters hold reach numbers without their first four digits. This table may not say so."""
        if self.curve and highest < min(self.code.values()) and min(self.code.values()) >= 10000:
            self.code = {i: i % 10000 for i in self.code}

    def stage(self, i, flow):
        s, q = self.curve[i]; ok = np.isfinite(q)
        return float(np.interp(flow, q[ok], s[ok])) if ok.any() and flow > 0 else 0.0

    def stages(self, flows=None, flow=None, lakes=False, by=None):
        """{reach number in the raster: stage}, from {id: flow} or one flow for every reach. Reaches without a flow stay dry.

        by: 'feature' or 'reach', which ID the flows use. The two are never mixed: both are large whole numbers, so
        a feature_id can equal some other reach's own number. Left out, features are used if any of them match.
        """
        if flows is not None and by is None:
            by = 'feature' if any(f in flows for f in self.feature.values() if f) else 'reach'
        out = {}
        for i in self.curve:
            q = flow if flows is None else flows.get(self.feature[i] if by == 'feature' else i)
            if q is not None and (lakes or i not in self.lake):
                out[self.code[i]] = self.stage(i, q)
        return out


def depth(height, catch, stage):
    """Water depth: the stage of each cell's reach, less the cell's height above it. NaN where dry."""
    top = int(max(catch.max(initial=0), max(stage, default=0)))
    table = np.zeros(top + 1, np.float32)
    for i, h in stage.items():
        table[i] = h
    d = table[np.maximum(catch, 0)] - height
    return np.where(d > 0, d, np.nan).astype(np.float32)


def find(folder):
    """The folder that holds "branches", wherever FIMserv or the person put it."""
    root = Path(folder)
    if root.name == 'branches':
        return root.parent
    if (root / 'branches').is_dir():
        return root
    return next((p.parent for p in sorted(root.glob('*/branches')) + sorted(root.glob('*/*/branches'))), root)


def _branches(root):
    """Every branch whose files are all here: (name, height file, catchment file, table file or None)."""
    whole = (root / 'hydrotable.parquet').exists()
    for b in sorted((p for p in (root / 'branches').glob('*') if p.is_dir()), key=lambda p: (p.name != '0', p.name)):
        rem, cat, table = (next(iter(sorted(b.glob(k))), None) for k in ('rem_zeroed_masked_*.tif', 'gw_catchments_reaches_filtered_addedAttributes_*.tif', 'hydroTable_*.csv'))
        yield b.name, rem, cat, table, bool(rem and cat and (table or whole))


def ratings(folder, say=lambda s: None):
    """{branch name: Rating} for a watershed folder, from the one small table if it is there and readable."""
    from osgeo import gdal
    root = find(folder); small = root / 'hydrotable.parquet'
    if small.exists() and gdal.GetDriverByName('Parquet'):
        return {str(k): v for k, v in Rating.branches(small).items()}
    out = {}
    for name, _, _, table, _ in _branches(root):
        if table:
            say(f'Reading the rating curves of branch {name}'); out[name] = Rating(table)
    return out


def features(tables):
    return {f for r in tables.values() for i, f in r.feature.items() if f > 0 and i not in r.lake}


BLOCK = 1024


def noaa_flood(folder, path, flows=None, level=None, tables=None, by='feature', least=0.03, say=lambda s: None, progress=lambda f: None, stop=lambda: False):
    """Flood depth from a watershed folder of NOAA's HAND data (what FIMserv downloads), written to a GeoTIFF.

    A watershed is cut into branches that overlap, so a cell can flood from more than one river: the deepest counts.
    Flows go by feature_id. Reach numbers (HydroID) start again in every branch, so they only make sense for one branch.
    least: water shallower than this (m) is left out, as NOAA's own program does; without it the edges of a flood are noise.
    level: the same depth of water in every river instead. Works block by block, so memory stays small however large the watershed is.
    """
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from osgeo import gdal
    tables = ratings(folder, say) if tables is None else tables; use, skipped, reaches, base = [], [], set(), None
    for name, rem, cat, _, whole in _branches(find(folder)):
        if not whole or name not in tables:
            skipped.append(name); continue
        h, c = gdal.Open(str(rem)), gdal.Open(str(cat)); t = h.GetGeoTransform()
        if (h.RasterXSize, h.RasterYSize) != (c.RasterXSize, c.RasterYSize):
            skipped.append(name); continue
        rating = tables[name]; rating.fit(c.GetRasterBand(1).ComputeRasterMinMax(False)[1])
        stage = rating.stages(flows, by=by) if level is None else {rating.code[i]: level for i in rating.curve if i not in rating.lake}
        if base is None:
            base = dict(shape=(h.RasterYSize, h.RasterXSize), t=t, wkt=h.GetProjection())
        elif not np.allclose((t[1], t[5]), (base['t'][1], base['t'][5])):
            skipped.append(name); continue
        reaches |= {(name, i) for i, s in stage.items() if s > 0}
        table = np.zeros(max(stage, default=0) + 1, np.float32)
        for i, s in stage.items():
            table[i] = s
        if table.any():
            b = h.GetRasterBand(1)
            use.append((str(rem), str(cat), int(np.floor((t[3] + t[5] / 2 - base['t'][3]) / base['t'][5])), int(np.floor((t[0] + t[1] / 2 - base['t'][0]) / base['t'][1])),
                        h.RasterYSize, h.RasterXSize, table, b.DataType == gdal.GDT_Int16, b.GetNoDataValue()))      # newer releases store millimeters
    if base is None:
        raise ValueError('No HAND branches were found in this folder. Choose the watershed folder, the one with "branches" inside.')
    if skipped:
        say(f'Skipped {len(skipped)} branches with missing or damaged files: {", ".join(skipped[:8])}')
    say(f'Mapping {len(reaches):,} river reaches with water'); kept = threading.local(); rows, cols = base['shape']

    def files(rem, cat):
        if not hasattr(kept, 'open'):
            kept.open = {}
        if rem not in kept.open:
            kept.open[rem] = gdal.Open(rem), gdal.Open(cat)
        return kept.open[rem]

    def block(at):
        r0, c0 = at; n, m = min(BLOCK, rows - r0), min(BLOCK, cols - c0); out = None
        for rem, cat, dr, dc, height, width, table, mm, nodata in use:
            a, b, c, d = max(r0, dr), min(r0 + n, dr + height), max(c0, dc), min(c0 + m, dc + width)
            if a >= b or c >= d or stop():
                continue
            h, k = files(rem, cat); code = k.ReadAsArray(c - dc, a - dr, d - c, b - a)
            top = np.where((code > 0) & (code < table.size), code, 0) if table.size > 1 else np.zeros(code.shape, int); top = table[top.astype(np.int64)]
            if not top.any():
                continue
            z = h.ReadAsArray(c - dc, a - dr, d - c, b - a); bad = z == nodata if nodata is not None else np.zeros(z.shape, bool)
            deep = (np.rint(top * 1000) - z) / np.float32(1000) if mm else top - z                 # whole millimeters, rounded as NOAA rounds them
            deep = deep.astype(np.float32); deep[bad | ~((deep > 0) & (deep >= least - 1e-6))] = np.nan
            if out is None:
                out = np.full((n, m), np.nan, np.float32)
            part = out[a - r0:b - r0, c - c0:d - c0]; np.fmax(part, deep, out=part)
        return at, out

    ds = raster.create(path, base['shape'], base['t'], base['wkt'], 'f', 'Flood depth (m)'); band = ds.GetRasterBand(1); band.Fill(-9999)
    cell = raster.Grid(np.empty((1, 1)), base['t'], base['wkt']).cell; wet, volume, deepest = 0, 0.0, 0.0
    places = [(r, c) for r in range(0, rows, BLOCK) for c in range(0, cols, BLOCK)]; workers = min(4, os.cpu_count() or 1)
    with ThreadPoolExecutor(workers) as pool:
        for k in range(0, len(places), workers * 2):                          # a few at a time, so finished blocks don't pile up
            if stop():
                raise Stopped()
            for (r, c), a in pool.map(block, places[k:k + workers * 2]):
                if a is not None:
                    ok = np.isfinite(a)
                    if ok.any():
                        wet += int(ok.sum()); volume += float(a[ok].sum(dtype=float)); deepest = max(deepest, float(a[ok].max()))
                        band.WriteArray(np.where(ok, a, np.float32(-9999)), c, r)
            progress(min(1, (k + workers * 2) / len(places)))
    raster.finish(ds, statistics=wet > 0); area = cell[0] * cell[1]
    return dict(path=str(path), branches=len(use), reaches=len(reaches), skipped=skipped, area_km2=wet * area / 1e6, volume_m3=volume * area, deepest_m=deepest, cells=wet)
