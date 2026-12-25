# SPDX-License-Identifier: GPL-2.0-or-later
"""Sheet DM-1: a level of Freedoom as a drainage study, with a recorded game walked over it.

make(say, out) runs inside QGIS (the desktop or qTabGIS). It plays the recorded game in the engine, reads the level
from the same file, and works out where a spill on the floors would run with the engine of the hydrology plugins.
"""
import ctypes
import math
import sys
from collections import Counter
from importlib import util
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr
from qgis.core import (Qgis, QgsCategorizedSymbolRenderer, QgsCentroidFillSymbolLayer, QgsFeature, QgsField, QgsFillSymbol, QgsGeometry, QgsLayoutItemPicture, QgsLineString, QgsLineSymbol, QgsMarkerLineSymbolLayer, QgsMarkerSymbol, QgsPoint, QgsPointXY, QgsProject, QgsProperty, QgsRasterLayer,
                       QgsRectangle, QgsReferencedRectangle, QgsRendererCategory, QgsSingleSymbolRenderer, QgsSymbolLayer, QgsVectorLayer)
from qgis.PyQt import sip
from qgis.PyQt.QtCore import QMetaType, Qt
from qgis.PyQt.QtGui import QImage

HERE = Path(__file__).resolve().parent; ROOT = HERE.parent.parent
if str(ROOT) not in sys.path: sys.path.insert(0, str(ROOT))
LEVEL, DEMO, CELL = 'E1M6', 'demo1', 0.125
VIEWS = [(90 / 35, 'A'), (2540 / 35, 'B'), (5165 / 35, 'C'), (6040 / 35, 'D')]                           # seconds into the game
NAVY, DEEP = '#12466b', '#0b2f63'


def package():
    """The plugin's own modules, whether it is installed or only lies next to this file."""
    if 'qdoom' in sys.modules: return sys.modules['qdoom']
    spec = util.spec_from_file_location('qdoom', HERE / 'plugin' / '__init__.py', submodule_search_locations=[str(HERE / 'plugin')]); m = sys.modules['qdoom'] = util.module_from_spec(spec); spec.loader.exec_module(m); return m


def play(say, out):
    """Runs the recorded game to its end: the route, what happened where, and pictures on the way."""
    from qdoom import engine as E
    from qdoom.level import M, THINGS
    e = E.Engine(out / 'game', E.WAD, demo=DEMO); track, seen, falls, shots = [], {}, [], {}; views = {round(s * E.STEPS): name for s, name in VIEWS}; end = None
    while e.step():
        i = e.player()
        if not i.in_level: continue
        track.append((i.tics / E.STEPS, i.x / M, i.y / M, i.z / M, i.health, i.kills)); end = (i.kills, i.total_kills, i.items, i.total_items, i.tics / E.STEPS, bool(i.dead))
        if i.tics in views:
            w, h = e.size; p = out / f'view-{views[i.tics]}.png'; QImage(sip.voidptr(e.picture(), w * h * 4), w, h, w * 4, QImage.Format.Format_RGB32).copy().scaled(1280, 960, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation).save(str(p)); shots[views[i.tics]] = (str(p), i.x / M, i.y / M, i.angle, i.tics / E.STEPS)
        if len(track) % 5 == 0: left = [(t.x / M, t.y / M, THINGS.get(t.number, ('', 'Monster'))[1], t.health) for t in e.things() if t.monster]
    falls = [(x, y, n) for x, y, n, health in left if health <= 0]; standing = [(x, y, n) for x, y, n, health in left if health > 0]; e.close(); say('played', len(track), 'steps', end, 'down', len(falls), 'standing', len(standing)); return track, falls, standing, shots, end


