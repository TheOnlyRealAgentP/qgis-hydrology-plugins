"""Turns the downloads of get_retro.sh into the layers for the futuristic and retro posters. Needs only numpy and GDAL.

Usage: prepare_retro.py [mars city canyon wasatch saltlake game]      (nothing: all of them)
"""
import json
import math
import sys

import numpy as np
from osgeo import gdal, ogr, osr

import prepare_posters as pp
from prepare_posters import DATA, Pack, dot, path_, project, srs

IN = DATA / 'retro'; OUT = DATA / 'posters'
S, R_, I = ogr.OFTString, ogr.OFTReal, ogr.OFTInteger


def raster(name, a, t, crs, nodata=None):
    pp.raster(OUT / name, a, t, crs, nodata)


def mix(a, b, k):
    a, b = (tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) for c in (a, b)); return '#%02x%02x%02x' % tuple(round(p + (q - p) * k) for p, q in zip(a, b))


def ramp(stops, v):
    v = min(max(v, stops[0][0]), stops[-1][0])
    for (a, p), (b, q) in zip(stops, stops[1:]):
        if v <= b:
            return mix(p, q, (v - a) / (b - a))


def grid_of(path):
    d = gdal.Open(str(path)); a = d.ReadAsArray().astype(np.float32); a[a < -9000] = np.nan; return a, d.GetGeoTransform()


def pick(a, col, row):
    """Values between the cells (bilinear). Outside: nan."""
    h, w = a.shape; ok = (col >= 0) & (row >= 0) & (col <= w - 1.001) & (row <= h - 1.001); c, r = np.where(ok, col, 0), np.where(ok, row, 0); i, j = c.astype(int), r.astype(int); f, g = c - i, r - j
    v = a[j, i] * (1 - f) * (1 - g) + a[j, i + 1] * f * (1 - g) + a[j + 1, i] * (1 - f) * g + a[j + 1, i + 1] * f * g; return np.where(ok, v, np.nan)


def soften(a, n=1):
    for _ in range(n):
        p = np.pad(a, 1, 'edge'); a = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] + 4 * p[1:-1, 1:-1]) / 8
    return a


# --- PS-7: Mars, as if the sea were back ------------------------------------------------------------------------------
MARS_R, MARS_LAT, MARS_LON, SEA = 3396190.0, 14.0, -72.0, -2000.0
MARS = f'+proj=ortho +lat_0={MARS_LAT:g} +lon_0={MARS_LON:g} +x_0=0 +y_0=0 +R={MARS_R:.0f} +units=m +no_defs'


def on_mars(lon, lat):
    """East longitude and latitude to the flat picture of the globe. The third value is above zero on the near side."""
    a, b, c = np.radians(lat), np.radians(np.asarray(lon) - MARS_LON), math.radians(MARS_LAT)
    return MARS_R * np.cos(a) * np.sin(b), MARS_R * (math.cos(c) * np.sin(a) - math.sin(c) * np.cos(a) * np.cos(b)), math.sin(c) * np.sin(a) + math.cos(c) * np.cos(a) * np.cos(b)


def mars(n=4300, stretch=9.0):
    m = np.fromfile(IN / 'mola32.img', '>i2').reshape(5760, 11520).astype(np.float32); per = 32
    lat = 90 - (np.arange(5760) + .5) / per; weight = np.cos(np.radians(lat))[:, None] * np.ones((1, 11520)); wet = m < SEA
    share = float((weight * wet).sum() / weight.sum()); deep = float((weight * wet * (SEA - m)).sum() / weight.sum()); print(f'  sea at {SEA:.0f} m: {share:.1%} of Mars, as deep as {SEA - m.min():.0f} m, would be a layer of {deep:.0f} m over the whole planet')
    half = 1.13 * MARS_R; cell = 2 * half / n; t = (-half, cell, 0, half, 0, -cell); x = (-half + (np.arange(n) + .5) * cell) / MARS_R; X, Y = np.meshgrid(x, -x); rr = X * X + Y * Y; on = rr < 1; Z = np.sqrt(np.where(on, 1 - rr, 0))
    c = math.radians(MARS_LAT); la = np.arcsin(np.clip(Z * math.sin(c) + Y * math.cos(c), -1, 1)); lo = np.arctan2(X, Z * math.cos(c) - Y * math.sin(c)) + math.radians(MARS_LON)
    row = (90 - np.degrees(la)) * per - .5; col = (np.degrees(lo) % 360) * per - .5; wide = np.concatenate([m, m[:, :2]], 1); h = pick(wide, np.clip(col, 0, 11520.9), np.clip(row, 0, 5758.9)); h[~on] = np.nan
    dg_ = np.degrees(la)
    # sunlight: every slope is turned to its place on the globe first, so the day side and the hills agree
    gy, gx = np.gradient(soften(m, 1)); step = MARS_R * math.pi / 180 / per; gx /= step * np.maximum(np.cos(np.radians(lat)), .05)[:, None]; gy /= -step
    cap = np.where(dg_ > 74, np.clip((np.nan_to_num(h) + 4900) / 260, 0, 1), 0); calm = (1 - cap) * pick(np.concatenate([wet, wet[:, :2]], 1).astype(np.float32), np.clip(col, 0, 11520.9), np.clip(row, 0, 5758.9)); e, u = (np.nan_to_num(pick(np.concatenate([g, g[:, :2]], 1).astype(np.float32), np.clip(col, 0, 11520.9), np.clip(row, 0, 5758.9))) * stretch * (1 - .93 * calm) for g in (gx, gy))
    dl = lo - math.radians(MARS_LON); east = np.stack([np.cos(dl), math.sin(c) * np.sin(dl), -math.cos(c) * np.sin(dl)]); north = np.stack([-np.sin(la) * np.sin(dl), math.cos(c) * np.cos(la) + math.sin(c) * np.sin(la) * np.cos(dl), math.sin(c) * np.cos(la) - math.cos(c) * np.sin(la) * np.cos(dl)])
    nn = np.stack([X, Y, Z]) - e * east - u * north; nn /= np.sqrt((nn ** 2).sum(0)); sun = np.array([-.62, .40, .675]); sun /= np.sqrt((sun ** 2).sum()); lit = np.clip((nn * sun[:, None, None]).sum(0), 0, 1)
    glint = np.clip((nn * ((sun + [0, 0, 1]) / np.sqrt(((sun + [0, 0, 1]) ** 2).sum()))[:, None, None]).sum(0), 0, 1) ** 60 * calm
    raster('mars_light.tif', np.where(on, np.clip(26 + 229 * lit ** .75, 1, 255), 0).astype(np.uint8), t, MARS, 0); raster('mars_glint.tif', np.where(on, np.clip(glint * 150, 0, 255), 0).astype(np.uint8), t, MARS, 0)
    raster('mars_depth.tif', np.where(on & (h < SEA), np.round(SEA - h), -9999).astype(np.float32), t, MARS, -9999); raster('mars_land.tif', np.where(on & (h >= SEA), np.round(h - SEA), -9999).astype(np.float32), t, MARS, -9999)
    low = m.copy(); small = m.reshape(720, 8, 1440, 8).mean((1, 3)); small = soften(small, 60); valley = pick(np.concatenate([small, small[:, :2]], 1), np.clip(col / 8, 0, 1440.9), np.clip(row / 8, 0, 718.9)) - h; dg = np.degrees(la)
    green = np.clip(1.15 - (h - SEA) / 3300, 0, 1) * np.clip((62 - np.abs(dg)) / 22, 0, 1) * np.clip(.62 + valley / 1500, .25, 1); raster('mars_green.tif', np.where(on & (h >= SEA), np.round(100 * green), 0).astype(np.uint8), t, MARS, 0)
    ice = np.where(dg > 74, np.clip((np.nan_to_num(h) + 4900) / 260, 0, 1), 0); raster('mars_ice.tif', np.where(on, np.round(100 * ice), 0).astype(np.uint8), t, MARS, 0)
    d = np.sqrt(rr); side = np.clip((X * sun[0] + Y * sun[1]) / np.maximum(d, .01) * .55 + .5, .08, 1); air = np.where(d >= 1, np.exp(-(d - 1) / .022), np.exp(-(1 - d) / .05) * .75) * side; raster('mars_air.tif', np.clip(np.round(255 * air), 0, 255).astype(np.uint8), t, MARS, 0)
    p = Pack(OUT / 'mars.gpkg', MARS); rows = []
    for k, seq in [('meridian', [(l, np.linspace(-90, 90, 181)) for l in range(-180, 180, 30)]), ('parallel', [(np.linspace(-180, 180, 361), l) for l in range(-60, 90, 30)])]:
        for a, b in seq:
            q = np.stack([v * np.ones(len(a if k == 'parallel' else b)) for v in on_mars(a, b)], 1); part = []
            for px, py, pz in list(q) + [(0, 0, -1)]:
                if pz > 0.02:
                    part.append((px, py))
                elif part:
                    len(part) > 1 and rows.append((path_(part), k)); part = []
    p.add('grid', ogr.wkbLineString, {'kind': S}, rows); rows = []
    for name, la_, lo_, kind in [('Olympus Mons', 18.65, 226.2, 'mountain'), ('Ascraeus Mons', 11.92, 255.92, 'mountain'), ('Pavonis Mons', 1.48, 247.04, 'mountain'), ('Arsia Mons', -8.26, 239.91, 'mountain'), ('Alba Mons', 40.47, 250.4, 'mountain'),
                                ('Viking 1', 22.27, 312.05, 'lander'), ('Pathfinder', 19.13, 326.78, 'lander')]:
        a, b, z = on_mars(lo_, la_); v = float(m[int((90 - la_) * per), int(lo_ * per)]); top = float(m[int((90 - la_) * per) - 48:int((90 - la_) * per) + 48, int(lo_ * per) - 48:int(lo_ * per) + 48].max()); print('  ', name, 'z', round(float(z), 2), 'height', v, 'top', top); rows.append((dot(a, b), name, kind, (top if kind == 'mountain' else v) - SEA))
    p.add('places', ogr.wkbPoint, {'name': S, 'kind': S, 'above_sea': R_}, rows)


