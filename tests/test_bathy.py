"""Beds and sections with answers that can be worked out by hand."""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hydro.raster import Grid                     # noqa: E402
from plugins.bathymetry import model              # noqa: E402

rng = np.random.default_rng(3)


def test_sections():
    s, z = [0, 10, 20, 30], [5, 0, 0, 5]                              # a trapezoid: bottom 10, sides 2 across to 1 up
    a, p, t = model.wetted(s, z, 3)
    assert math.isclose(a, 10 * 3 + 2 * 3 * 3) and math.isclose(t, 22) and math.isclose(p, 10 + 2 * math.hypot(6, 3))
    q = model.manning(a, p, 0.001, 0.03)
    assert math.isclose(q, 1 / 0.03 * a * (a / p) ** (2 / 3) * math.sqrt(0.001))
    assert model.wetted(s, z, -1) == (0, 0, 0)
    assert math.isclose(model.wetted([0, 1, 2, 3, 4], [1, 0, 1, 0, 1], 0.5)[0], 0.5)     # two low spots
    assert math.isclose(model.wetted([0, 1, 2], [0, np.nan, 0], 1)[0], 0)


def test_storage():
    y, x = np.mgrid[0:200, 0:200]; r = np.hypot(x - 99.5, y - 99.5) * 0.5; z = (r / 5).astype(np.float32)      # a cone, 5 across to 1 up
    h = np.array([1.0, 4.0, 8.0]); a, v = model.storage(z, 0.25, h)
    np.testing.assert_allclose(a, math.pi * (5 * h) ** 2, rtol=0.02); np.testing.assert_allclose(v, a * h / 3, rtol=0.02)


def test_change():
    a = np.zeros((10, 10), np.float32); b = a.copy(); b[:5] += 0.5; b[5:7] -= 0.2; b[7] += 0.05
    d, t = model.change(a, b, 4.0, 0.1)
    assert math.isclose(t['gained'], 50 * 0.5 * 4) and math.isclose(t['lost'], 20 * 0.2 * 4, rel_tol=1e-6) and d[7].any() == False      # noqa: E712
    assert math.isclose(model.survey_error(0.1, 0.1), 1.96 * math.hypot(0.1, 0.1))


def bend():
    """A river that turns back on itself: the two arms are 60 m apart, one deep and one shallow."""
    t = np.linspace(0, math.pi, 200); lx = np.r_[np.linspace(0, 500, 200)[:-1], 500 + 50 * np.sin(t), np.linspace(500, 0, 200)[1:]]
    ly = np.r_[np.zeros(199), 50 - 50 * np.cos(t), np.full(199, 100.0)]
    return lx, ly


def test_bed_follows_the_river():
    from hydro import core
    lx, ly = bend(); grid = Grid(np.zeros((90, 300), np.float32), (-20, 2, 0, 140, 0, -2), '')
    r, c = np.mgrid[0:90, 0:300]; x, y = grid.xy(r.ravel(), c.ravel()); s, n = core.channel_coords(x, y, lx, ly)
    truth = (100 - 0.02 * s - 3 * (1 - (n / 20) ** 2)).reshape(90, 300); wet = (np.abs(n) < 20).reshape(90, 300)
    k = rng.choice(np.flatnonzero(wet), 350, replace=False); pts = x[k], y[k], truth.ravel()[k] + rng.normal(0, 0.03, k.size)
    err = lambda line: float(np.sqrt(np.nanmean((model.bed(pts, line, wet, grid)[wet] - truth[wet]) ** 2)))          # noqa: E731
    with_line, without = err((lx, ly)), err(None)
    assert with_line < 0.45 and with_line < 0.8 * without, (with_line, without)
    rmse, bias, count = model.leave_out(pts, (lx, ly)); assert count == 35 and rmse < 0.8


def test_banks_have_no_step():
    grid = Grid(np.full((40, 40), 10.0, np.float32), (0, 1, 0, 40, 0, -1), ''); wet = np.zeros((40, 40), bool); wet[:, 15:25] = True
    x, y = np.full(8, 20.0), np.linspace(1, 39, 8)
    z = model.bed((x, y, np.full(8, 5.0)), ([20, 20], [0, 40]), wet, grid, ground=grid)
    assert (z[5:35, 15] > z[5:35, 19]).all() and np.nanmin(z) >= 5 and np.nanmax(z) <= 10


def test_carve():
    y, x = np.mgrid[0:300, 0:201]; z = (200 + np.abs(x - 100) * 0.5 - y * 0.02).astype(np.float32)
    out, cut, km2 = model.carve(z, (10, 10), 1.0, 'Interior Plains')
    row = 250; a = km2[row, 100]; w, d = model.bankfull(a, 'Interior Plains')
    assert w < 10 and math.isclose(cut[row, 100], d * w / 10, rel_tol=1e-3) and np.isnan(cut[row, 120])        # narrower than a cell: same section area
    out, cut, km2 = model.carve(z, (10, 10), 1.0, 'Interior Plains', scale=(10, 1)); w *= 10
    across = np.nansum(cut[row]) * 10; assert math.isclose(across, 2 / 3 * w * d, rel_tol=0.12), (across, 2 / 3 * w * d)
    assert np.nanmax(z - out) <= np.nanmax(cut) + 1e-4


def test_bankfull():
    w, d = model.bankfull(100.0); assert math.isclose(w, 2.70 * 100 ** 0.352) and math.isclose(d, 0.30 * 100 ** 0.213)
    assert model.shape(0) == 1 and model.shape(1) == 0 and model.shape(0.75, 'Trapezoid', 0.5) == 0.5 and model.shape(0.99, 'Rectangle') == 1


if __name__ == '__main__':
    for name, f in list(globals().items()):
        if name.startswith('test_'):
            f(); print('ok', name)