def drainage(level, raster, out, say):
    """Pools are where water ends, walls are where it cannot go. Returns the pools with what drains to them, and layers."""
    from plugins.hand_modeler.hydro import core
    ds = gdal.Open(raster); z = ds.ReadAsArray().astype(np.float32); gt, wkt = ds.GetGeoTransform(), ds.GetProjection(); rows, cols = z.shape; void = z == ds.GetRasterBand(1).GetNoDataValue(); high = float(z[~void].max()) + 50
    mem = ogr.GetDriverByName('Memory').CreateDataSource(''); from qdoom.level import liquid
    layer = mem.CreateLayer('pools', None, ogr.wkbMultiPolygon); layer.CreateField(ogr.FieldDefn('n', ogr.OFTInteger)); pools = []
    kinds = {}
    for s, g in level.shapes.items():
        k = liquid(level.sectors[s]['texture'])
        if k: kinds.setdefault((k, level.sectors[s]['floor']), []).append(g)
    for (k, floor), shapes in kinds.items():
        for part in QgsGeometry.unaryUnion(shapes).asGeometryCollection():
            if part.area() >= 1: pools.append(dict(kind=k, floor=floor, area=part.area(), shape=part))
    pools.sort(key=lambda p: -p['area'])
    for n, p in enumerate(pools, 1): f = ogr.Feature(layer.GetLayerDefn()); f['n'] = n; f.SetGeometry(ogr.CreateGeometryFromWkt(p['shape'].asWkt())); layer.CreateFeature(f)
    burn = gdal.GetDriverByName('MEM').Create('', cols, rows, 1, gdal.GDT_Int32); burn.SetGeoTransform(gt); gdal.RasterizeLayer(burn, [1], layer, options=['ATTRIBUTE=n']); pool = burn.ReadAsArray()
    dem = np.where(void, high, z).astype(np.float32); dem[pool > 0] = np.nan                       # a hole in the data is a way out
    filled, way = core.flow(dem, CELL, CELL); area = core.accumulate(way); area = np.where(np.isfinite(dem), area, 0) * CELL ** 2
    pond = np.where(void | (pool > 0), 0, filled - dem); closed = (filled > high - 1) & ~void & (pool == 0)      # filled to the top of the walls: no way to a pool
    step = np.array([(-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1)]) if not hasattr(core, 'STEP') else np.array(core.STEP)
    # every cell takes the name of the pool it reaches: follow the arrows, doubling the distance each time
    index = np.arange(rows * cols).reshape(rows, cols); r, c = np.indices((rows, cols)); d = np.minimum(way, 7); rr, cc = np.clip(r + step[d, 0], 0, rows - 1), np.clip(c + step[d, 1], 0, cols - 1)
    down = np.where((way < 8) & np.isfinite(dem), rr * cols + cc, index).ravel(); near = pool.copy()                      # cells at the edge of a pool leave the data there: take the pool beside them
    for a, b in step.tolist():
        moved = np.zeros_like(pool); moved[max(0, -a):rows - max(0, a), max(0, -b):cols - max(0, b)] = pool[max(0, a):rows - max(0, -a), max(0, b):cols - max(0, -b)]; near = np.where(near == 0, moved, near)
    for _ in range(15): down = down[down]
    to = near.ravel()[down].reshape(rows, cols); to[void | closed] = 0; to[pool > 0] = pool[pool > 0]
    for n, p in enumerate(pools, 1): p['name'], p['drains'] = f'P{n}', float((to == n).sum() * CELL ** 2 - (pool == n).sum() * CELL ** 2)
    total = float((~void).sum() * CELL ** 2); stuck = float(closed.sum() * CELL ** 2); say('floor', round(total), 'm2, no way to a pool', round(stuck), 'm2, pools', [(p['name'], p['kind'], round(p['area']), round(p['floor'], 2), round(p['drains'])) for p in pools])
    def save(name, a, kind, nodata):
        path = str(out / name); t = gdal.GetDriverByName('GTiff').Create(path, cols, rows, 1, kind, ['COMPRESS=DEFLATE']); t.SetGeoTransform(gt); t.SetProjection(wkt); t.GetRasterBand(1).SetNoDataValue(nodata); t.GetRasterBand(1).WriteArray(a); t = None; return path
    basins = save('basins.tif', np.where(void, -1, to).astype(np.int16), gdal.GDT_Int16, -1)
    # flow lines: from the cells where enough floor comes together, along the arrows
    want = area >= 14; heads = want & ~closed & ~void; fed = np.zeros(rows * cols, bool); cells = np.flatnonzero(heads.ravel()); one = np.where((way < 8) & np.isfinite(dem), rr * cols + cc, index).ravel(); fed[one[cells]] = True; lines, used = [], np.zeros(rows * cols, bool); flat = area.ravel(); on = heads.ravel()
    for h in cells[~fed[cells]].tolist():
        path, at = [h], h
        while not used[at]:
            used[at] = True; nxt = int(one[at])
            if nxt == at or not (on[nxt] or pool.ravel()[nxt]): break
            path.append(nxt); at = nxt
        if len(path) > 12: lines.append(([(gt[0] + (p % cols + 0.5) * CELL, gt[3] - (p // cols + 0.5) * CELL) for p in path], float(flat[path[-2]])))
    return pools, basins, lines, dict(total=total, closed=stuck, pond=float((np.where(closed, 0, pond)).sum() * CELL ** 2))


def make(say, out):
    package(); from maps.common import colors, fill, label, line, rules, text as small
    text = lambda size, *a, **k: small(size * 1.45, *a, **k)                       # the sheet is large
    from plugins.map_sheet.sheet import Builder, Sheet
    from qdoom import level_map as lm
    from qdoom.engine import WAD
    from qdoom.level import CRS, Level, Wad
    out = Path(out); out.mkdir(parents=True, exist_ok=True); prj = QgsProject.instance(); prj.clear(); prj.setTitle('Freedoom E1M6 drainage'); prj.setCrs(lm.crs()); level = Level(Wad(WAD), LEVEL); path, raster = level.write(out / 'level', CELL); say(level.name, level.title, len(level.sectors), 'areas')
    track, falls, standing, shots, end = play(say, out); pools, basins, lines, sums = drainage(level, raster, out, say)
    i, r, s = QMetaType.Type.Int, QMetaType.Type.Double, QMetaType.Type.QString
    def layer(kind, name, fields, rows):
        """Saved next to the sheet, so the project can be opened again."""
        l = lm.memory(kind, name, *fields); feats = []
        for g, *values in rows: f = QgsFeature(l.fields()); f.setGeometry(g); f.setAttributes(values); feats.append(f)
        l.dataProvider().addFeatures(feats); l.updateExtents(); return l
    xy = lambda x, y: QgsGeometry.fromPointXY(QgsPointXY(x, y))
    floor = QgsRasterLayer(raster, 'Floor height'); floor.setCrs(lm.crs()); lm.style_floor(floor); floor.setOpacity(0.55)
    zone = QgsRasterLayer(basins, 'Drains to'); zone.setCrs(lm.crs()); tint = ['#9ec5e8', '#c3dfa0', '#f6d38b', '#e9b3b0', '#c9b6e4', '#a5dccf', '#f3c19d', '#d9d39a', '#b7c7d9', '#e5bfe0', '#bfe0b8', '#ead0a8']; from maps.common import QgsColorRampShader, QgsRasterShader, QgsSingleBandPseudoColorRenderer, QColor, QPainter
    ramp = QgsColorRampShader(0, len(pools), None, QgsColorRampShader.Type.Exact); ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(0, QColor('#d5d5d5'), 'No way to a pool')] + [QgsColorRampShader.ColorRampItem(n, QColor(tint[(n - 1) % len(tint)]), p['name']) for n, p in enumerate(pools, 1)]); shader = QgsRasterShader(); shader.setRasterShaderFunction(ramp); zone.setRenderer(QgsSingleBandPseudoColorRenderer(zone.dataProvider(), 1, shader)); zone.setBlendMode(QPainter.CompositionMode.CompositionMode_Multiply)
    pool = layer('MultiPolygon', 'Pools', [('name', s), ('kind', s), ('area', r), ('floor', r)], [(p['shape'], p['name'], p['kind'], p['area'], p['floor']) for p in pools])
    pool.setRenderer(QgsCategorizedSymbolRenderer('kind', [QgsRendererCategory(k, fill(lm.POOLS[k], QColor(lm.POOLS[k]).darker(170).name(), 0.25), k) for k in ('Nukage', 'Water', 'Slime', 'Blood', 'Lava') if any(p['kind'] == k for p in pools)]))
    label(pool, "if(\"area\" > 120, \"name\" || '\\n' || round(\"area\") || ' m²\\n' || format_number(\"floor\", 1) || ' m', \"name\")", text(7.5, True, '#103a08', width=0.9), priority=9)
    over(pool, 'pole_of_inaccessibility(@geometry, 0.25)')                             # in the widest place of the pool, clear of the route
    walls = QgsVectorLayer(f'{path}|layername=walls', 'Walls', 'ogr'); walls.setCrs(lm.crs()); walls.setSubsetString("\"kind\" NOT IN ('Same floor', 'Change of floor')")
    rules(walls, [('Wall', "\"kind\" IN ('Wall', 'Closed')", line('#1a1a1a', 0.55)), ('Ledge over 0.75 m', "\"kind\" = 'Ledge'", line('#4a4a4a', 0.25)), ('Step', "\"kind\" = 'Step'", line('#8c8c8c', 0.14)), ('Door', "\"kind\" = 'Door'", line('#e67700', 1.0)), ('Teleporter', "\"kind\" = 'Teleporter'", line('#ae3ec9', 1.0)), ('Exit', "\"kind\" = 'Exit'", line('#2b8a3e', 1.6))])
    flow = layer('LineString', 'Spill path', [('area', r)], [(QgsGeometry.fromPolylineXY([QgsPointXY(*p) for p in points]).simplify(0.2).smooth(2), a) for points, a in lines]); sym = line(NAVY, 0.3); arrow = QgsMarkerLineSymbolLayer(True, 9); arrow.setSubSymbol(QgsMarkerSymbol.createSimple({'name': 'filled_arrowhead', 'color': NAVY, 'size': '1.7', 'outline_style': 'no'})); sym.appendSymbolLayer(arrow); flow.setRenderer(QgsSingleSymbolRenderer(sym))
    legs, last = [[]], None
    for t, x, y, *_ in track:
        if last and math.dist(last, (x, y)) > 3: legs.append([])
        if not last or math.dist(last, (x, y)) > 0.1: legs[-1].append(QgsPointXY(x, y)); last = (x, y)
    route = layer('LineString', 'Route of the recorded game', [('leg', i)], [(QgsGeometry.fromPolylineXY(g).simplify(0.03), n) for n, g in enumerate(legs) if len(g) > 1]); route.setRenderer(QgsSingleSymbolRenderer(line('#1c5fd1', 0.75, casing=('#ffffff', 0.3))))
    at = lambda sec: min(track, key=lambda p: abs(p[0] - sec)); ticks = layer('Point', 'Time on the route', [('time', s), ('big', i)], [(xy(*at(t)[1:3]), f'{t // 60}:{t % 60:02d}', int(t % 30 == 0)) for t in range(10, int(end[4]), 10)])
    ticks.setRenderer(QgsCategorizedSymbolRenderer('big', [QgsRendererCategory(1, QgsMarkerSymbol.createSimple({'color': 'white', 'size': '2.6', 'outline_color': '#1c5fd1', 'outline_width': '0.6'}), 'Time, every 30 s'), QgsRendererCategory(0, QgsMarkerSymbol.createSimple({'color': '#1c5fd1', 'size': '1.3', 'outline_color': 'white', 'outline_width': '0.2'}), 'Every 10 s')])); label(ticks, "if(\"big\", \"time\", NULL)", text(7.5, True, '#1c5fd1', width=1.0), distance=1.4, priority=10)
    down = layer('Point', 'Incidents', [('name', s), ('state', s)], [(xy(x, y), n, 'Defeated in this game') for x, y, n in falls] + [(xy(x, y), n, 'Still standing at the end') for x, y, n in standing]); down.setRenderer(QgsCategorizedSymbolRenderer('state', [QgsRendererCategory('Defeated in this game', QgsMarkerSymbol.createSimple({'name': 'cross2', 'color': '#c92a2a', 'size': '1.9', 'outline_color': '#c92a2a', 'outline_width': '0.45'}), 'Defeated in this game'), QgsRendererCategory('Still standing at the end', QgsMarkerSymbol.createSimple({'color': '#ffffff', 'size': '1.5', 'outline_color': '#c92a2a', 'outline_width': '0.35'}), 'Still standing at the end')]))
    ends = layer('Point', 'Start and end', [('name', s)], [(xy(*track[0][1:3]), 'START'), (xy(*track[-1][1:3]), f'END {int(end[4]) // 60}:{int(end[4]) % 60:02d}')]); ends.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({'name': 'star', 'color': '#ffd43b', 'size': '5', 'outline_color': '#1a1a1a', 'outline_width': '0.35'}))); label(ends, '"name"', text(9, True, width=1.1), distance=2.4, priority=10)
    eye = layer('Point', 'Picture taken here', [('name', s), ('angle', r)], [(xy(x, y), n, a) for n, (_, x, y, a, _) in shots.items()]); m = QgsMarkerSymbol.createSimple({'name': 'filled_arrowhead', 'color': '#1a1a1a', 'size': '4.6', 'outline_color': 'white', 'outline_width': '0.4', 'offset': '3.4,0'}); m.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.Property.Angle, QgsProperty.fromExpression('-"angle"')); dot = QgsMarkerSymbol.createSimple({'color': '#1a1a1a', 'size': '5', 'outline_color': 'white', 'outline_width': '0.4'}); m.appendSymbolLayer(dot.symbolLayer(0).clone()); eye.setRenderer(QgsSingleSymbolRenderer(m)); label(eye, '"name"', text(8.5, True, 'white', halo='#1a1a1a', width=0.2), priority=10)
    over(eye)
    big = [(g, level.sectors[n]) for n, g in level.shapes.items() if g.area() > 45 and not lm.lv.liquid(level.sectors[n]['texture'])]; spots = layer('Point', 'Floor heights', [('z', r)], [(g.poleOfInaccessibility(0.5)[0], q['floor']) for g, q in big]); spots.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({'name': 'cross', 'color': '#4a4a4a', 'size': '1.4', 'outline_color': '#4a4a4a', 'outline_width': '0.25'}))); label(spots, "if(\"z\" > 0, '+', '') || format_number(\"z\", 1)", text(6.2, color='#3a3a3a', width=0.7), distance=0.6, priority=2)
    shown = [ends, eye, ticks, down, route, spots, walls, flow, pool, zone, floor]
    for l in reversed(shown): prj.addMapLayer(l, False)
    for l in shown: prj.layerTreeRoot().addLayer(l).setExpanded(False)
    e = floor.extent(); box = QgsRectangle(e); box.setYMinimum(e.yMinimum() - 9); area = Counter()
    for p in pools: area[p['kind']] += p['area']
    most = max(pools, key=lambda p: p['drains']); whole = QgsLineString([QgsPoint(p) for leg in legs for p in leg]); say('route', round(whole.length()), 'm')
    b = Builder(prj, Sheet(title='Drainage and Incident Plan', subtitle=f'{level.title}, level {LEVEL} of Freedoom: Phase 1', project='Can qTabGIS run Doom?', author='Harrison Stewart', date='25 December 2026', number='DM-1', status='For entertainment only',
        facts=[(f'{sum(area.values()):,.0f} m²', 'of pools'), (f'{end[0]} of {end[1]}', 'monsters defeated'), (f'{int(end[4]) // 60} min {int(end[4]) % 60:02d} s', 'from start to end')],
        legend=[pool, (flow, 'Path a spill takes over the floor'), (route, 'Route of the recorded game'), (ticks, 'Time on the route'), (down, 'Monsters'), walls, (eye, 'Picture on this sheet'), (spots, 'Floor height, m')],
        section=(floor, whole, 'along the route', 'm'), vertical='zero is the height of floor 0 in the level file',
        notes=[f'{level.title} was read from the game file itself: {len(level.sectors)} areas and {len(level.lines):,} lines became polygons and a floor model with {CELL * 100:.1f} cm cells. One meter is 32 map units, so the player is 1.75 m tall.',
               f'Colors show which pool each floor drains to. Gray floors, {sums["closed"]:,.0f} m² of {sums["total"]:,.0f} m², are closed in by ledges and walls and drain to none. {most["name"]} takes the most: {most["drains"]:,.0f} m².',
               'Drainage: priority flood and steepest neighbor, pools as outlets, walls as barriers, doors open, lifts as the level starts.',
               f'The route is recorded game 1, which comes with Freedoom. It was played by the game engine inside QGIS to make this sheet: {len(track):,} steps, 35 in a second. The player does not get out alive.' if end[5] else f'The route is recorded game 1, which comes with Freedoom, played inside QGIS to make this sheet.',
               'Nukage is not potable.'],
        sources=['Level, pictures and recorded game: Freedoom 0.13.0, © 2001-2024 Contributors to the Freedoom project, BSD license. Engine: Doom source code (id Software), Chocolate Doom and doomgeneric, GNU GPL. Not made or approved by id Software or the Freedoom project.'],
        revisions=[('0', '25 Dec 2026', 'First issue')], seal=False), box, 'DM-1 Drainage and incident plan', paper='ANSI D (34 × 22 in)', feet=False)
    m = b.map; k = b.k; say('scale 1:', round(m.scale()), 'spare mm', round(b.spare, 1)); tables(b, pools, falls, standing, say); corners(b, shots, level, say); prj.layoutManager().addLayout(b.layout); b.export(out / 'DM-1-freedoom-drainage.png', 110); b.export(out / 'DM-1-freedoom-drainage.pdf', 200); return b