# --- PS-8: Manhattan, seen from the southwest at a slant ---------------------------------------------------------------
TURN, UP, HIGH = math.radians(29), 0.62, 0.785                              # avenues run straight up; the eye looks down at 38 degrees
GLOW = [(0, '#2a1a6e'), (18, '#3a2196'), (40, '#6a25b8'), (80, '#b32bc0'), (140, '#f0409a'), (230, '#ff8f6b'), (330, '#ffd98a'), (430, '#fffbe0')]


def slant(xy, h=0.0):
    x, y = xy[:, 0], xy[:, 1]; return np.stack([x * math.cos(TURN) - y * math.sin(TURN), (x * math.sin(TURN) + y * math.cos(TURN)) * UP + h * HIGH], 1)


def ring(pts):
    return path_(list(pts) + [pts[0]], ogr.wkbLinearRing)


def area(*rings):
    g = ogr.Geometry(ogr.wkbPolygon)
    for r in rings:
        g.AddGeometry(ring(r))
    return g


def city():
    rng = np.random.default_rng(8); zero = project(4326, 26918, [(-74.0145, 40.7005)])[0]; tr = osr.CoordinateTransformation(srs(4326), srs(26918)); body = []
    ground = lambda ring_: np.array(tr.TransformPoints([tuple(q[:2]) for q in ring_]))[:, :2] - zero
    for b in json.load(open(IN / 'nyc.json')):
        h = float(b.get('height_roof') or 0) * 0.3048
        if h < 2.5:
            continue
        for poly in b['the_geom']['coordinates']:
            rings = [ground(r)[:-1] for r in poly]; flat = [slant(r) for r in rings]
            if flat[0][:, 1].min() / UP < 8080:                              # as far as Central Park
                body.append((flat[0][:, 1].min() + .25 * (flat[0][:, 1].max() - flat[0][:, 1].min()), h, rings, b.get('name')))
    body.sort(key=lambda b: -b[0]); rows = []; lit = 0; tops = []
    for _, h, rings, name in body:
        c = ramp(GLOW, h); lift = h * HIGH
        for k, r in enumerate(rings):
            a = np.roll(r, -1, 0) - r; turn = np.sign((r[:, 0] * np.roll(r[:, 1], -1) - np.roll(r[:, 0], -1) * r[:, 1]).sum()) * (1 if k == 0 else -1); f = slant(r); q = np.roll(f, -1, 0); run = (q[:, 0] - f[:, 0]) * turn
            for i in np.nonzero(run > .3)[0]:                               # only the walls that face us
                nx = a[i, 1] * turn / math.hypot(*a[i]); tone = .44 if nx * math.cos(TURN) + a[i, 0] * turn / math.hypot(*a[i]) * math.sin(TURN) > 0 else .24
                rows.append((area([f[i], q[i], q[i] + [0, lift], f[i] + [0, lift]]), 'wall', h, mix('#0a0620', c, tone), mix('#0a0620', c, .62)))
                if h > 32 and run[i] > 5:                                    # windows, for looks only
                    g = ogr.Geometry(ogr.wkbMultiPolygon); wide = q[i] - f[i]; every = 7.5 if h < 150 else 9.0
                    for z in np.arange(5, h - 3, every):
                        s = rng.random() * .1
                        while s < .96:
                            w = min(rng.choice([2.6, 5.5, 9, 15]) / run[i], .97 - s)
                            if rng.random() < .42 and w > 0:
                                p0, p1 = f[i] + wide * s + [0, z * HIGH], f[i] + wide * (s + w) + [0, z * HIGH]; g.AddGeometry(area([p0, p1, p1 + [0, 2.7], p0 + [0, 2.7]])); lit += 1
                            s += w + 2.4 / run[i]
                    if g.GetGeometryCount():
                        rows.append((g, 'window', h, ['#ffd27a', '#7df3ff', '#ff9bd2'][rng.choice(3, p=[.5, .33, .17])], None))
        rows.append((area(*[slant(r, h) for r in rings]), 'roof', h, mix('#0a0620', c, .72 if h > 32 else .54), mix(c, '#ffffff', .30)))
        tops.append((h, name, slant(rings[0].mean(0)[None], h)[0]))
    p = Pack(OUT / 'city.gpkg', 26918); n = p.add('buildings', ogr.wkbUnknown, {'part': S, 'height': R_, 'fill': S, 'edge': S}, rows); print('  buildings', len(body), 'shapes', n, 'windows', lit)
    for h, name, q in sorted(tops, key=lambda x: -x[0])[:24]:
        print('   ', round(h), 'm', name, q.round())
    shore = next(f for f in json.load(open(IN / 'nyc_shore.json'))['features'] if f['properties']['boroname'] == 'Manhattan'); far = max(b[0] for b in body); rows = []
    for poly in shore['geometry']['coordinates']:
        q = area(*[slant(ground(r)[:-1]) for r in poly if len(r) > 3]); q = (q if q.IsValid() else q.MakeValid()).SimplifyPreserveTopology(1.5); at_ = q.Centroid()
        if at_.GetX() > 1000 and at_.GetY() < 900:                          # piers across the river, at Brooklyn: on paper they belong to Manhattan
            continue
        if q.Intersects(area([(-1e4, -9e3), (1e4, -9e3), (1e4, 8080 * UP), (-1e4, 8080 * UP)])):
            rows.append((ogr.ForceToMultiPolygon(q), 'Manhattan'))
    p.add('shore', ogr.wkbMultiPolygon, {'name': S}, rows); rows = []
    for v in range(-4000, 12001, 250):                                      # a grid on the water, 250 m apart
        for a, b in (((v, -4000), (v, 12000)), ((-4000, v), (12000, v))):
            q = np.array([a, b], float); q = q @ np.array([[math.cos(TURN), -math.sin(TURN)], [math.sin(TURN), math.cos(TURN)]]) + [-3500, -1500]; rows.append((path_(slant(q)), int(v % 1000 == 0)))
    p.add('water', ogr.wkbLineString, {'km': I}, rows)
    rows = []
    for name, lo, la, h in [('One World Trade Center', -74.0132, 40.7130, 417), ('Empire State Building', -73.9857, 40.7484, 381), ('Chrysler Building', -73.9755, 40.7517, 319), ('One Vanderbilt', -73.9786, 40.7530, 397), ('432 Park Avenue', -73.9717, 40.7616, 426), ('Central Park Tower', -73.9810, 40.7664, 472), ('30 Hudson Yards', -74.0007, 40.7539, 387), ('Woolworth Building', -74.0082, 40.7124, 241), ('Flatiron Building', -73.9897, 40.7411, 87), ('Brooklyn Bridge', -74.0002, 40.7086, 0), ('The Battery', -74.0160, 40.7030, 0), ('United Nations', -73.9680, 40.7489, 154), ('Washington Square', -73.9973, 40.7308, 0)]:
        o = project(4326, 26918, [(lo, la)])[0] - zero; near = [b for b in body if np.hypot(*(b[2][0].mean(0) - o)) < 90 and h]; best = max(near, key=lambda b: b[1], default=None); q = slant(best[2][0].mean(0)[None], best[1])[0] if best else slant(o[None])[0]; print('    label', name, q.round(), best and round(best[1])); rows.append((dot(*q), name, best[1] if best else 0.0))
    p.add('names', ogr.wkbPoint, {'name': S, 'height': R_}, rows)


