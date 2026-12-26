"""The algorithms. Each one runs in the Rust library when there is one for this device, and in numpy otherwise.

Rasters are 2-D arrays, elevations float32 with NaN for "no data". Flow directions are 0..7 clockwise from
east; OUT leaves the map, NONE has no data. Both versions give the same answer: see tests/test_core.py.
"""
import ctypes
import heapq
import math
import os
import platform
import sys
from collections import deque

import numpy as np

STEP = ((0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1))      # row, column
OUT, NONE = 255, 254


def _load():
    if os.environ.get('HYDRO_NO_RUST'):
        return None
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'bin')
    machine = {'amd64': 'x86_64', 'arm64': 'aarch64'}.get(platform.machine().lower(), platform.machine().lower())
    system = 'android' if hasattr(sys, 'getandroidapilevel') or sys.platform == 'android' else platform.system().lower()
    name = {'windows': 'hydrocore.dll', 'darwin': 'libhydrocore.dylib'}.get(system, 'libhydrocore.so')
    kinds = ['android-aarch64'] if system == 'android' else [f'{system}-{m}' for m in sorted(('x86_64', 'aarch64'), key=lambda m: m != machine)]      # an emulated QGIS needs the other one
    for path in (*(os.path.join(here, k, name) for k in kinds), name):        # beside this file, or inside the app
        try:
            lib = ctypes.CDLL(path)
            if lib.hc_version() == 1:
                lib.hc_reaches.restype = ctypes.c_int32
                return lib
        except (OSError, AttributeError):
            pass
    return None


LIB = _load()


def _call(name, *args):
    """Arrays go as pointers, floats as double, whole numbers as 64-bit."""
    out = [a.ctypes.data_as(ctypes.c_void_p) if isinstance(a, np.ndarray)
           else ctypes.c_double(a) if isinstance(a, float) else ctypes.c_int64(a) for a in args]
    return getattr(LIB, name)(*out)


def _arr(a, kind):
    return np.ascontiguousarray(a, dtype=kind)


def _length(d, dx, dy):
    return dx if d in (0, 4) else dy if d in (2, 6) else math.hypot(dx, dy)


def _shift(a, d, fill):
    """The neighbor's value in direction d, for every cell."""
    r, c = STEP[d]
    out = np.full_like(a, fill)
    rows, cols = a.shape
    out[max(0, -r):rows - max(0, r), max(0, -c):cols - max(0, c)] = a[max(0, r):rows + min(0, r), max(0, c):cols + min(0, c)]
    return out


def _down(direction):
    """Flat index of the cell each cell drains to; itself where it drains nowhere."""
    rows, cols = direction.shape
    here = np.arange(rows * cols).reshape(rows, cols)
    step = np.array([r * cols + c for r, c in STEP] + [0] * 248)
    return (here + step[direction]).ravel()


def flow(dem, dx, dy, rust=True):
    """Fill the hollows and give every cell a way out. Returns the filled terrain and the flow directions.

    Priority-Flood (Barnes et al. 2014): water starts at the edge of the data and rises inward, always from
    the lowest open cell. Each cell drains to its steepest neighbor, or on flat ground back the way the water came.
    """
    dem = _arr(dem, np.float32)
    rows, cols = dem.shape
    if LIB and rust:
        filled, direction = np.empty_like(dem), np.empty(dem.shape, np.uint8)
        _call('hc_flow', dem, rows, cols, float(dx), float(dy), filled, direction)
        return filled, direction
    empty = np.isnan(dem)
    rim = np.zeros(dem.shape, bool)
    for d in range(8):
        rim |= _shift(empty, d, True)
    rim &= ~empty
    direction = np.where(rim, OUT, NONE).astype(np.uint8).ravel()
    z, w = dem.ravel().tolist(), dem.copy().ravel()
    level, seen = z[:], (empty | rim).ravel().tolist()
    todo = [(z[c], n, c) for n, c in enumerate(np.flatnonzero(rim.ravel()).tolist())]
    heapq.heapify(todo)
    n, pit = len(todo), deque()
    while pit or todo:
        c = pit.popleft() if pit else heapq.heappop(todo)[2]
        r, k = divmod(c, cols)
        for d, (a, b) in enumerate(STEP):
            if not (0 <= r + a < rows and 0 <= k + b < cols):
                continue
            m = c + a * cols + b
            if seen[m]:
                continue
            seen[m] = True
            direction[m] = (d + 4) % 8
            if z[m] <= level[c]:
                level[m] = level[c]
                pit.append(m)
            else:
                heapq.heappush(todo, (z[m], n, m))
                n += 1
    w[:] = level
    filled, direction = w.reshape(dem.shape), direction.reshape(dem.shape)
    best = np.zeros(dem.shape)
    for d in range(8):
        slope = (filled.astype(float) - _shift(filled, d, np.nan)) / _length(d, dx, dy)
        better = slope > best
        best[better] = slope[better]
        direction[better & ~empty] = d
    return filled, direction