def corners(b, shots, level, say):
    """The pictures go where the level leaves the map empty."""
    k, m = b.k, b.map; e = m.extent(); w = 66 * k; h = w * 0.75; far = b.x - b.m; full = QgsGeometry.unaryUnion(list(level.shapes.values())); per = e.width() / far; taken = []
    for name, (path, *_, sec) in shots.items():
        best = None
        for yy in np.arange(b.m + 7 * k, b.h - b.m - h - 12 * k, 6):
            for xx in np.arange(b.m + 7 * k, b.x - w - 7 * k, 6):
                r = QgsRectangle(e.xMinimum() + (xx - b.m - 4 * k) * per, e.yMaximum() - (yy - b.m + h + 10 * k) * per, e.xMinimum() + (xx - b.m + w + 4 * k) * per, e.yMaximum() - (yy - b.m - 4 * k) * per)
                if any(r.intersects(t) for t in taken): continue
                over = full.intersection(QgsGeometry.fromRect(r)).area(); far_off = abs(xx - (b.x - w - 7 * k)) / 1000
                if best is None or over + far_off < best[0]: best = (over + far_off, xx, yy, r)
        if best is None: continue
        over, xx, yy, r = best; g = QgsRectangle(r); taken.append(g); say('picture', name, 'covers', round(over, 1), 'm2 at', round(xx), round(yy))
        b.box(xx - 0.6 * k, yy - 0.6 * k, w + 1.2 * k, h + 6.4 * k, 0.35, '#ffffff'); p = QgsLayoutItemPicture(b.layout); p.setPicturePath(path); b.put(p, xx, yy, w, h); p.setResizeMode(QgsLayoutItemPicture.ResizeMode.Stretch); b.text(f'<b>{name}</b>  The game at {int(sec) // 60}:{int(sec) % 60:02d}, looking along the arrow at {name}', xx + 0.6 * k, yy + h + 1.1 * k, w - 1.2 * k, 4.4 * k, 6.4, html=True)