# --- PS-9: Grand Canyon as a hologram ---------------------------------------------------------------------------------
class View:
    """Looks at a piece of ground at a slant: turned, tilted, heights stretched."""
    def __init__(self, x, y, turn, tilt, stretch, base):
        self.x, self.y, self.c, self.s, self.up, self.high, self.base = x, y, math.cos(math.radians(turn)), math.sin(math.radians(turn)), math.sin(math.radians(tilt)), math.cos(math.radians(tilt)) * stretch, base

    def flat(self, x, y):
        a, b = x - self.x, y - self.y; return a * self.c - b * self.s, a * self.s + b * self.c

    def ground(self, u, v):
        return u * self.c + v * self.s + self.x, -u * self.s + v * self.c + self.y

    def lift(self, v, z):
        return v * self.up + (z - self.base) * self.high


def runs(ok):
    """Start and end of every stretch of True."""
    e = np.flatnonzero(np.diff(np.concatenate([[0], ok.astype(np.int8), [0]]))); return list(zip(e[::2], e[1::2]))


def canyon(side=23600, every=25):
    a, t = grid_of(IN / 'canyon.tif'); (cx, cy), = project(4326, 26912, [(-112.139, 36.125)]); v = View(cx, cy, 32, 36, 1.55, 550); half = side / 2; a = soften(np.nan_to_num(a, nan=float(np.nanmean(a))), 2)
    z_at = lambda x, y: pick(a, (x - t[0]) / t[1] - .5, (y - t[3]) / t[5] - .5); reach = half * (abs(v.c) + abs(v.s)); cell = 15.0; n = int(2 * reach / cell); u = -reach + (np.arange(n) + .5) * cell; U, V = np.meshgrid(u, u); gx, gy = v.ground(U, V)
    z = z_at(gx, gy); z[(np.abs(gx - cx) > half) | (np.abs(gy - cy) > half)] = np.nan; y = v.lift(V, z); wall = np.fmax.accumulate(np.where(np.isnan(y), -1e9, y), 0)           # row 0 is nearest to us: the highest line so far hides what is behind it
    mem = gdal.GetDriverByName('MEM').Create('', a.shape[1], a.shape[0], 1, gdal.GDT_Float32); mem.SetGeoTransform(t); mem.SetProjection(srs(26912).ExportToWkt()); mem.GetRasterBand(1).WriteArray(a)
    box = mem.GetDriver().Create('', 0, 0, 0, gdal.GDT_Unknown).CreateLayer; d = gdal.GetDriverByName('MEM').Create('', 0, 0, 0, gdal.GDT_Unknown); l = d.CreateLayer('c', srs(26912), ogr.wkbLineString); l.CreateField(ogr.FieldDefn('id', I)); l.CreateField(ogr.FieldDefn('z', R_)); gdal.ContourGenerateEx(mem.GetRasterBand(1), l, options=[f'LEVEL_INTERVAL={every}', 'ID_FIELD=0', 'ELEV_FIELD=1'])
    seen, hid = [], []
    def drape(x, y_, z_, keep, *tag):
        uu, vv = v.flat(x, y_); yy = v.lift(vv, z_); inside = (np.abs(x - cx) <= half) & (np.abs(y_ - cy) <= half); c = np.clip(((uu + reach) / cell).astype(int), 0, n - 1); r = np.clip(((vv + reach) / cell).astype(int), 0, n - 1); open_ = yy >= wall[np.maximum(r - 1, 0), c] - 14
        for ok, out in ((inside & open_, seen), (inside & ~open_, hid)):
            for i, j in runs(ok):
                if j - i > 1:
                    g = path_(np.stack([uu[i:j], yy[i:j]], 1)); g = g.Simplify(4)
                    if g.Length() > keep:
                        out.append((g, *tag))
    for f in l:
        q = np.array(f.GetGeometryRef().GetPoints())
        if len(q) > 12:
            h = f['z']; drape(q[:, 0], q[:, 1], np.full(len(q), h), 120, 'contour', h, int(h % 100 == 0))
    e = json.load(open(IN / 'canyon.json'))['elements']; tr = osr.CoordinateTransformation(srs(4326), srs(26912)); water = []; seen, keep_seen = water, seen; hidden_water = []; hid, keep_hid = hidden_water, hid
    for w in e:
        if w['type'] == 'way':
            q = np.array(tr.TransformPoints([(k['lon'], k['lat']) for k in w['geometry']]))[:, :2]; s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(q, axis=0).T))]); s2 = np.arange(0, s[-1], 25); x, y_ = np.interp(s2, s, q[:, 0]), np.interp(s2, s, q[:, 1]); drape(x, y_, z_at(x, y_) + 6, 30, 'river', 0.0, 0)
    seen, hid = keep_seen, keep_hid; p = Pack(OUT / 'canyon.gpkg', 26912); F = {'kind': S, 'height': R_, 'hundred': I}
    print('  lines', p.add('hidden', ogr.wkbLineString, F, hid), p.add('seen', ogr.wkbLineString, F, seen), 'river', p.add('river', ogr.wkbLineString, F, water + [(g, k, h, 1) for g, k, h, _ in hidden_water]))
    corners = [(-half, -half), (half, -half), (half, half), (-half, half)]; flat = [v.flat(cx + i, cy + j) for i, j in corners]; low = [(u_, v.lift(v_, v.base)) for u_, v_ in flat]; print('  base corners', [tuple(round(k) for k in q) for q in low]); rows = []
    k = np.arange(-half, half + 1, side / 24)                               # the floor grid and the two cut faces nearest to us
    for q in k:
        for m, (g0, g1) in enumerate((((cx + q, cy - half), (cx + q, cy + half)), ((cx - half, cy + q), (cx + half, cy + q)))):
            rows.append((path_([(a_, v.lift(b_, v.base)) for a_, b_ in (v.flat(*g0), v.flat(*g1))]), 'floor'))
    order = sorted(range(4), key=lambda i: low[i][1]); front = order[0]
    for other in (corners[(front + 1) % 4], corners[(front - 1) % 4]):
        s = np.linspace(0, 1, int(side / 100) + 1); fx = cx + corners[front][0] + (other[0] - corners[front][0]) * s; fy = cy + corners[front][1] + (other[1] - corners[front][1]) * s; fz = z_at(np.clip(fx, cx - half + 5, cx + half - 5), np.clip(fy, cy - half + 5, cy + half - 5)); uu, vv = v.flat(fx, fy)
        rows += [(path_([(uu[i], v.lift(vv[i], v.base)), (uu[i], v.lift(vv[i], fz[i]))]), 'cut') for i in range(len(s))]; rows.append((path_(np.stack([uu, v.lift(vv, fz)], 1)), 'edge')); rows.append((path_(np.stack([uu, v.lift(vv, np.full(len(s), v.base))], 1)), 'edge'))
    p.add('block', ogr.wkbLineString, {'kind': S}, rows); rows = []; pts = {n_['tags'].get('name'): n_ for n_ in e if n_['type'] == 'node'}
    for name, spot in [('Grand Canyon Village', (-112.1401, 36.0565)), ('Phantom Ranch', (-112.0946, 36.1054)), ('Bright Angel Point', None), ('Isis Temple', None), ('Shiva Temple', None), ('Cheops Pyramid', None), ('Plateau Point', None), ('Hopi Point', None), ('Point Sublime', None), ('Mather Point', None), ('Hermits Rest', (-112.2127, 36.0610)), ('Tower of Ra', None), ('Dragon Head', None), ('Confucius Temple', None), ('The Colonnade', None), ('Buddha Temple', None), ('Osiris Temple', None)]:
        lo, la = spot or (pts[name]['lon'], pts[name]['lat']); (x, y_), = project(4326, 26912, [(lo, la)]); h = float(z_at(np.array([x]), np.array([y_]))[0]); uu, vv = v.flat(x, y_); yy = v.lift(vv, h); c, r = int((uu + reach) / cell), int((vv + reach) / cell); inside = abs(x - cx) < half and abs(y_ - cy) < half; ok = inside and yy >= wall[r - 1, c] - 40
        print('   ', name, 'inside' if inside else 'OUT', 'seen' if ok else 'hidden', round(h), 'm', round(h / .3048), 'ft', pts.get(name, {}).get('tags', {}).get('ele'), (round(uu), round(yy))); inside and rows.append((dot(uu, yy), name, h, la, lo, int(ok)))
    p.add('places', ogr.wkbPoint, {'name': S, 'height': R_, 'lat': R_, 'lon': R_, 'seen': I}, rows); q = z[~np.isnan(z)]; print('  ground from', round(float(q.min())), 'to', round(float(q.max())), 'm')