def burn(dem, stream, depth=20.0):
    """Terrain with known rivers cut into it, so water follows them. Only for flow directions, never for heights."""
    return np.where(stream, dem - np.float32(depth), dem).astype(np.float32)


def _waves(direction):
    """Groups of cells, upstream before downstream."""
    down, there = _down(direction), direction.ravel()
    here = np.arange(down.size)
    above = np.bincount(down[there < 8], minlength=down.size)
    wave = here[(there != NONE) & (above == 0)]
    while wave.size:
        yield wave, down
        wave = wave[there[wave] < 8]
        np.subtract.at(above, down[wave], 1)
        wave = np.unique(down[wave])
        wave = wave[above[wave] == 0]


def accumulate(direction, rust=True):
    """How many cells drain through each cell, itself included."""
    direction = _arr(direction, np.uint8)
    if LIB and rust:
        out = np.empty(direction.shape, np.uint32)
        _call('hc_accumulate', direction, *direction.shape, out)
        return out
    total = (direction != NONE).ravel().astype(np.uint32)
    for wave, down in _waves(direction):
        moving = wave[down[wave] != wave]
        np.add.at(total, down[moving], total[moving])
    return total.reshape(direction.shape)


def reaches(direction, stream, longest=0, rust=True):
    """Number the stream reaches 1..n. A reach starts at a spring, at a junction, or after `longest` cells."""
    direction, stream = _arr(direction, np.uint8), _arr(stream, np.uint8)
    if LIB and rust:
        out = np.empty(direction.shape, np.int32)
        n = _call('hc_reaches', direction, *direction.shape, stream, int(longest), out)
        return out, n
    down, there = _down(direction), direction.ravel()
    on = (stream.ravel() != 0) & (there != NONE)
    todo = np.flatnonzero(on)
    while todo.size:                                      # a stream never stops halfway
        todo = np.unique(down[todo])
        todo = todo[~on[todo]]
        on[todo] = True
    cells = np.flatnonzero(on)
    moving = cells[there[cells] < 8]
    above = np.bincount(down[moving], minlength=down.size)
    out, heads, count = np.zeros(down.size, np.int32), [], []
    for head in cells[above[cells] != 1].tolist():
        c, name = head, 0
        while True:
            if not name or (longest > 0 and count[name - 1] >= longest):
                heads.append(c); count.append(0); name = len(heads)
            out[c] = name; count[name - 1] += 1
            if there[c] >= 8 or above[down[c]] != 1:
                break
            c = down[c]
    rank = np.argsort(np.array(heads, int), kind='stable')
    name = np.zeros(len(heads) + 1, np.int32); name[rank + 1] = np.arange(1, len(heads) + 1)
    return name[out].reshape(direction.shape), len(heads)


def hand(dem, direction, reach, dx, dy, rust=True):
    """Height above the nearest drainage.

    Returns hand, the elevation of the stream cell each cell drains to, that stream cell's reach, and the
    distance down to it. The stream's profile is first carved so it never rises downstream, which takes out
    bridge decks and culverts.
    """
    dem, direction, reach = _arr(dem, np.float32), _arr(direction, np.uint8), _arr(reach, np.int32)
    if LIB and rust:
        out, base, dist = (np.empty_like(dem) for _ in range(3))
        catch = np.empty_like(reach)
        _call('hc_hand', dem, direction, reach, *dem.shape, float(dx), float(dy), out, base, catch, dist)
        return out, base, catch, dist
    z, on, there = dem.ravel().copy(), reach.ravel() > 0, direction.ravel()
    for wave, down in _waves(direction):
        wave = wave[on[wave]]
        np.minimum.at(z, down[wave], z[wave])
    down = _down(direction)
    step = np.array([_length(d, dx, dy) for d in range(8)] + [0.0] * 248)
    away = np.where(on, 0.0, step[there])
    to = np.where(on, np.arange(down.size), down)
    while True:                                           # each pass doubles how far every cell can see
        after = to[to]
        if np.array_equal(after, to):
            break
        away = away + away[to]
        to = after
    ok = on[to]
    base = np.where(ok, z[to], np.nan).astype(np.float32).reshape(dem.shape)
    catch = np.where(ok, reach.ravel()[to], 0).astype(np.int32).reshape(dem.shape)
    dist = np.where(ok, away, np.nan).astype(np.float32).reshape(dem.shape)
    return np.maximum(dem - base, 0), base, catch, dist