def over(layer, place=None):
    """Put the labels of a layer on their points, or on the point that an expression gives."""
    from qgis.core import Qgis, QgsVectorLayerSimpleLabeling
    s = layer.labeling().settings(); s.placement = Qgis.LabelPlacement.OverPoint; s.quadOffset = Qgis.LabelQuadrantPosition.Over
    if place: s.geometryGenerator, s.geometryGeneratorEnabled, s.geometryGeneratorType = place, True, Qgis.GeometryType.Point
    o = s.placementSettings(); o.setOverlapHandling(Qgis.LabelOverlapHandling.AllowOverlapIfRequired); s.setPlacementSettings(o); layer.setLabeling(QgsVectorLayerSimpleLabeling(s))


def tables(b, pools, falls, standing, say):
    """The schedules in what is left of the side panel."""
    k, x, w = b.k, b.x + 4 * b.k, b.side - 8 * b.k; end = b.bottom; y = end - b.spare
    def table(title, heads, rows, widths, y):
        y = b.heading(title, y + 1.5 * k); at = [x + w * sum(widths[:i]) for i in range(len(widths))]
        for a, t in zip(at, heads): b.text(t, a, y, w * 0.3, 3.6 * k, 5.6, color='#555555')
        y += 3.7 * k; b.rule(y)
        for row in rows:
            for a, t in zip(at, row): b.text(t, a, y + 0.7 * k, w * 0.34, 3.6 * k, 6.2)
            y += 3.55 * k
        return y + 1.5 * k
    y = table('Pool schedule', ['Pool', 'Holds', 'Level, m', 'Area, m²', 'Floor draining to it, m²'], [(p['name'], p['kind'], f'{p["floor"]:.1f}', f'{p["area"]:,.0f}', f'{p["drains"]:,.0f}') for p in pools], [0.12, 0.2, 0.18, 0.18, 0.32], y)
    down, up = Counter(n for _, _, n in falls), Counter(n for _, _, n in standing); y = table('Incident summary', ['Monster', 'Defeated', 'Still standing'], [(n, str(down[n]), str(up[n])) for n, _ in (down + up).most_common()], [0.45, 0.25, 0.3], y); say('left in the panel, mm', round(end - y, 1))