# --- PS-10: the Wasatch in neon ----------------------------------------------------------------------------------------
PAGE_W, PAGE_H = 457.2, 609.6
NEON = [(0, '#19e3ff'), (60, '#19e3ff'), (260, '#8f5bff'), (900, '#ff2fd0'), (1500, '#ff6aa8'), (2200, '#ffe08a')]


def wasatch(cell=400, f=430.0, look=80.0, grow=3.0, eye=1500.0, horizon=330.0):
    """Everything here is in millimeters on the paper: a picture through a camera above the west shore of Utah Lake."""
    a, t = grid_of(IN / 'wasatch.tif'); a = soften(np.nan_to_num(a, nan=1368.0), 4); cam = np.array([415500.0, 4465000.0]); s, c = math.sin(math.radians(look)), math.cos(math.radians(look)); lake = 1368.0
    def z_at(x, y):
        v = pick(a, (x - t[0]) / t[1] - .5, (y - t[3]) / t[5] - .5); return np.where(np.isnan(v), lake, v)
    def shoot(d, w, z):
        return PAGE_W / 2 + f * w / d, horizon + ((z - lake) * grow - eye * grow) / d * f
    d = np.arange(4800, 52001, cell, dtype=float); w = np.arange(-30000, 30001, cell, dtype=float); D, W = np.meshgrid(d, w, indexing='ij'); x = cam[0] + D * s + W * c; y = cam[1] + D * c - W * s; z = np.maximum(z_at(x, y), lake); far = np.clip((D - 38000) / 14000, 0, 1); px, py = shoot(D, W, z)
    rows = []
    for i in range(len(d) - 2, -1, -1):
        for j in range(len(w) - 1):
            q = [(px[i, j], py[i, j]), (px[i, j + 1], py[i, j + 1]), (px[i + 1, j + 1], py[i + 1, j + 1]), (px[i + 1, j], py[i + 1, j])]; xs = [k[0] for k in q]
            if max(xs) < 0 or min(xs) > PAGE_W or max(k[1] for k in q) < 0:
                continue
            up = (z[i, j] + z[i, j + 1] + z[i + 1, j] + z[i + 1, j + 1]) / 4 - lake; e = ramp(NEON, up); dim = min(1, max(0, (d[i] - 26000) / 24000)); slope = (z[i + 1, j] - z[i, j]) / cell
            rows.append((area(q), up, mix(mix('#0b0428', e, .05 + .13 * min(1, max(0, .5 + slope))), '#3a0f58', dim * .35), mix(e, '#4a1470', dim * .72), round(max(.12, .62 * (7000 / max(d[i], 7000)) ** .72), 3)))
    p = Pack(OUT / 'wasatch_neon.gpkg', 26912); print('  squares', p.add('ground', ogr.wkbPolygon, {'above_lake': R_, 'fill': S, 'edge': S, 'width': R_}, rows)); rows = []
    sky = [(0, '#ff4f9a'), (.10, '#c22a8f'), (.26, '#6a1a86'), (.5, '#2a0d5a'), (1, '#0a0526')]; n = 120
    for i in range(n):
        lo, hi = horizon - 40 + (PAGE_H - horizon + 40) * i / n, horizon - 40 + (PAGE_H - horizon + 40) * (i + 1) / n + .3; rows.append((area([(0, lo), (PAGE_W, lo), (PAGE_W, hi), (0, hi)]), 'sky', ramp(sky, i / n)))
    sx, sy, r = PAGE_W / 2 + 14, horizon + 62, 112; sun = [(0, '#ff2d95'), (.35, '#ff5f7e'), (.62, '#ff9f5a'), (1, '#ffe66d')]; k = np.linspace(-r, r, 449)
    solid = np.array([not (lo < 14 and (lo + r) % 14.0 < 7.2 * (22 - lo) / (22 + r)) for lo in k[:-1]])
    for i, j in runs(solid):                                                  # one band between two gaps; every step reaches to the top of its band, so no seams show
        for q in range(i, j):
            v = np.linspace(k[q], k[j], 12 if k[j] - k[q] > 3 else 4); half = np.sqrt(np.maximum(r * r - v * v, 0)); rows.append((area(list(np.stack([sx - half, sy + v], 1)) + list(np.stack([sx + half, sy + v], 1)[::-1])), 'sun', ramp(sun, (k[q] + r) / 2 / r)))
    p.add('sky', ogr.wkbPolygon, {'part': S, 'fill': S}, rows); rng = np.random.default_rng(85); rows = []
    while len(rows) < 330:
        u, v = rng.random() * PAGE_W, horizon + 40 + rng.random() ** .8 * (PAGE_H - horizon - 40)
        if math.hypot(u - sx, v - sy) > r + 12:
            rows.append((dot(u, v), float(rng.choice([.35, .5, .8, 1.3], p=[.5, .3, .15, .05]))))
    p.add('stars', ogr.wkbPoint, {'size': R_}, rows); rows = []; line_ = np.zeros(2000) - 1e9; near = np.zeros(2000)
    for e in json.load(open(IN / 'peaks.json'))['elements']:
        n_ = e['tags']['name']
        if n_ in ('Mount Timpanogos', 'Box Elder Peak', 'Cascade Mountain', 'Provo Peak', 'East Provo Peak', 'Mahogany Mountain', 'Big Baldy', 'Kyhv Peak', 'North Timpanogos', 'South Timpanogos', 'Y Mountain', 'Lone Peak', 'Lightning Peak', 'Pfeifferhorn', 'Freedom Peak', 'Buckley Mountain', 'Maple Mountain', 'Spanish Fork Peak'):
            (X, Y), = project(4326, 26912, [(e['lon'], e['lat'])]); dx, dy = X - cam[0], Y - cam[1]; D_, W_ = dx * s + dy * c, dx * c - dy * s; r_ = 6; k = np.arange(-r_, r_ + 1) * 40.0; gx, gy = np.meshgrid(X + k, Y + k); z_ = float(z_at(gx, gy).max()); u, v = shoot(D_, W_, z_); ele = float(e['tags'].get('ele', 0) or 0)
            print('   ', n_, round(ele), 'm', round(ele / .3048), 'ft, on paper', round(float(u)), round(float(v)), 'away', round(D_ / 1000, 1), 'km'); 10 < u < PAGE_W - 10 and rows.append((dot(u, v), n_, ele))
    p.add('peaks', ogr.wkbPoint, {'name': S, 'height': R_}, rows)


