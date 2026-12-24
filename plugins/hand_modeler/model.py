"""Terrain to HAND to flood depth, in plain numpy. Nothing here needs QGIS, so the tests can run it anywhere."""
import csv
import os
from pathlib import Path

import numpy as np

from .hydro import core, raster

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
            rows = csv.reader(f); head = [h.strip() for h in next(rows)]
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


def noaa_depth(folder, flows, say=lambda s: None, stop=lambda: False, by='feature'):
    """Flood depth from a watershed folder of NOAA's HAND data (what FIMserv downloads).

    A watershed is cut into branches that overlap, so a cell can flood from more than one river: the deepest counts.
    Flows go by feature_id. Reach numbers (HydroID) start again in every branch, so they only make sense for one branch.
    """
    from osgeo import gdal
    root = Path(folder)
    root = next(iter(sorted(root.glob('**/branches'))), root / 'branches')
    branches = sorted((p for p in root.glob('*') if p.is_dir()), key=lambda p: (p.name != '0', p.name))
    out, used = None, 0
    for k, b in enumerate(branches):
        rem, cat = next(b.glob('rem_zeroed_masked_*.tif'), None), next(b.glob('gw_catchments_reaches_filtered_addedAttributes_*.tif'), None)
        table = next(b.glob('hydroTable_*.csv'), None)
        if not (rem and cat and table):
            say(f'Branch {b.name}: files missing, skipped'); continue
        stage = Rating(table).stages(flows, by=by)
        say(f'Branch {b.name}: {len(stage)} reaches have a flow ({k + 1} of {len(branches)})')
        height, catch = raster.read(rem), raster.read(cat, whole=True)
        source = gdal.Open(str(rem))
        if source.GetRasterBand(1).DataType == gdal.GDT_Int16:
            height.array /= 1000                                      # newer releases store millimeters
        d = height.like(depth(height.array, catch.array, stage))
        if out is None:
            out = d
        else:
            r, c = out.rowcol(*(v + s for v, s in zip((d.transform[0], d.transform[3]), (d.transform[1] / 2, d.transform[5] / 2))))
            r0, c0 = max(r, 0), max(c, 0)
            r1, c1 = min(r + d.shape[0], out.shape[0]), min(c + d.shape[1], out.shape[1])
            if r1 > r0 and c1 > c0:
                part = out.array[r0:r1, c0:c1]
                np.fmax(part, d.array[r0 - r:r1 - r, c0 - c:c1 - c], out=part)
        used += 1
        if stop(): break
    if out is None:
        raise ValueError('No HAND branches were found in this folder.')
    return out, used
