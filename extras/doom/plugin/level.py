# SPDX-License-Identifier: GPL-2.0-or-later
"""Reads a level out of a WAD file and writes it as ordinary GIS data: areas, walls, things and the floor as a terrain model.

A level file has no polygons: it has lines, and each side of a line says which area ("sector") it faces. The polygons
come from closing those lines up. One meter is 32 map units, which makes the player 1.75 m tall.
"""
import math
import re
import struct
from collections import defaultdict
from pathlib import Path

from osgeo import gdal, ogr, osr
from qgis.core import QgsGeometry, QgsPointXY

gdal.UseExceptions(); ogr.UseExceptions(); osr.UseExceptions()
M = 32.0                                                                   # map units in a meter
LIQUIDS = {'FWATER': 'Water', 'SWATER': 'Water', 'NUKAGE': 'Nukage', 'BLOOD': 'Blood', 'LAVA': 'Lava', **{f'SLIME{n:02d}': 'Slime' for n in range(1, 9)}, **{f'SLIME{n:02d}': 'Lava' for n in range(9, 13)}}
DAMAGE = {5: 10, 7: 5, 16: 20, 4: 20, 11: 20}                              # percent of health every second or so
DOORS = {1, 2, 3, 4, 16, 26, 27, 28, 29, 31, 32, 33, 34, 42, 46, 50, 61, 63, 75, 76, 86, 90, 99, 103, 105, 106, 107, 108, 109, 110, 111, 112, 113, 114, 115, 116, 117, 118, 133, 134, 135, 136, 137}
MANUAL = {1, 26, 27, 28, 31, 32, 33, 34, 117, 118}                         # the line itself is the door
EXITS, TELEPORTS = {11, 51, 52, 124}, {39, 97, 125, 126}
THINGS = {                                                                 # number: (group, name in Freedoom)
    1: ('Start', 'Player start'), 11: ('Start', 'Deathmatch start'), 14: ('Start', 'Teleport landing'),
    3004: ('Monster', 'Zombie'), 9: ('Monster', 'Shotgun zombie'), 65: ('Monster', 'Minigun zombie'), 3001: ('Monster', 'Serpentipede'), 3002: ('Monster', 'Flesh worm'), 58: ('Monster', 'Stealth worm'),
    3006: ('Monster', 'Hatchling'), 71: ('Monster', 'Matribite'), 3005: ('Monster', 'Trilobite'), 69: ('Monster', 'Pain bringer'), 3003: ('Monster', 'Pain lord'), 66: ('Monster', 'Octaminator'), 64: ('Monster', 'Necromancer'),
    67: ('Monster', 'Combat slug'), 68: ('Monster', 'Technospider'), 7: ('Monster', 'Large technospider'), 16: ('Monster', 'Assault tripod'), 84: ('Monster', 'Guard'),
    2005: ('Weapon', 'Angle grinder'), 2001: ('Weapon', 'Shotgun'), 82: ('Weapon', 'Double-barreled shotgun'), 2002: ('Weapon', 'Minigun'), 2003: ('Weapon', 'Rocket launcher'), 2004: ('Weapon', 'Polaric energy cannon'), 2006: ('Weapon', 'SKAG 1337'),
    2007: ('Ammo', 'Clip'), 2008: ('Ammo', 'Shells'), 2010: ('Ammo', 'Rocket'), 2047: ('Ammo', 'Small recharge'), 2048: ('Ammo', 'Box of bullets'), 2049: ('Ammo', 'Box of shells'), 2046: ('Ammo', 'Box of rockets'), 17: ('Ammo', 'Large recharge'), 8: ('Ammo', 'Backpack'),
    2011: ('Health', 'Small health pack'), 2012: ('Health', 'Large health pack'), 2014: ('Health', 'Health bonus'), 2013: ('Health', 'Overdrive sphere'), 83: ('Health', 'Ultra-overdrive sphere'), 2023: ('Health', 'Berserk strength'),
    2015: ('Armor', 'Armor bonus'), 2018: ('Armor', 'Light armor vest'), 2019: ('Armor', 'Heavy armor vest'),
    5: ('Key', 'Blue key card'), 40: ('Key', 'Blue skull key'), 6: ('Key', 'Yellow key card'), 39: ('Key', 'Yellow skull key'), 13: ('Key', 'Red key card'), 38: ('Key', 'Red skull key'),
    2022: ('Power', 'Invulnerability'), 2024: ('Power', 'Invisibility'), 2025: ('Power', 'Hazard suit'), 2026: ('Power', 'Tactical survey map'), 2045: ('Power', 'Night vision'),
    2035: ('Barrel', 'Explosive barrel')}
