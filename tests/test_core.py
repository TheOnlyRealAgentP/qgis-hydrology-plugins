"""The Rust and numpy versions against each other, and both against terrain with a known answer."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hydro import core      # noqa: E402

rng = np.random.default_rng(7)


def rough(rows, cols, hollows=True):
    """Hilly ground with flats, hollows and a hole in the data."""
    y, x = np.mgrid[0:rows, 0:cols]
    z = 40 + 0.05 * y + 6 * np.sin(x / 9) + 4 * np.cos(y / 13) + rng.normal(0, 0.8 if hollows else 0, (rows, cols))
    z = np.round(z, 1 if hollows else 6).astype(np.float32)
    z[rows // 3:rows // 3 + 6, cols // 2:cols // 2 + 9] = 35          # a pond
    z[5:9, 5:12] = np.nan
    return z


def valley(rows=200, cols=101, cell=10.0, side=0.05, fall=0.002):
    """A straight V-shaped valley running south: every answer can be worked out by hand."""
    y, x = np.mgrid[0:rows, 0:cols]
    return (100 + abs(x - cols // 2) * cell * side - y * cell * fall).astype(np.float32), cell, side, fall


def test_same_answer():
    assert core.LIB, 'the Rust library was not found: run scripts/build.sh first'
    for shape in ((60, 80), (151, 97), (8, 8), (1, 30)):
        z = rough(*shape) if min(shape) > 20 else rng.normal(0, 3, shape).astype(np.float32)
        a, b = core.flow(z, 10, 12), core.flow(z, 10, 12, rust=False)
        np.testing.assert_array_equal(a[0], b[0]); np.testing.assert_array_equal(a[1], b[1])
        d = a[1]; acc = core.accumulate(d)
        np.testing.assert_array_equal(acc, core.accumulate(d, rust=False))
        for longest in (0, 7):
            r, n = core.reaches(d, acc > 40, longest); r2, n2 = core.reaches(d, acc > 40, longest, rust=False)
            assert n == n2; np.testing.assert_array_equal(r, r2)
        for p, q in zip(core.hand(z, d, r, 10, 12), core.hand(z, d, r, 10, 12, rust=False)):
            np.testing.assert_allclose(p, q, rtol=1e-5)


def test_water_always_gets_out():
    z = rough(120, 140); filled, d = core.flow(z, 10, 10); acc = core.accumulate(d)
    assert acc[d == core.OUT].sum() == np.isfinite(z).sum()           # every cell leaves the map exactly once
    assert (filled[np.isfinite(z)] >= z[np.isfinite(z)]).all()


def test_valley():
    z, cell, side, fall = valley(); rows, cols = z.shape
    _, d = core.flow(z, cell, cell); acc = core.accumulate(d)
    stream = np.zeros(z.shape, bool); stream[1:-1, cols // 2] = True
    reach, n = core.reaches(d, stream); assert n == 1
    h, base, catch, dist = core.hand(z, d, reach, cell, cell)
    row = rows // 2
    away = abs(np.arange(cols) - cols // 2)
    inner = slice(2, cols - 2)
    # the ground also falls downstream, so water meets the river a little lower: by fall / side of the way at most
    np.testing.assert_allclose(h[row][inner], (away * cell * side)[inner], atol=0.5 * cell * fall * away.max() + 0.02)
    stages = np.array([0.0, 0.5, 1.0, 1.5])
    wet, vol, bed = core.rating_volumes(h, catch, np.zeros_like(h), n, stages, cell * cell)
    length = (reach > 0).sum() * cell
    # a triangle: top width 2 h / side, area h * h / side
    np.testing.assert_allclose(vol[0, 1:] / length, stages[1:] ** 2 / side, rtol=0.12)


def test_travel():
    z, cell, side, fall = valley()
    _, d = core.flow(z, cell, cell)
    ways = core.travel(d, np.ones_like(z))
    assert ways[d == core.OUT].max() == 1 and ways[0, 50] == 200                 # one step for each cell of the valley floor
    for shape in ((40, 60), (97, 131)):
        z = rough(*shape); _, d = core.flow(z, 10, 10); cost = rng.uniform(0.5, 9, shape).astype(np.float32)
        a, b = core.travel(d, cost), core.travel(d, cost, rust=False)
        np.testing.assert_allclose(a, b, rtol=1e-5); np.testing.assert_array_equal(np.isnan(a), np.isnan(z))


def test_bridge_is_carved():
    z, cell, _, _ = valley(); z[100, :] += 3                          # a road bank across the valley
    stream = np.zeros(z.shape, bool); stream[1:-1, 50] = True
    _, d = core.flow(core.burn(z, stream), cell, cell)
    reach, _ = core.reaches(d, stream); h, base, _, _ = core.hand(z, d, reach, cell, cell)
    assert (np.diff(base[1:-1, 50]) <= 0).all() and h[100, 50] > 2.5


def test_channel_and_idw():
    t = np.linspace(0, 3, 60); lx, ly = 100 * t, 40 * np.sin(t * 2)
    px, py = rng.uniform(-20, 320, 500), rng.uniform(-60, 60, 500)
    for a, b in zip(core.channel_coords(px, py, lx, ly), core.channel_coords(px, py, lx, ly, rust=False)):
        np.testing.assert_allclose(a, b, atol=1e-8)
    s, n = core.channel_coords([50.0], [7.0], [0.0, 100.0], [0.0, 0.0]); assert (s[0], n[0]) == (50, 7)
    z = px * 0.1 + py; qx, qy = rng.uniform(-60, 360, 800), rng.uniform(-90, 90, 800)
    np.testing.assert_allclose(core.idw(px, py, z, qx, qy), core.idw(px, py, z, qx, qy, rust=False), rtol=1e-9)
    np.testing.assert_allclose(core.idw(px, py, z, px, py), z)


if __name__ == '__main__':
    for name, f in list(globals().items()):
        if name.startswith('test_'):
            f(); print('ok', name)
