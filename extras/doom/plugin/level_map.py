# SPDX-License-Identifier: GPL-2.0-or-later
"""A level as map layers, and the game that is being played on top of it."""
import math

from qgis.core import (Qgis, QgsCategorizedSymbolRenderer, QgsColorRampShader, QgsContrastEnhancement, QgsCoordinateReferenceSystem, QgsFeature, QgsField, QgsFillSymbol, QgsGeometry, QgsHillshadeRenderer, QgsLineSymbol, QgsMarkerSymbol, QgsPointXY,
                       QgsProject, QgsProperty, QgsRasterLayer, QgsRasterShader, QgsRendererCategory, QgsSingleBandPseudoColorRenderer, QgsSingleSymbolRenderer, QgsSymbolLayer, QgsVectorLayer)
from qgis.PyQt.QtCore import QMetaType
from qgis.PyQt.QtGui import QColor, QPainter

from . import level as lv

POOLS = {'Water': '#3b82c4', 'Nukage': '#5fbf3a', 'Slime': '#8a7a3c', 'Blood': '#b3202a', 'Lava': '#f2711c'}
FLOOR = ['#8d7b68', '#b7a68f', '#d9ccb4', '#efe7d6', '#ffffff']           # low to high
MARKS = {'Start': ('triangle', '#1864ab', 3.2), 'Monster': ('circle', '#c92a2a', 1.7), 'Weapon': ('diamond', '#5f3dc4', 2.4), 'Ammo': ('square', '#868e96', 1.1), 'Health': ('cross_fill', '#2b8a3e', 1.8), 'Armor': ('pentagon', '#0b7285', 1.8),
         'Key': ('star', '#e67700', 3.0), 'Power': ('hexagon', '#ae3ec9', 2.2), 'Barrel': ('square', '#5c940d', 1.3), 'Decoration': ('circle', '#ced4da', 0.7)}


def crs(): return QgsCoordinateReferenceSystem.fromWkt(lv.CRS)


def categories(field, symbols): return QgsCategorizedSymbolRenderer(field, [QgsRendererCategory(v, s, name) for v, s, name in symbols])


def vector(path, name, title):
    layer = QgsVectorLayer(f'{path}|layername={name}', title, 'ogr'); layer.setCrs(crs()); return layer


def style_floor(raster):
    s = raster.dataProvider().bandStatistics(1, Qgis.RasterBandStatistic.Min | Qgis.RasterBandStatistic.Max); low, high = s.minimumValue, max(s.maximumValue, s.minimumValue + 1)
    ramp = QgsColorRampShader(low, high, None, QgsColorRampShader.Type.Interpolated); n = len(FLOOR) - 1
    ramp.setColorRampItemList([QgsColorRampShader.ColorRampItem(low + (high - low) * i / n, QColor(c), f'{low + (high - low) * i / n:.1f} m') for i, c in enumerate(FLOOR)])
    shader = QgsRasterShader(); shader.setRasterShaderFunction(ramp); raster.setRenderer(QgsSingleBandPseudoColorRenderer(raster.dataProvider(), 1, shader))


def style_pools(layer):
    layer.setSubsetString("\"kind\" <> 'Floor'")
    layer.setRenderer(categories('kind', [(k, QgsFillSymbol.createSimple({'color': c, 'outline_color': QColor(c).darker(160).name(), 'outline_width': '0.2'}), k) for k, c in POOLS.items()]))


def style_walls(layer):
    line = lambda c, w, **more: QgsLineSymbol.createSimple({'color': c, 'width': str(w), 'capstyle': 'round', 'joinstyle': 'round', **more})
    layer.setSubsetString("\"kind\" NOT IN ('Same floor', 'Change of floor')")
    layer.setRenderer(categories('kind', [('Wall', line('#212529', 0.5), 'Wall'), ('Closed', line('#212529', 0.35), 'Closed when the level starts'), ('Ledge', line('#495057', 0.22), 'Ledge (too high to climb)'), ('Step', line('#adb5bd', 0.15), 'Step'),
                                          ('Door', line('#e67700', 0.9), 'Door'), ('Teleporter', line('#ae3ec9', 0.9), 'Teleporter'), ('Exit', line('#2b8a3e', 1.2), 'Exit')]))


def style_things(layer):
    out = []
    for g, (shape, color, size) in MARKS.items():
        s = QgsMarkerSymbol.createSimple({'name': shape, 'color': color, 'size': str(size), 'outline_color': 'white', 'outline_width': '0.15'})
        if g == 'Start': s.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.Property.Angle, QgsProperty.fromExpression('90 - "angle"'))
        out.append((g, s, g))
    layer.setRenderer(categories('group', out))


def memory(kind, name, *fields):
    layer = QgsVectorLayer(kind, name, 'memory'); layer.dataProvider().addAttributes([QgsField(n, t) for n, t in fields]); layer.updateFields(); layer.setCrs(crs()); layer.setCustomProperty('skipMemoryLayersCheck', 1); return layer