# --- PS-11: the Great Salt Lake, as an engraver would have drawn it -----------------------------------------------------
def saltlake(drop=80.0, apart=170.0, level=4205):
    # 4,205 ft in these heights gives the lake its average size, 1,700 square miles (USGS: 4,200 ft in the older system of heights)
    a, t = grid_of(OUT / 'bonneville_dem.tif'); x0, x1, y0, y1 = 308000, 442000, 4474000, 4648000; c0, c1, r0, r1 = int((x0 - t[0]) / t[1]), int((x1 - t[0]) / t[1]), int((y1 - t[3]) / t[5]), int((y0 - t[3]) / t[5]); a = a[r0:r1, c0:c1]; t = (t[0] + c0 * t[1], t[1], 0, t[3] + r0 * t[5], 0, t[5]); a = soften(np.nan_to_num(a, nan=1280), 3)
    gy, gx = np.gradient(a); gx /= t[1]; gy /= t[5]; at = lambda g, x, y: pick(g, (x - t[0]) / t[1] - .5, (y - t[3]) / t[5] - .5); rng = np.random.default_rng(1869)
    mem = gdal.GetDriverByName('MEM').Create('', a.shape[1], a.shape[0], 1, gdal.GDT_Float32); mem.SetGeoTransform(t); mem.SetProjection(srs(26912).ExportToWkt()); mem.GetRasterBand(1).WriteArray(a); d = gdal.GetDriverByName('MEM').Create('', 0, 0, 0, gdal.GDT_Unknown); l = d.CreateLayer('c', srs(26912), ogr.wkbLineString); l.CreateField(ogr.FieldDefn('id', I)); l.CreateField(ogr.FieldDefn('z', R_)); gdal.ContourGenerateEx(mem.GetRasterBand(1), l, options=[f'LEVEL_INTERVAL={drop}', 'ID_FIELD=0', 'ELEV_FIELD=1'])
    seeds = []
    for f in l:
        q = np.array(f.GetGeometryRef().GetPoints())[:, :2]; s = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(q, axis=0).T))])
        if s[-1] > 900:
            k = np.arange(rng.random() * apart, s[-1], apart); k += rng.normal(0, apart * .13, len(k)); seeds.append(np.stack([np.interp(k, s, q[:, 0]), np.interp(k, s, q[:, 1])], 1))
    q = np.concatenate(seeds); z0 = at(a, *q.T); steep = np.hypot(at(gx, *q.T), at(gy, *q.T)); ok = (steep > .085) & np.isfinite(z0); q, z0, steep = q[ok], z0[ok], steep[ok]; shade = (at(gx, *q.T) * -.707 + at(gy, *q.T) * .707) / np.maximum(steep, .01)          # light from the northwest: slopes that face away are drawn heavier
    path = [q.copy()]; go = np.ones(len(q), bool); pos = q.copy()
    for _ in range(28):
        u, v = at(gx, *pos.T), at(gy, *pos.T); m = np.maximum(np.hypot(u, v), 1e-6); nxt = pos - np.stack([u / m, v / m], 1) * 45; go &= (z0 - at(a, *pos.T) < drop * .86) & (m > .05) & np.isfinite(m); pos = np.where(go[:, None], nxt, pos); path.append(pos.copy())
    path = np.stack(path, 1); weight = 1.55 * np.clip(.05 + .30 * np.clip(steep, 0, .75) * (1 + .75 * np.nan_to_num(shade)), .045, .34); cls = np.digitize(weight, [.115, .16, .215, .28, .36]); rows = {}
    for i in range(len(path)):
        k = path[i]; n = 1 + int((np.abs(np.diff(k, axis=0)).sum(1) > 0).sum())
        if n > 2:
            rows.setdefault((int(k[0, 0] // 12000), int(k[0, 1] // 12000), int(cls[i])), []).append(path_(k[:n:2] if n > 4 else k[:n]))
    p = Pack(OUT / 'saltlake.gpkg', 26912); out = []
    for (_, _, c), ls in rows.items():
        g = ogr.Geometry(ogr.wkbMultiLineString); [g.AddGeometry(x) for x in ls]; out.append((g, [.09, .135, .19, .25, .32, .42][c]))
    p.add('hachures', ogr.wkbMultiLineString, {'width': R_}, out); print('  strokes', sum(len(v) for v in rows.values()))
    tr = osr.CoordinateTransformation(srs(4326), srs(26912)); fine = gdal.Warp('', [str(x) for x in sorted((DATA / 'tiles').glob('n4[012]w11[234].tif'))], format='MEM', dstSRS='EPSG:26912', outputBounds=(x0, y0, x1, y1), xRes=60, yRes=60, resampleAlg='bilinear', outputType=gdal.GDT_Float32)
    wet = gdal.GetDriverByName('MEM').Create('', fine.RasterXSize, fine.RasterYSize, 1, gdal.GDT_Byte); wet.SetGeoTransform(fine.GetGeoTransform()); wet.SetProjection(fine.GetProjection()); wet.GetRasterBand(1).WriteArray((fine.ReadAsArray() <= level * .3048).astype(np.uint8)); d2 = gdal.GetDriverByName('MEM').Create('', 0, 0, 0, gdal.GDT_Unknown); l2 = d2.CreateLayer('w', srs(26912), ogr.wkbPolygon); gdal.Polygonize(wet.GetRasterBand(1), wet.GetRasterBand(1), l2, -1)
    lake = ogr.Geometry(ogr.wkbPolygon)
    for f in l2:
        if f.GetGeometryRef().GetArea() > 2e7:
            print('   water', round(f.GetGeometryRef().GetArea() / 2.589988e6), 'sq mi'); lake = lake.Union(f.GetGeometryRef().Buffer(130))
    lake = lake.Buffer(-230).Buffer(100); parts = []            # closes the railroad causeway and narrow dikes
    for i in range(max(lake.GetGeometryCount(), 1)):
        g = lake.GetGeometryRef(i) if lake.GetGeometryName() == 'MULTIPOLYGON' else lake; g = g.SimplifyPreserveTopology(50)
        if g.GetArea() > 1.5e7:
            rings = [np.array(g.GetGeometryRef(k).GetPoints())[:-1, :2] for k in range(g.GetGeometryCount()) if k == 0 or abs(g.GetGeometryRef(k).Area()) > 6e5]
            for _ in range(2):                                                # round the corners
                rings = [np.stack([.75 * q + .25 * np.roll(q, -1, 0), .25 * q + .75 * np.roll(q, -1, 0)], 1).reshape(-1, 2) for q in rings]
            parts.append(area(*rings))
    lake = ogr.Geometry(ogr.wkbMultiPolygon); [lake.AddGeometry(g) for g in parts]; print('  lake', round(lake.GetArea() / 2.589988e6), 'sq mi in', len(parts), 'parts')
    p.add('lake', ogr.wkbMultiPolygon, {'name': S}, [(lake, 'Great Salt Lake')]); rows = []; off = 0; step = 105.0
    for i in range(20):                                                       # lines that follow the shore, farther apart the farther out they are
        off += step; step *= 1.17; g = lake.Buffer(-off)
        if g and not g.IsEmpty():
            rows.append((ogr.ForceToMultiPolygon(g.SimplifyPreserveTopology(20 + off * .03)), i))
    p.add('ripples', ogr.wkbMultiPolygon, {'n': I}, rows); wash = lake.Difference(lake.Buffer(-1500)); p.add('wash', ogr.wkbMultiPolygon, {}, [(ogr.ForceToMultiPolygon(wash),)]); rows = []; rail = []
    for e in json.load(open(IN / 'gsl_lines.json'))['elements']:
        if e['type'] == 'way':
            g = path_(np.array(tr.TransformPoints([(k['lon'], k['lat']) for k in e['geometry']]))).Simplify(60); n = e['tags'].get('name', '')
            if 'waterway' in e['tags']:
                g = g.Difference(lake) if g.Intersects(lake) else g; (g.IsEmpty() or 'Fork' in n or 'Little' in n or rows.append((ogr.ForceToMultiLineString(g), n)))
            elif 'FrontRunner' not in n and 'Garfield' not in n and not e['tags'].get('service'):
                rail.append((ogr.ForceToMultiLineString(g), n))
    p.add('rivers', ogr.wkbMultiLineString, {'name': S}, rows); p.add('rails', ogr.wkbMultiLineString, {'name': S}, rail); w = ogr.Open(str(DATA / 'state.gpkg')); l = w.GetLayer('counties'); f0 = l.GetLayerDefn(); print('  county fields', [f0.GetFieldDefn(i).GetName() for i in range(f0.GetFieldCount())][:12]); rows = []; frame = area([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    for f in l:
        g = f.GetGeometryRef().Clone(); g.TransformTo(srs(26912))
        if g.Intersects(frame):
            n = next((f[k] for k in ('NAME', 'name', 'Name') if f0.GetFieldIndex(k) >= 0), ''); rows.append((ogr.ForceToMultiPolygon(g.Intersection(frame)), n)); print('   ', n, round(g.Intersection(frame).GetArea() / 1e6))
    n = (640, 500); paper = np.full(n, 150.0); rng = np.random.default_rng(1852)          # blotches of several sizes, darker toward the edges
    for size, amount in ((5, 26), (12, 16), (40, 9), (160, 5)):
        q = rng.normal(0, 1, (size + 2, size + 2)); u, v = np.meshgrid(np.linspace(0, size, n[1]), np.linspace(0, size, n[0])); paper += amount * pick(q, u, v)
    u, v = np.meshgrid(np.linspace(-1, 1, n[1]), np.linspace(-1, 1, n[0])); paper += 34 - 60 * np.clip(np.maximum(abs(u), abs(v)) - .55, 0, 1) - 22 * (u * u + v * v) + rng.normal(0, 4, n); raster('saltlake_paper.tif', np.clip(paper, 1, 255).astype(np.uint8), (300000, 300, 0, 4665000, 0, -300), 26912)
    p.add('counties', ogr.wkbMultiPolygon, {'name': S}, rows); print('  deepest ripple', round(off), 'm')


# --- PS-12: Utah as a game from the time of 8 bits ----------------------------------------------------------------------
CELL, COLS, ROWS, LEFT, TOP = 10500, 48, 64, 198000, 4684500


def game():
    from sprites import COLORS, FONT, GROUND, SPRITES
    rgb = {k: tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) for k, v in COLORS.items()}; img = np.zeros((ROWS * 16, COLS * 16, 3), np.uint8); xs, ys = LEFT + (np.arange(COLS) + .5) * CELL, TOP - (np.arange(ROWS) + .5) * CELL
    w = ogr.Open(str(DATA / 'state.gpkg')); b = w.GetLayer('borders'); utah = next(f.GetGeometryRef().Clone() for f in b if f['name'] == 'Utah'); utah.TransformTo(srs(26912)); inside = np.array([[utah.Contains(dot(x, y)) for x in xs] for y in ys])
    z, t = grid_of(DATA / 'utah_dem.tif'); lc = gdal.Open(str(IN / 'nlcd_utah.tif')); cover, u = lc.ReadAsArray(), lc.GetGeoTransform(); k = (np.arange(24) + .5) / 24 * CELL - CELL / 2; gx, gy = np.meshgrid(k, k); kind = np.full((ROWS, COLS), '', object); high = np.zeros((ROWS, COLS))
    for r, c in zip(*np.nonzero(inside)):
        x, y = xs[c] + gx.ravel(), ys[r] + gy.ravel(); h = z[np.clip(((y - t[3]) / t[5]).astype(int), 0, z.shape[0] - 1), np.clip(((x - t[0]) / t[1]).astype(int), 0, z.shape[1] - 1)]; q = project(26912, 5070, np.stack([x, y], 1)); v = cover[np.clip(((q[:, 1] - u[3]) / u[5]).astype(int), 0, cover.shape[0] - 1), np.clip(((q[:, 0] - u[0]) / u[1]).astype(int), 0, cover.shape[1] - 1)]
        s = lambda *n: np.isin(v, n).mean(); m, top, rise = np.nanmean(h), np.nanmax(h), np.nanpercentile(h, 95) - np.nanpercentile(h, 5); high[r, c] = top; south = ys[r] < 4395000 and xs[c] > 440000 or ys[r] < 4130000
        kind[r, c] = ('water' if s(11) > .42 else 'salt' if s(31) + s(11) > .45 and not south and m < 1420 else 'town' if s(22, 23, 24) > .22 else 'farm' if s(81, 82) > .28 else 'peak' if top > 3300 and rise > 500 else 'hills' if rise > 720 and not south else 'forest' if s(41, 42, 43) > .42 and not (south and m < 2000) else
                      'mesa' if south and (rise > 330 or s(31) > .4) else 'red' if south else 'hills' if rise > 560 else 'grass' if s(71, 81, 82, 90, 95) > .3 else 'sage')
    def put(pic, r, c, dx=0, dy=0, size=1):
        rows = pic.strip('\n').split('\n'); y0, x0 = r * 16 + (16 - len(rows)) * (len(rows) < 16) + dy, c * 16 + dx
        for j, row in enumerate(rows):
            for i, ch in enumerate(row):
                y, x = y0 + j * size, x0 + i * size
                if ch != '.' and 0 <= y < img.shape[0] and 0 <= x < img.shape[1]:
                    img[y:y + size, x:x + size] = rgb[ch]
    def floor(name, r, c):
        base, dots = GROUND[name]; img[r * 16:r * 16 + 16, c * 16:c * 16 + 16] = rgb[base]
        for x, y, ch in dots:
            img[r * 16 + y, c * 16 + (x + 5 * ((r + c) % 2)) % 16] = rgb[ch]
    under = {'forest': 'grass', 'hills': 'sage', 'peak': 'grass', 'mesa': 'red', 'town': 'grass', 'farm': 'grass'}; rng = np.random.default_rng(1985)
    for r in range(ROWS):
        for c in range(COLS):
            n = kind[r, c]; floor(under.get(n, n) if n else 'fog', r, c)
    for r in range(ROWS):                                                     # shores: a light edge where water meets land
        for c in range(COLS):
            if kind[r, c] == 'water':
                y, x = r * 16, c * 16
                for dr, dc, sl in ((-1, 0, np.s_[y:y + 2, x:x + 16]), (1, 0, np.s_[y + 14:y + 16, x:x + 16]), (0, -1, np.s_[y:y + 16, x:x + 2]), (0, 1, np.s_[y:y + 16, x + 14:x + 16])):
                    if kind[r + dr, c + dc] not in ('water', ''):
                        img[sl] = rgb['c']
    def walk(table, where, tag):                                              # follows a line from square to square, never diagonally
        l = w.GetLayer(table); l.SetAttributeFilter(where); links = {}
        for f in l:
            g = f.GetGeometryRef().Clone(); g.TransformTo(srs(26912)); g.Segmentize(1500.0)
            for part in ([g.GetGeometryRef(i) for i in range(g.GetGeometryCount())] or [g]):
                old = None
                for x, y, *_ in part.GetPoints():
                    c, r = int((x - LEFT) // CELL), int((TOP - y) // CELL)
                    if not (0 <= r < ROWS and 0 <= c < COLS and inside[r, c]):
                        old = None; continue
                    if old and old != (r, c):
                        a, e = old, (r, c)
                        steps = [a, (a[0], e[1]), e] if a[0] != e[0] and a[1] != e[1] else [a, e]
                        for p0, p1 in zip(steps, steps[1:]):
                            if abs(p0[0] - p1[0]) + abs(p0[1] - p1[1]) == 1 and inside[p0] and inside[p1]:
                                links.setdefault(p0, set()).add((p1[0] - p0[0], p1[1] - p0[1])); links.setdefault(p1, set()).add((p0[0] - p1[0], p0[1] - p1[1]))
                    old = (r, c)
        l.SetAttributeFilter(None); return links
    def draw(links, edge, main, wide):
        for ch, w_ in ((edge, wide + 1), (main, wide)):
            for (r, c), to in links.items():
                y, x = r * 16 + 8, c * 16 + 8; img[y - w_:y + w_, x - w_:x + w_] = rgb[ch]
                for dr, dc in to:
                    img[(slice(y - w_, y + w_) if dc else slice(y, y + 8) if dr > 0 else slice(y - 8, y)), (slice(x - w_, x + w_) if dr else slice(x, x + 8) if dc > 0 else slice(x - 8, x))] = rgb[ch]
    rivers = walk('rivers', "name IN ('Colorado','Green','San Juan','Sevier','Bear')", 'river'); print('  river squares', len(rivers)); draw(rivers, 'U', 'u', 2)
    roads = walk('highways', "RTTYP = 'I'", 'road'); print('  road squares', len(roads)); busy = set(roads) | set(rivers)
    for r in range(ROWS):
        for c in range(COLS):
            n = kind[r, c]
            if n in SPRITES and not ((r, c) in busy and n in ('mesa', 'farm', 'hills', 'forest', 'town')) and not ((r, c) in roads):
                put(SPRITES[n], r, c)
            elif n == 'red' and (r, c) not in busy and rng.random() < .2:
                put(SPRITES['cactus' if ys[r] < 4170000 and xs[c] < 380000 else 'mesa'], r, c)
    draw(roads, 'b', 'S', 2); spots = []
    def where(lon, lat):
        (x, y), = project(4326, 26912, [(lon, lat)]); return int((TOP - y) // CELL), int((x - LEFT) // CELL)
    def word(s, y, x, ink='W', back='K', size=1, pad=2, mid=True):
        n = len(s) * 6 * size - size; x = int(round(x - n / 2)) if mid else x
        if back:
            img[max(y - pad, 0):y + 7 * size + pad, max(x - pad, 0):x + n + pad] = rgb[back]
        for i, ch in enumerate(s):
            for j, row in enumerate(FONT[ch]):
                for q, on in enumerate(row):
                    if on == '1':
                        img[y + j * size:y + (j + 1) * size, x + (i * 6 + q) * size:x + (i * 6 + q + 1) * size] = rgb[ink]
    for name, lon, lat, pic, side, tint in [('SALT LAKE CITY', -111.891, 40.761, 'castle', 'right', 'Y'), ('OGDEN', -111.974, 41.223, 'town', 'right', 'W'), ('LOGAN', -111.834, 41.737, 'town', 'right', 'W'), ('PROVO', -111.658, 40.234, 'town', 'right', 'W'), ('ST GEORGE', -113.568, 37.096, 'town', 'down', 'W'), ('CEDAR CITY', -113.061, 37.677, 'town', 'left', 'W'), ('MOAB', -109.550, 38.573, 'town', 'down', 'W'),
                                          ('VERNAL', -109.529, 40.455, 'town', 'down', 'W'), ('PRICE', -110.810, 39.599, 'town', 'right', 'W'), ('DELTA', -112.577, 39.352, 'town', 'left', 'W'), ('RICHFIELD', -112.084, 38.772, 'town', 'left', 'W'), ('BLANDING', -109.478, 37.624, 'town', 'left', 'W'), ('WENDOVER', -113.990, 40.737, 'town', 'down', 'W'), ('KANAB', -112.526, 37.048, 'town', 'right', 'W'),
                                          ('ARCHES', -109.59, 38.74, 'arch', 'up', 'o'), ('CANYONLANDS', -109.93, 38.26, 'mesa', 'left', 'o'), ('CAPITOL REEF', -111.17, 38.22, 'dome', 'up', 'o'), ('BRYCE CANYON', -112.18, 37.60, 'hoodoo', 'right', 'o'), ('ZION', -113.02, 37.27, 'cliff', 'right', 'o'), ('MONUMENT VALLEY', -110.17, 37.03, 'butte', 'up', 'o'),
                                          ('KINGS PEAK', -110.373, 40.776, 'peak', 'up', 'c'), ('GOLDEN SPIKE', -112.548, 41.618, 'train', 'up', 'c'), ('BONNEVILLE SPEEDWAY', -113.75, 40.83, 'racer', 'up', 'c'), ('DINOSAURS', -109.20, 40.62, 'dino', 'up', 'c'), ('BEAR LAKE MONSTER', -111.33, 41.93, 'serpent', 'left', 'c'), ('ANTELOPE ISLAND', -112.21, 41.00, 'bison', 'left', 'c'), ('PARK CITY', -111.49, 40.62, 'skier', 'right', 'c')]:
        r, c = where(lon, lat); spots.append([name, lon, lat, r, c, pic, side, tint])
    for name, lon, lat, r, c, pic, side, tint in spots:
        near = kind[r, c] or 'grass'; ground = under.get(near, near)
        if pic != 'serpent' and (r, c) not in busy:
            floor('grass' if ground in ('water', 'fog') else ground, r, c)
        put(SPRITES[pic], r, c)
    for name, lon, lat, r, c, pic, side, tint in spots:
        n = len(name) * 6; y, x = {'up': (r * 16 - 9, c * 16 + 8), 'down': (r * 16 + 19, c * 16 + 8), 'right': (r * 16 + 5, c * 16 + 20 + n // 2), 'left': (r * 16 + 5, c * 16 - 4 - n // 2)}[side]; word(name, y, min(max(x, n // 2 + 6), COLS * 16 - n // 2 - 6), tint)
    r, c = where(-111.658, 40.234); put(SPRITES['hero'], r + 1, c); print('   hero at', r + 1, c, kind[r + 1, c])
    def box(x0, y0, x1, y1):
        img[y0:y1, x0:x1] = rgb['W']; img[y0 + 2:y1 - 2, x0 + 2:x1 - 2] = rgb['U']; img[y0 + 3:y1 - 3, x0 + 3:x1 - 3] = rgb['K']
        for y, x in ((y0, x0), (y0, x1 - 1), (y1 - 1, x0), (y1 - 1, x1 - 1)):
            img[y, x] = rgb['n']
    for x, a, b_ in ((72, 'AREA', '84,899 SQ MI'), (250, 'HIGH', '13,528 FT'), (428, 'STATE NO.', '45'), (606, 'SINCE', '1896')):
        word(a, 10, x, 'P', None, mid=False); word(b_, 21, x, 'W', None, mid=False)
    for dx, dy, ink in ((5, 5, 'r'), (2, 2, 'q'), (0, 0, 'Y')):
        word('UTAH', 78 + dy, 582 + dx, ink, None, 10)
    word('THE BEEHIVE STATE', 164, 582, 'c', None); word('<<<', 180, 582, 'P', None); word('PRESS START', 200, 582, 'W', None)
    y = 910; box(16, y, COLS * 16 - 16, y + 88); word('YOU ARE IN PROVO. THE MOUNTAINS LIE TO THE EAST.', y + 11, 30, 'W', None, mid=False); word('WHERE WILL YOU GO?', y + 24, 30, 'Y', None, mid=False)
    for i, k in enumerate(('ARCHES', 'KINGS PEAK', 'BEAR LAKE', 'ZION')):
        word(('> ' if i == 0 else '  ') + k, y + 24, 160 + i * 84, 'W', None, mid=False)
    for i, (k, base, s_) in enumerate((('PEAK', 'grass', 'peak'), ('HILLS', 'sage', 'hills'), ('FOREST', 'grass', 'forest'), ('GRASS', 'grass', None), ('SAGE', 'sage', None), ('RED ROCK', 'red', 'mesa'), ('SALT', 'salt', None), ('FARM', 'grass', 'farm'), ('TOWN', 'grass', 'town'), ('ROAD', 'sage', 'road'))):
        x, y1 = 33 + i * 72, y + 46; base_, dots = GROUND[base]; img[y1:y1 + 16, x:x + 16] = rgb[base_]
        for a, b_, ch in dots:
            img[y1 + b_, x + a] = rgb[ch]
        if s_ == 'road':
            img[y1 + 5:y1 + 11, x:x + 16] = rgb['b']; img[y1 + 6:y1 + 10, x:x + 16] = rgb['S']
        elif s_:
            rows = SPRITES[s_].strip('\n').split('\n')
            for j, row in enumerate(rows):
                for q, ch in enumerate(row):
                    if ch != '.':
                        img[y1 + 16 - len(rows) + j, x + q] = rgb[ch]
        word(k, y + 68, x + 8, 'L', None)
    out = np.moveaxis(img, 2, 0)
    d = gdal.GetDriverByName('GTiff').Create(str(OUT / 'game.tif'), img.shape[1], img.shape[0], 3, gdal.GDT_Byte, ['COMPRESS=DEFLATE', 'PHOTOMETRIC=RGB']); d.SetGeoTransform((LEFT, CELL / 16, 0, TOP, 0, -CELL / 16)); d.SetProjection(srs(26912).ExportToWkt()); d.WriteArray(out); d = None
    n = {k: int((kind == k).sum()) for k in set(kind.ravel()) if k}; print('  squares', sum(n.values()), n)


ALL = {'mars': mars, 'city': city, 'canyon': canyon, 'wasatch': wasatch, 'saltlake': saltlake, 'game': game}
if __name__ == '__main__':
    for k in sys.argv[1:] or ALL:
        print(k); ALL[k]()