for n in (2, 3, 4):
    THINGS[n] = ('Start', f'Player {n} start')
MANY = [('sectors', ogr.wkbMultiPolygon, [('sector', 0), ('floor', 1), ('ceiling', 1), ('height', 1), ('kind', 2), ('texture', 2), ('light', 0), ('damage', 0), ('secret', 0), ('tag', 0), ('area', 1)]),
        ('walls', ogr.wkbLineString, [('line', 0), ('kind', 2), ('rise', 1), ('low', 1), ('high', 1), ('special', 0), ('tag', 0), ('length', 1)]),
        ('things', ogr.wkbPoint, [('number', 0), ('group', 2), ('name', 2), ('angle', 0), ('easy', 0), ('medium', 0), ('hard', 0), ('multiplayer', 0), ('floor', 1)])]


class Wad:
    def __init__(self, path):
        self.data = Path(path).read_bytes()
        if self.data[:4] not in (b'IWAD', b'PWAD'):
            raise ValueError('This is not a WAD file.')
        n, at = struct.unpack('<ii', self.data[4:12]); self.lumps = []
        for i in range(n):
            a, size, name = struct.unpack('<ii8s', self.data[at + i * 16:at + i * 16 + 16]); self.lumps.append((name.split(b'\0')[0].decode('latin1').upper(), a, size))
        names = [l[0] for l in self.lumps]
        self.levels = {name: i for i, name in enumerate(names) if (re.fullmatch(r'E\dM\d', name) or re.fullmatch(r'MAP\d\d', name)) and names[i + 1:i + 2] == ['THINGS']}
        self.titles = {}
        if 'DEHACKED' in names:                                            # Freedoom gives its levels their names here
            text = self.lump(names.index('DEHACKED')).decode('latin1')
            self.titles = {m[1] if m[1][0] == 'E' else f'MAP{int(m[1]):02d}': m[2].strip() for m in re.finditer(r'HUSTR_(E\dM\d|\d+)\s*=\s*(?:level \d+|E\dM\d)\s*:\s*(.+)', text)}

    def lump(self, i): return self.data[self.lumps[i][1]:sum(self.lumps[i][1:])]

    def records(self, level, name, form):
        start = self.levels[level]; i = next(i for i in range(start + 1, start + 11) if self.lumps[i][0] == name)
        b = self.lump(i); size = struct.calcsize(form); return [struct.unpack_from(form, b, k) for k in range(0, len(b) - size + 1, size)]


def _flat(b): return b.split(b'\0')[0].decode('latin1').upper()


def liquid(texture): return next((kind for start, kind in LIQUIDS.items() if texture.startswith(start)), '')