def style_live(player, monsters, route):
    s = QgsMarkerSymbol.createSimple({'name': 'filled_arrowhead', 'color': '#1971c2', 'size': '6', 'outline_color': 'white', 'outline_width': '0.4'}); s.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.Property.Angle, QgsProperty.fromExpression('-"angle"'))
    player.setRenderer(QgsSingleSymbolRenderer(s))
    monsters.setRenderer(categories('alive', [(1, QgsMarkerSymbol.createSimple({'name': 'circle', 'color': '#e03131', 'size': '2.4', 'outline_color': 'white', 'outline_width': '0.25'}), 'Monster'),
                                              (0, QgsMarkerSymbol.createSimple({'name': 'cross2', 'color': '#495057', 'size': '1.8', 'outline_color': '#495057', 'outline_width': '0.35'}), 'Defeated')]))
    route.setRenderer(QgsSingleSymbolRenderer(QgsLineSymbol.createSimple({'color': '#1971c2', 'width': '0.6', 'line_style': 'solid', 'capstyle': 'round', 'joinstyle': 'round'})))


class LevelMap:
    """The layers of one level in the project. Layers that somebody deletes by hand are simply not updated any more."""

    def __init__(self, iface, wad, name, folder):
        self.iface, self.name, self.level = iface, name, lv.Level(wad, name); path, raster = self.level.write(folder); self.track, self.shown = [], 0
        self.floor = QgsRasterLayer(raster, 'Floor height'); self.floor.setCrs(crs()); style_floor(self.floor)
        self.pools, self.walls, self.things = vector(path, 'sectors', 'Pools'), vector(path, 'walls', 'Walls and doors'), vector(path, 'things', 'Things at the start'); style_pools(self.pools); style_walls(self.walls); style_things(self.things)
        i, r = QMetaType.Type.Int, QMetaType.Type.Double
        self.route = memory('LineString', 'Route', ('seconds', r)); self.monsters = memory('Point', 'Monsters now', ('alive', i), ('health', i), ('name', QMetaType.Type.QString)); self.player = memory('Point', 'Player', ('angle', r), ('health', i))
        style_live(self.player, self.monsters, self.route); layers = [self.player, self.monsters, self.route, self.things, self.walls, self.pools, self.floor]
        if not all(l.isValid() for l in layers): raise RuntimeError('The layers of the level could not be opened.')
        project = QgsProject.instance()
        if not project.mapLayers() or not project.crs().isValid(): project.setCrs(crs())
        if project.crs() != crs():
            for l in layers: l.setCrs(QgsCoordinateReferenceSystem())         # beside somebody's own map: drawn at its plain numbers
        project.addMapLayers(layers, False); group = self.group = project.layerTreeRoot().insertGroup(0, f'{name} {self.level.title}'.strip())
        for l in layers: group.addLayer(l).setExpanded(l is self.pools)
        group.findLayer(self.things.id()).setItemVisibilityChecked(False)      # the live ones are shown
        self.ids = [l.id() for l in layers]; self.zoom()

    def alive(self): return all(QgsProject.instance().mapLayer(i) for i in self.ids[:3])

    def zoom(self):
        c = self.iface.mapCanvas(); e = QgsProject.instance().mapLayer(self.ids[-1]); c.setDestinationCrs(QgsProject.instance().crs())
        if e: r = e.extent(); r.scale(1.05); c.setExtent(r); c.refresh()

    def restart(self): self.track, self.shown = [], 0

    def step(self, info):
        """Every step of the game: where the player is."""
        p = (info.x / lv.M, info.y / lv.M)
        if self.track and info.tics < self.track[-1][1]: self.restart()    # the level began again
        if not self.track or math.dist(self.track[-1][0], p) > 0.15: self.track.append((p, info.tics, not self.track or math.dist(self.track[-1][0], p) > 3))     # a jump is a teleporter

    def show(self, info, things, follow):
        if not self.alive(): return False
        if self.iface.mapCanvas().isDrawing(): return True                       # each change starts the drawing over: on a slow device it would never get to its end
        at = QgsPointXY(info.x / lv.M, info.y / lv.M); f = QgsFeature(self.player.fields()); f.setGeometry(QgsGeometry.fromPointXY(at)); f.setAttributes([info.angle, info.health]); put(self.player, [f]); out = []
        for t in things:
            if t.monster:
                m = QgsFeature(self.monsters.fields()); m.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(t.x / lv.M, t.y / lv.M))); m.setAttributes([int(t.health > 0), max(0, t.health), lv.THINGS.get(t.number, ('', 'Monster'))[1]]); out.append(m)
        put(self.monsters, out)
        if len(self.track) != self.shown: self.shown = len(self.track); put(self.route, self.lines())
        if follow:
            c = self.iface.mapCanvas(); inner = c.extent(); inner.scale(0.6)
            if not inner.contains(at): c.setCenter(at); c.refresh()
        return True

    def lines(self):
        parts = []
        for p, tics, jump in self.track:
            if jump or not parts: parts.append([[], tics])
            parts[-1][0].append(QgsPointXY(*p)); parts[-1][1] = tics
        out = []
        for points, tics in parts:
            if len(points) > 1: f = QgsFeature(self.route.fields()); f.setGeometry(QgsGeometry.fromPolylineXY(points)); f.setAttributes([tics / 35]); out.append(f)
        return out


def put(layer, features):
    p = layer.dataProvider(); p.truncate(); p.addFeatures(features); layer.updateExtents(); layer.triggerRepaint()
