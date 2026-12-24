"""River and lake beds: the arithmetic, with no QGIS in it."""
import math

import numpy as np

from .hydro import core

# Bankfull width and depth in meters from drainage area in km2: width = a * A ** b, depth = c * A ** d.
# Bieger, Rathjens, Allen and Arnold (2015), Journal of the American Water Resources Association 51(3), doi 10.1111/jawr.12282.
BANKFULL = {
    'Contiguous United States': (2.70, 0.352, 0.30, 0.213),
    'Laurentian Upland': (4.15, 0.308, 0.31, 0.202),
    'Atlantic Plain': (2.22, 0.363, 0.24, 0.323),
    'Appalachian Highlands': (3.12, 0.415, 0.26, 0.287),
    'Interior Plains': (2.56, 0.351, 0.38, 0.191),
    'Interior Highlands': (23.23, 0.121, 0.27, 0.267),
    'Rocky Mountain System': (1.24, 0.435, 0.23, 0.225),
    'Intermontane Plateau': (1.11, 0.415, 0.07, 0.329),
    'Pacific Mountain System': (2.76, 0.399, 0.23, 0.294),
}
SHAPES = ('Parabola', 'Trapezoid', 'Rectangle')


def bankfull(area_km2, region='Contiguous United States'):
    a, b, c, d = BANKFULL[region]
    return a * np.power(area_km2, b), c * np.power(area_km2, d)


def shape(x, kind='Parabola', bottom=0.5):
    """How deep the bed is, 0 at the bank to 1 at the middle, for x from 0 (middle) to 1 (bank)."""
    x = np.abs(x)
    if kind == 'Rectangle':
        return np.where(x <= 1, 1.0, 0.0)
    if kind == 'Trapezoid':
        return np.clip((1 - x) / (1 - bottom), 0, 1)
    return np.clip(1 - x * x, 0, None)


def bed(soundings, line, wet, grid, stretch=5.0, near=12, power=2.0, ground=None, say=lambda s: None):
    """The bed under every wet cell, from scattered soundings.

    A river is long and thin, so plain interpolation joins points across a bend that no water crosses. Here every
    point is first placed along the center line and across from it, and distances along the river are divided by
    `stretch`: a sounding 50 m upstream says as much as one 10 m to the side. ground: a terrain Grid; its height
    where the water meets the land is used as extra points, so the bed reaches the banks without a step.
    """
    x, y, z = (np.asarray(v, float) for v in soundings)
    rows, cols = np.nonzero(wet)
    if not rows.size:
        raise ValueError('The water outline does not cover any cell of this grid.')
    if ground is not None:
        dry = ~wet & np.isfinite(ground.array); edge = np.zeros(wet.shape, bool)
        for r, c in core.STEP[::2]:                                      # dry cells that touch the water
            edge |= dry & np.roll(np.roll(wet, r, 0), c, 1)
        edge[[0, -1]] = False; edge[:, [0, -1]] = False
        er, ec = np.nonzero(edge); ex, ey = grid.xy(er, ec)
        x, y, z = np.r_[x, ex], np.r_[y, ey], np.r_[z, ground.array[er, ec]]
        say(f'{er.size} points added along the banks')
    qx, qy = grid.xy(rows, cols)
    if line is not None:
        lx, ly = (np.asarray(v, float) for v in line)
        (px, py), (qx, qy) = core.channel_coords(x, y, lx, ly), core.channel_coords(qx, qy, lx, ly)
        px, qx = px / stretch, qx / stretch
    else:
        px, py = x, y
    out = np.full(wet.shape, np.nan, np.float32)
    out[rows, cols] = core.idw(px, py, z, qx, qy, near, power)
    return out


def leave_out(soundings, line, stretch=5.0, near=12, power=2.0, every=10):
    """How far off the bed is where it was measured: every tenth sounding is left out and predicted from the rest."""
    x, y, z = (np.asarray(v, float) for v in soundings)
    if x.size < 2 * every:
        return None
    test = np.arange(x.size) % every == 0
    if line is not None:
        x, y = core.channel_coords(x, y, *line); x = x / stretch
    d = core.idw(x[~test], y[~test], z[~test], x[test], y[test], near, power) - z[test]
    return math.sqrt(float(np.mean(d * d))), float(np.mean(d)), int(test.sum())