class Level:
    def __init__(self, wad, name):
        self.name, self.title = name, wad.titles.get(name, '')
        self.points = [(x / M, y / M) for x, y in wad.records(name, 'VERTEXES', '<hh')]
        self.lines = wad.records(name, 'LINEDEFS', '<HHHHHHH'); self.sides = [s[5] for s in wad.records(name, 'SIDEDEFS', '<hh8s8s8sH')]
        self.sectors = [dict(floor=f / M, ceiling=c / M, texture=_flat(ft), light=light, special=special, tag=tag) for f, c, ft, ct, light, special, tag in wad.records(name, 'SECTORS', '<hh8s8shhh')]
        self.things = wad.records(name, 'THINGS', '<hhHHH')
        self.shapes = self._polygons()

    def _side(self, line, right):
        n = self.lines[line][5 if right else 6]
        return self.sides[n] if n != 0xFFFF and n < len(self.sides) else None

    def _polygons(self):
        """Every closed face of the drawing belongs to the sector that its edge says it faces."""
        edges = [(i, self.points[l[0]], self.points[l[1]]) for i, l in enumerate(self.lines) if self.points[l[0]] != self.points[l[1]]]
        net = QgsGeometry.unaryUnion([QgsGeometry.fromPolylineXY([QgsPointXY(*a), QgsPointXY(*b)]) for _, a, b in edges]); faces = defaultdict(list)
        grid = defaultdict(list)                                           # which lines are near a place
        for e in edges:
            (x0, y0), (x1, y1) = e[1], e[2]; n = max(1, math.ceil(max(abs(x1 - x0), abs(y1 - y0)) / 4))
            for k in {(int((x0 + (x1 - x0) * t / n) // 4) + dx, int((y0 + (y1 - y0) * t / n) // 4) + dy) for t in range(n + 1) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}:
                grid[k].append(e)
        for face in QgsGeometry.polygonize([net]).asGeometryCollection():
            ring = face.asPolygon()[0]; a, b = max(zip(ring, ring[1:]), key=lambda s: s[0].distance(s[1])); long = a.distance(b)
            mx, my = (a.x() + b.x()) / 2, (a.y() + b.y()) / 2; nx, ny = -(b.y() - a.y()) / long, (b.x() - a.x()) / long
            if not face.contains(QgsPointXY(mx + nx * 1e-3, my + ny * 1e-3)):
                nx, ny = -nx, -ny
            i, (x0, y0), (x1, y1) = min(grid[(int(mx // 4), int(my // 4))], key=lambda e: _distance(mx, my, e[1], e[2]))
            right = (x1 - x0) * ny - (y1 - y0) * nx < 0                    # the side of the line that the face is on
            sector = self._side(i, right)
            if sector is not None:
                faces[sector].append(face)
        return {s: QgsGeometry.unaryUnion(g) if len(g) > 1 else g[0] for s, g in faces.items()}

    def at(self, x, y):
        """The sector at a place, in meters."""
        p = QgsPointXY(x, y); here = QgsGeometry.fromPointXY(p)
        return next((s for s, g in self.shapes.items() if g.boundingBox().contains(p) and g.intersects(here)), None)          # things may stand exactly on a line

    def wall(self, i):
        a, b, flags, special, tag, *_ = self.lines[i]; f, k = self._side(i, True), self._side(i, False)
        if f is None or k is None:
            s = self.sectors[f if f is not None else k] if (f if f is not None else k) is not None else dict(floor=0, ceiling=0)
            low, high, rise = s['floor'], s['ceiling'], s['ceiling'] - s['floor']; kind = 'Wall'
        else:
            p, q = self.sectors[f], self.sectors[k]; low, high = min(p['floor'], q['floor']), max(p['floor'], q['floor']); rise = high - low
            shut = min(p['ceiling'], q['ceiling']) - high
            kind = 'Door' if special in MANUAL else 'Closed' if shut <= 0 else 'Ledge' if rise > 24 / M else 'Step' if rise > 0 else 'Change of floor' if p['texture'] != q['texture'] else 'Same floor'
        if special in EXITS: kind = 'Exit'
        elif special in TELEPORTS: kind = 'Teleporter'
        return dict(line=i, kind=kind, rise=rise, low=low, high=high, special=special, tag=tag, length=math.dist(self.points[a], self.points[b]))

    def write(self, folder, cell=0.125):
        """NAME.gpkg with the layers of MANY, and NAME-floor.tif. Returns both paths."""
        folder = Path(folder); folder.mkdir(parents=True, exist_ok=True); path, raster = folder / f'{self.name}.gpkg', folder / f'{self.name}-floor.tif'
        if path.is_file() and raster.is_file() and min(path.stat().st_mtime, raster.stat().st_mtime) > Path(__file__).stat().st_mtime:
            return str(path), str(raster)                                  # from last time; the project may have them open
        for old in (path, raster):
            old.unlink(missing_ok=True)
        srs = osr.SpatialReference(); srs.ImportFromWkt(CRS)
        ds = ogr.GetDriverByName('GPKG').CreateDataSource(str(path)); ds.StartTransaction(); made = {}
        for name, kind, fields in MANY:
            layer = made[name] = ds.CreateLayer(name, srs, kind)
            for f, t in fields:
                layer.CreateField(ogr.FieldDefn(f, (ogr.OFTInteger, ogr.OFTReal, ogr.OFTString)[t]))
        def add(where, wkt, /, **values):
            layer = made[where]; f = ogr.Feature(layer.GetLayerDefn()); g = ogr.CreateGeometryFromWkt(wkt)
            f.SetGeometry(ogr.ForceToMultiPolygon(g) if where == 'sectors' else g)
            for k, v in values.items():
                f.SetField(k, v)
            layer.CreateFeature(f)
        for i, g in sorted(self.shapes.items()):
            s = self.sectors[i]
            add('sectors', g.asWkt(6), sector=i, floor=s['floor'], ceiling=s['ceiling'], height=s['ceiling'] - s['floor'], kind=liquid(s['texture']) or 'Floor', texture=s['texture'], light=s['light'], damage=DAMAGE.get(s['special'], 0), secret=int(s['special'] == 9), tag=s['tag'], area=g.area())
        for i, l in enumerate(self.lines):
            (x0, y0), (x1, y1) = self.points[l[0]], self.points[l[1]]; add('walls', f'LINESTRING({x0} {y0},{x1} {y1})', **self.wall(i))
        for x, y, angle, number, flags in self.things:
            group, name = THINGS.get(number, ('Decoration', 'Decoration')); s = self.at(x / M, y / M)
            add('things', f'POINT({x / M} {y / M})', number=number, group=group, name=name, angle=angle, easy=flags & 1, medium=flags >> 1 & 1, hard=flags >> 2 & 1, multiplayer=flags >> 4 & 1, floor=self.sectors[s]['floor'] if s is not None else 0.0)
        ds.CommitTransaction()
        x0, x1, y0, y1 = made['sectors'].GetExtent(); x0, y0 = math.floor(x0) - 1, math.floor(y0) - 1; w, h = math.ceil((x1 + 1 - x0) / cell), math.ceil((y1 + 1 - y0) / cell)
        tif = gdal.GetDriverByName('GTiff').Create(str(raster), w, h, 1, gdal.GDT_Float32, ['COMPRESS=DEFLATE', 'TILED=YES']); tif.SetGeoTransform((x0, cell, 0, y0 + h * cell, 0, -cell)); tif.SetProjection(CRS)
        band = tif.GetRasterBand(1); band.SetNoDataValue(-9999); band.Fill(-9999); gdal.RasterizeLayer(tif, [1], made['sectors'], options=['ATTRIBUTE=floor'])
        band.FlushCache(); tif = None; made.clear(); ds = None
        return str(path), str(raster)


def _distance(x, y, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]; t = max(0, min(1, ((x - a[0]) * dx + (y - a[1]) * dy) / (dx * dx + dy * dy))); return math.hypot(x - a[0] - t * dx, y - a[1] - t * dy)


# A level is nowhere on earth: a flat grid of its own, in meters
# A metre grid whose origin lies at 0° N, 0° E ("Null Island"). A purely local grid would do as well, but QGIS wants a way from every project to the globe (for its GPS panel) and complains when there is none.
CRS = ('PROJCS["Level grid (1 m = 32 map units)",GEOGCS["WGS 84",DATUM["WGS_1984",SPHEROID["WGS 84",6378137,298.257223563]],PRIMEM["Greenwich",0],UNIT["degree",0.0174532925199433]],PROJECTION["Transverse_Mercator"],'
       'PARAMETER["latitude_of_origin",0],PARAMETER["central_meridian",0],PARAMETER["scale_factor",1],PARAMETER["false_easting",0],PARAMETER["false_northing",0],UNIT["metre",1],AXIS["Easting",EAST],AXIS["Northing",NORTH]]')