def travel(direction, cost, rust=True):
    """What the way from each cell to its outlet adds up to, for example seconds of travel. `cost` is each cell's own part."""
    direction, cost = _arr(direction, np.uint8), _arr(cost, np.float32)
    if LIB and rust and hasattr(LIB, 'hc_travel'):
        out = np.empty_like(cost)
        _call('hc_travel', direction, cost, *direction.shape, out)
        return out
    out = np.where(direction.ravel() != NONE, cost.ravel(), np.nan).astype(np.float32)
    for wave, down in reversed(list(_waves(direction))):
        moving = wave[down[wave] != wave]
        out[moving] += out[down[moving]]
    return out.reshape(cost.shape)


def channel_coords(px, py, lx, ly, rust=True):
    """Where each point lies along a river: how far along the center line, and how far to its left."""
    px, py, lx, ly = (_arr(a, float) for a in (px, py, lx, ly))
    along, across = np.zeros(px.size), np.zeros(px.size)
    if LIB and rust:
        _call('hc_channel_coords', px, py, px.size, lx, ly, lx.size, along, across)
        return along, across
    vx, vy = np.diff(lx), np.diff(ly)
    size = np.hypot(vx, vy)
    start = np.concatenate([[0], np.cumsum(size)])[:-1]
    keep = size > 0
    vx, vy, size, start, ax, ay = vx[keep], vy[keep], size[keep], start[keep], lx[:-1][keep], ly[:-1][keep]
    for i in range(0, px.size, 4096):
        p, q = px[i:i + 4096, None], py[i:i + 4096, None]
        f = np.clip(((p - ax) * vx + (q - ay) * vy) / size ** 2, 0, 1)
        ex, ey = p - ax - f * vx, q - ay - f * vy
        d2 = ex ** 2 + ey ** 2
        best = d2.argmin(1); r = np.arange(best.size)
        along[i:i + 4096] = start[best] + f[r, best] * size[best]
        left = vx[best] * ey[r, best] - vy[best] * ex[r, best] >= 0
        across[i:i + 4096] = np.where(left, 1, -1) * np.sqrt(d2[r, best])
    return along, across


def idw(px, py, pz, qx, qy, k=12, power=2.0, rust=True):
    """Inverse distance weighting from the k nearest points."""
    px, py, pz, qx, qy = (_arr(a, float) for a in (px, py, pz, qx, qy))
    out, k = np.empty(qx.size), min(max(int(k), 1), px.size)
    if LIB and rust:
        _call('hc_idw', px, py, pz, px.size, qx, qy, qx.size, k, float(power), out)
        return out
    chunk = max(1, 4_000_000 // px.size)
    for i in range(0, qx.size, chunk):
        d = (px - qx[i:i + chunk, None]) ** 2 + (py - qy[i:i + chunk, None]) ** 2
        near = np.argpartition(d, k - 1, axis=1)[:, :k] if k < px.size else np.broadcast_to(np.arange(px.size), d.shape)
        dist = np.take_along_axis(d, near, 1)
        w = np.maximum(dist, 1e-12) ** (-power / 2)
        out[i:i + chunk] = np.where(dist.min(1) < 1e-12, pz[near[np.arange(len(near)), dist.argmin(1)]], (w * pz[near]).sum(1) / w.sum(1))
    return out


# --- numpy is fast enough for these, so there is only one version -------------------------------------------

def rating_volumes(height, catch, slope, n, stages, cell_area):
    """For each reach and stage: wet area, volume and bed area of its catchment (Zheng et al. 2018)."""
    ok = (catch > 0) & np.isfinite(height) & (height < stages[-1])
    c, h = catch[ok].astype(np.int64) - 1, height[ok].astype(float)
    first = np.searchsorted(stages, h, side='right')      # the first stage that reaches above this cell
    at = c * len(stages) + first
    bed = np.sqrt(1 + np.where(np.isfinite(slope[ok]), slope[ok], 0.0).astype(float) ** 2)

    def upto(weights=None):
        return np.bincount(at, weights, n * len(stages)).reshape(n, -1).cumsum(1) * cell_area
    wet = upto()
    return wet, stages * wet - upto(h), upto(bed)


def terrain_slope(dem, dx, dy):
    """Rise over run by Horn's method."""
    n = [np.where(np.isnan(s), dem, s) for s in (_shift(dem.astype(np.float32), d, np.nan) for d in range(8))]
    e, se, s, sw, w, nw, no, ne = n
    gx = ((ne + 2 * e + se) - (nw + 2 * w + sw)) / (8 * dx)
    gy = ((sw + 2 * s + se) - (nw + 2 * no + ne)) / (8 * dy)
    return np.hypot(gx, gy)