def carve(dem, cell, least_km2=1.0, region='Contiguous United States', kind='Parabola', rivers=None, scale=(1.0, 1.0), say=lambda s: None):
    """Cut an estimated channel into terrain that only shows the water surface. Returns bed, depth cut and drainage area.

    Every cell takes the size of the stream cell nearest to it along the flow, so the channel widens at each confluence.
    """
    dx, dy = cell
    _, direction = core.flow(core.burn(dem, rivers) if rivers is not None else dem, dx, dy)
    km2 = core.accumulate(direction) * dx * dy / 1e6
    stream = (rivers & np.isfinite(dem)) if rivers is not None else km2 >= least_km2
    if not stream.any():
        raise ValueError('No stream here drains that much land. Use a smaller area.')
    r, c = np.nonzero(stream); area = np.maximum(km2[r, c], least_km2 if rivers is None else 1e-3)
    width, deep = bankfull(area, region); width, deep = width * scale[0], deep * scale[1]
    say(f'Channel width {width.min():.1f} to {width.max():.1f} m, depth {deep.min():.2f} to {deep.max():.2f} m')
    cut = np.zeros(dem.shape, np.float32); reach = int(math.ceil(width.max() / 2 / min(dx, dy)))
    order = np.argsort(width)
    for i in range(-reach, reach + 1):                                       # stamp every stream cell's section around it
        for j in range(-reach, reach + 1):
            away = math.hypot(i * dy, j * dx); k = order[width[order] / 2 >= away]
            if away and not k.size:
                continue
            k = k if away else order                                         # a channel narrower than a cell still gets its middle
            a, b = r[k] + i, c[k] + j; ok = (a >= 0) & (b >= 0) & (a < dem.shape[0]) & (b < dem.shape[1]); k, a, b = k[ok], a[ok], b[ok]
            full = np.minimum(width[k] / min(dx, dy), 1.0)                     # spread a narrow channel over its cell, keeping its area
            np.maximum.at(cut, (a, b), (deep[k] * shape(2 * away / width[k], kind) * full).astype(np.float32))
    out = np.where(np.isfinite(dem), dem - cut, np.nan).astype(np.float32)
    return out, np.where(cut > 0, cut, np.nan).astype(np.float32), km2


def storage(z, cell_area, levels):
    """Water area and volume at each level, exact for the raster: sorted once, so any number of levels is quick."""
    v = np.sort(z[np.isfinite(z)].astype(float)); total = np.concatenate([[0], np.cumsum(v)])
    n = np.searchsorted(v, levels, side='left')
    return n * cell_area, (np.asarray(levels) * n - total[n]) * cell_area


def change(before, after, cell_area, sure=0.0):
    """After less before. Changes smaller than `sure` (the survey error) count as none."""
    d = after - before; d = np.where(np.abs(d) < sure, 0, d).astype(np.float32); ok = d[np.isfinite(d)].astype(float)
    return d, {'gained': ok[ok > 0].sum() * cell_area, 'lost': -ok[ok < 0].sum() * cell_area, 'net': ok.sum() * cell_area,
               'area': ok.size * cell_area, 'mean': ok.mean() if ok.size else 0.0}


def survey_error(first, second, sigmas=1.96):
    """The smallest change two surveys can tell from their own errors (95% sure)."""
    return sigmas * math.hypot(first, second)


def wetted(station, z, level):
    """Area, wetted perimeter and top width of a section filled to a level. All water below the level counts, in every low spot."""
    s, z = np.asarray(station, float), np.asarray(z, float); d = level - z; a, b = d[:-1], d[1:]; w = np.diff(s)
    ok = np.isfinite(a) & np.isfinite(b); a, b, w = a[ok], b[ok], w[ok]
    both, one = (a > 0) & (b > 0), (a > 0) != (b > 0)
    part = np.where(one, np.maximum(a, b) / np.maximum(np.abs(a - b), 1e-12), 0) * w; high = np.maximum(a, b)
    return (((a + b) / 2 * w)[both].sum() + (high * part / 2)[one].sum(),
            np.hypot(w, a - b)[both].sum() + np.hypot(part, high)[one].sum(), w[both].sum() + part[one].sum())


def manning(area, perimeter, slope, n):
    """Uniform flow in m3/s."""
    return 0.0 if perimeter <= 0 else area * (area / perimeter) ** (2 / 3) * math.sqrt(slope) / n
