"""PS-1 to PS-6: six wall posters, 18 x 24 inches. Runs inside QGIS or qTabGIS; prepare_posters.py makes the layers first.

Set POSTERS to a folder to build somewhere else, for example on a tablet: data, projects and PDFs all live in that one folder.
"""
import os

from maps import common
from maps.common import *
from qgis.core import (QgsLayoutExporter, QgsLayoutItemLabel, QgsLayoutItemMap, QgsLayoutItemPolyline, QgsLayoutItemShape, QgsLayoutPoint, QgsLayoutSize, QgsPrintLayout, QgsGeometry, QgsRectangle, QgsCoordinateTransform, QgsPointXY, QgsSimpleMarkerSymbolLayer, QgsUnitTypes)
from qgis.PyQt.QtCore import QPointF, Qt
from qgis.PyQt.QtGui import QPainterPath, QPolygonF

ROOT = Path(os.environ.get('POSTERS') or DATA / 'posters')
AUTHOR, DATE = 'Harrison Stewart', 'December 2026'
MADE = 'QGIS on an Android tablet (qTabGIS)' if 'ANDROID_ROOT' in os.environ else 'QGIS'
Mode = QPainter.CompositionMode
D = QgsSymbolLayer.Property if hasattr(QgsSymbolLayer, 'Property') else QgsSymbolLayer


class Poster:
    """A map with a title band under it. Everything is in millimeters."""
    def __init__(self, prj, name, box, scale, paper='#101418', ink='#f4f1ea', soft='#aeb4ba', wide=False, band=122, under=0):
        self.prj, self.ink, self.soft, self.paper = prj, ink, soft, paper; self.w, self.h = (609.6, 457.2) if wide else (457.2, 609.6); self.m = 24
        l = self.layout = QgsPrintLayout(prj); l.initializeDefaults(); l.setName(name); page = l.pageCollection().page(0); page.setPageSize(QgsLayoutSize(self.w, self.h)); page.setPageStyleSymbol(fill(paper)); l.renderContext().setDpi(200)
        prj.setBackgroundColor(QColor(paper)); self.scale = scale; self.band = self.h - band
        m = self.map = QgsLayoutItemMap(l); self.put(m, 0, 0, self.w, self.band + under); m.setId('Map'); m.setCrs(prj.crs()); c = box.center(); w, h = self.w * scale / 1000, (self.band + under) * scale / 1000
        m.setBackgroundEnabled(False); m.setExtent(QgsRectangle(c.x() - w / 2, c.y() - h / 2, c.x() + w / 2, c.y() + h / 2)); self.box = m.extent()

    def put(self, i, x, y, w, h):
        self.layout.addLayoutItem(i); i.attemptMove(QgsLayoutPoint(x, y)); i.attemptResize(QgsLayoutSize(w, h)); return i

    def page(self, x, y):
        """A place on the ground, as millimeters on the paper."""
        return (x - self.box.xMinimum()) / self.scale * 1000, (self.box.yMaximum() - y) / self.scale * 1000

    def text(self, s, x, y, w, h, size, bold=False, color=None, align='left', space=0.0, italic=False, line=1.0, halo=None):
        t = QgsLayoutItemLabel(self.layout); t.setText(s); f = text(size, bold, color or self.ink, halo, 0.9, italic, space); f.setLineHeight(line); t.setTextFormat(f); t.setMargin(0)
        t.setHAlign({'left': Qt.AlignmentFlag.AlignLeft, 'right': Qt.AlignmentFlag.AlignRight, 'center': Qt.AlignmentFlag.AlignHCenter}[align]); t.setVAlign(Qt.AlignmentFlag.AlignTop); return self.put(t, x, y, w, h)

    def rect(self, x, y, w, h, color, outline=None, width=0.2, round_=0):
        s = QgsLayoutItemShape(self.layout); s.setShapeType(QgsLayoutItemShape.Shape.Rectangle); s.setSymbol(fill(color, outline, width)); return self.put(s, x, y, w, h)

    def circle(self, x, y, d, color, outline=None, width=0.2):
        s = QgsLayoutItemShape(self.layout); s.setShapeType(QgsLayoutItemShape.Shape.Ellipse); s.setSymbol(fill(color, outline, width)); return self.put(s, x - d / 2, y - d / 2, d, d)

    def stroke(self, pts, color, width=0.3, dash=None):
        i = QgsLayoutItemPolyline(QPolygonF([QPointF(*p) for p in pts]), self.layout); i.setSymbol(line(color, width, dash)); self.layout.addLayoutItem(i); return i

    def place(self, s, lon, lat, size, bold=True, color=None, align='center', w=90, **more):
        """Text at a place on the ground."""
        q = QgsCoordinateTransform(QgsCoordinateReferenceSystem('EPSG:4326'), self.prj.crs(), self.prj).transform(QgsPointXY(lon, lat)); x, y = self.page(q.x(), q.y())
        return self.text(s, x - {'left': 0, 'center': w / 2, 'right': w}[align], y, w, 24, size, bold, color, align, **more)

    def title(self, name, says, facts, cap=112, loose=0.07):
        """The band: name (as large as fits), what it shows, and up to four numbers."""
        q = QFont(FONT); q.setBold(True); q.setPixelSize(1000); shape = QPainterPath(); shape.addText(0, 0, q, name); size = min(cap, (self.w - 2 * self.m) / ((shape.boundingRect().width() / 1000 + loose * (len(name) - 1)) * 0.3528))
        y = self.band + 5; self.text(name, self.m - 0.035 * size, y, self.w - 2 * self.m + 20, size * 0.5, size, True, space=loose * size); y += size * 0.47 + 1
        wide = (0.40 if self.w < 500 else 0.34) * self.w; self.text(says, self.m, y, wide, 34, 15, color=self.ink, line=1.0); left = self.m + wide + 12; each = (self.w - self.m - left) / len(facts)
        for i, (value, what) in enumerate(facts):
            self.stroke([(left + i * each, y + 1), (left + i * each, y + 24)], self.soft, 0.25); self.text(value, left + i * each + 4, y - 0.8, each - 4, 13, 27, True); self.text(what, left + i * each + 4, y + 11.5, each - 6, 15, 11.5, color=self.ink, line=1.0)

    def credit(self, s):
        self.text(f'Map by {AUTHOR}, {DATE}. Made with {MADE}. {s}', self.m, self.h - 15, self.w - 2 * self.m, 10, 8.6, color=self.soft, line=1.0)

    def bar(self, stops, labels, name, w=150, h=4.5, n=110):
        """A color scale at the left end of the band's lower row. stops: (value, color); labels: (value, text)."""
        x, y = self.m, self.h - 30
        lo, hi = stops[0][0], stops[-1][0]
        for i in range(n):
            v = lo + (i + .5) / n * (hi - lo); (a, p), (b, q) = next(((stops[k], stops[k + 1]) for k in range(len(stops) - 1) if v <= stops[k + 1][0])); k = (v - a) / (b - a); p, q = QColor(p), QColor(q)
            self.rect(x + i * w / n, y, w / n + 0.12, h, QColor(*(round(getattr(p, c)() * (1 - k) + getattr(q, c)() * k) for c in ('red', 'green', 'blue'))).name())
        self.text(name, x, y - 7.4, max(w, 120), 7, 11.5, True)
        for v, s in labels:
            u = x + (v - lo) / (hi - lo) * w; self.stroke([(u, y + h), (u, y + h + 1.6)], self.ink, 0.2); self.text(s, u - 20, y + h + 2.2, 40, 6, 10.5, color=self.ink, align='center')

    def ruler(self, miles, km, north=True):
        """At the right end of the band's lower row: miles above the line, kilometers below."""
        y = self.h - 26
        a, b = miles * 1609.344 / self.scale * 1000, km * 1000 / self.scale * 1000; x = self.w - self.m - max(a, b) - 15 * north
        self.stroke([(x, y - 2), (x, y), (x + a, y), (x + a, y - 2)], self.ink, 0.35); self.stroke([(x, y + 2), (x, y), (x + b, y), (x + b, y + 2)], self.ink, 0.35)
        self.text(f'{miles:g} mile' + 's' * (miles != 1), x + 1.5, y - 6.2, 50, 6, 10.5); self.text(f'{km:g} km', x + 1.5, y + 1.0, 50, 6, 10.5)
        if north:
            u = x + max(a, b) + 12; self.stroke([(u, y + 5), (u, y - 6), (u - 2, y - 2), (u, y - 6), (u + 2, y - 2)], self.ink, 0.35); self.text('N', u - 5, y - 12, 10, 6, 9.5, True, align='center')

    def done(self, number, name, out, say, flat=False, png=int(os.environ.get("POSTER_DPI", 60))):
        self.prj.layoutManager().addLayout(self.layout); view(self.prj, self.box); save(self.prj, ROOT / f'{number} {name}.qgz'); e = QgsLayoutExporter(self.layout); ok = QgsLayoutExporter.ExportResult.Success if hasattr(QgsLayoutExporter, 'ExportResult') else QgsLayoutExporter.Success
        if png:
            s = QgsLayoutExporter.ImageExportSettings(); s.dpi = png; assert e.exportToImage(str(Path(out) / f'{number}.png'), s) == ok
        else:
            s = QgsLayoutExporter.PdfExportSettings(); s.dpi = 300 if flat else 200; s.rasterizeWholeImage = flat; assert e.exportToPdf(str(Path(out) / f'{number} {name}.pdf'), s) == ok
        say(number, name, 'done')


def by(layer, field, table):
    """One look per value of a field."""
    layer.setRenderer(QgsCategorizedSymbolRenderer(field, [QgsRendererCategory(v, s, n) for v, s, n in table]))


def pins(path, table, name, symbol, expr, fmt, distance=1.6, where=None, around=True):
    v = vector(path, table, name)
    if where:
        v.setSubsetString(where)
    v.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(symbol))); s = QgsPalLayerSettings(); s.fieldName = expr; s.isExpression = True; s.setFormat(fmt); s.dist = distance; s.priority = 10; s.multilineAlign = Qgis.LabelMultiLineAlignment.Left
    s.placement = Qgis.LabelPlacement.OrderedPositionsAroundPoint; o = s.placementSettings(); o.setOverlapHandling(Qgis.LabelOverlapHandling.AllowOverlapIfRequired); s.setPlacementSettings(o); v.setLabeling(QgsVectorLayerSimpleLabeling(s)); v.setLabelsEnabled(True); return v


def shade(path, low, high, opacity, mode=Mode.CompositionMode_Multiply):
    s = hillshade(path, opacity=opacity); c = QgsContrastEnhancement(s.renderer().contrastEnhancement()); c.setMinimumValue(low); c.setMaximumValue(high); s.renderer().setContrastEnhancement(c); s.setBlendMode(mode); return s


# --- PS-1 ------------------------------------------------------------------------------------------------------------
WATER = [(0, '#a5ead9'), (150, '#5cc4c4'), (350, '#2592ab'), (600, '#0f5f8a'), (900, '#08305c')]


def bonneville(say, out):
    prj = start('Lake Bonneville', 26912); g = ROOT / 'bonneville.gpkg'
    land = tint(ROOT / 'bonneville_ft.tif', [(2500, '#4a4034'), (4500, '#6f6250'), (6000, '#8d7d66'), (8000, '#aa9c88'), (10000, '#cdc4b6'), (12500, '#f1ede6')], 'Ground today')
    deep = tint(ROOT / 'bonneville_depth.tif', WATER, 'Water depth', 0.93); s = shade(ROOT / 'bonneville_shade.tif', 60, 235, 0.72)
    lake = vector(g, 'lake', 'Shore at the highest level'); lake.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'color': '0,0,0,0', 'style': 'no', 'outline_color': '#fff3cf', 'outline_width': '0.28'})))
    now = vector(g, 'today', 'Lakes today'); now.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'color': '255,255,255,34', 'outline_color': '#ffffff', 'outline_width': '0.45', 'outline_style': 'dash'})))
    label(now, '"name" || \' today\'', text(13, italic=True, color='#ffffff', halo='#0a3a5e', width=0.9))
    st = vector(g, 'states', 'States'); st.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'color': '0,0,0,0', 'style': 'no', 'outline_color': '255,255,255,150', 'outline_width': '0.3', 'outline_style': 'dot'})))
    town = pins(g, 'towns', 'Towns today', {'name': 'circle', 'size': '2.6', 'color': '#ffffff', 'outline_color': '#08305c', 'outline_width': '0.5'}, '"name" || \'\\n\' || "depth" || \' ft under water\'', text(12.5, True, '#ffffff', '#0a2b45', 1.1))
    gate = pins(g, 'pass', 'Red Rock Pass', {'name': 'triangle', 'size': '4.6', 'color': '#ffb238', 'outline_color': '#2a1c06', 'outline_width': '0.4'}, "'Red Rock Pass\\nThe natural dam failed here'", text(13, True, '#ffd48a', '#2a2118', 1.2))
    load(prj, [gate, town, now, lake, st, s, deep, land]); p = Poster(prj, 'PS-1 Lake Bonneville', QgsRectangle(77000, 4166000, 603000, 4726000), 1150000, paper='#14110d')
    for name, x, y in (('IDAHO', 235000, 4700000), ('NEVADA', 135000, 4420000), ('UTAH', 500000, 4330000), ('WYOMING', 545000, 4600000)):
        u, v = p.page(x, y); p.text(name, u - 40, v, 80, 10, 17, True, '#efe8da', 'center', 5.0, halo='#4a4034')
    p.title('LAKE BONNEVILLE', 'About 18,000 years ago, a lake nearly as large as Lake Michigan filled the valleys of western Utah. Then its natural dam in Idaho gave way. What is left is the Great Salt Lake, Utah Lake and the salt flats.',
            [('5,090 ft', 'above the sea: the highest level'), ('18,800 sq mi', 'of water on this map'), ('830 ft', 'of water over downtown Salt Lake City')])
    p.bar(WATER, [(0, '0'), (300, '300'), (600, '600'), (900, '900 ft')], 'Depth of the ancient lake'); p.ruler(50, 50)
    p.credit('The lake is drawn at 5,090 ft on the ground of today. The land under its middle has since risen by up to about 230 ft, so real shorelines stand higher there. Terrain: USGS 3D Elevation Program. Borders and lakes: Natural Earth. UTM zone 12N, NAD 83.')
    p.done('PS-1', 'Lake Bonneville', out, say); return p


# --- PS-2 ------------------------------------------------------------------------------------------------------------
SCAR = [(0, '#fbfff4'), (2, '#c8f3e4'), (4, '#74d3d8'), (7, '#2c93b8'), (11, '#17568c'), (17, '#142f5c'), (30, '#0c1733'), (60, '#070d1f')]


def bear(say, out):
    prj = start('Bear River', 26912); g = ROOT / 'bear.gpkg'; h = tint(ROOT / 'bear_height.tif', SCAR, 'Height above the river'); s = shade(ROOT / 'bear_shade.tif', 90, 200, 0.45)
    town = pins(g, 'towns', 'Town', {'name': 'circle', 'size': '2.8', 'color': '#ffb238', 'outline_color': '#0a1530', 'outline_width': '0.5'}, '"name"', text(14, True, '#ffffff', '#0a1530', 1.1)); load(prj, [town, s, h])
    p = Poster(prj, 'PS-2 Bear River', QgsRectangle(484700, 4605900, 495440, 4617300), 23500, paper='#070d1f'); area = QgsGeometry.fromRect(p.box); miles = sum(f.geometry().intersection(area).length() for f in vector(g, 'river', 'x').getFeatures()) / 1609.344
    p.title('BEAR RIVER', 'Each pale curl is a channel the river has left behind. The color shows how high the ground stands above the river beside it: white is river level, dark blue is 30 ft and more.',
            [(f'{miles:.0f} miles', 'of winding river on this sheet'), ('4 m', 'between height points'), ('6,250 ft', 'above the sea')])
    p.bar([(a, b) for a, b in SCAR if a <= 30], [(0, '0'), (10, '10'), (20, '20'), (30, '30 ft and up')], 'Height above the river'); p.ruler(1, 1)
    p.credit('Near Randolph, Rich County, Utah. River level carried sideways from points every 25 m along the channel. Terrain: USGS 3D Elevation Program. River line: © OpenStreetMap contributors (ODbL). UTM zone 12N, NAD 83.')
    p.done('PS-2', 'Bear River', out, say); return p


# --- PS-3 ------------------------------------------------------------------------------------------------------------
ENDS = [('mississippi', '#3987e5', 'Mississippi', 39.0), ('gulf', '#f2c230', 'Gulf Coast', 13.8), ('atlantic', '#e0559b', 'Atlantic Coast', 10.1), ('nowhere', '#e6e2d8', 'Never reach the sea', 9.4), ('colorado', '#eb5a34', 'Colorado', 7.5),
        ('columbia', '#1fa876', 'Columbia', 7.1), ('lakes', '#a6d854', 'Great Lakes', 6.1), ('pacific', '#9085e9', 'Pacific Coast', 5.2), ('hudson', '#8fe3f2', 'Hudson Bay', 1.8)]


def rivers(say, out):
    prj = start('Every river in the lower 48', 5070); r = vector(ROOT / 'rivers.gpkg', 'rivers', 'Rivers, by where the water ends'); cats = []
    for key, color, name, _ in ENDS:
        s = line(color, 0.1); s.symbolLayer(0).setDataDefinedProperty(D.PropertyStrokeWidth, QgsProperty.fromExpression('array_get(array(0.045,0.07,0.1,0.15,0.23,0.36,0.55,0.85,1.25,1.8), "size")'))
        s.symbolLayer(0).setDataDefinedProperty(D.PropertyStrokeColor, QgsProperty.fromExpression(f"set_color_part('{color}', 'alpha', array_get(array(150,175,200,220,240,255,255,255,255,255), \"size\"))")); cats.append((key, s, name))
    by(r, 'ends', cats); lake = vector(ROOT / 'rivers.gpkg', 'lakes', 'Great Lakes'); lake.setRenderer(QgsSingleSymbolRenderer(fill('#1c2419', '#a6d854', 0.12))); load(prj, [lake, r])
    p = Poster(prj, 'PS-3 Where does the river go', QgsRectangle(-2356000, 270000, 2258000, 3172000), 8600000, paper='#0b0e14', wide=True, band=106); dark = dict(halo='#0b0e14')
    for s, lon, lat, size in (('MISSISSIPPI', -96.6, 40.3, 17), ('COLUMBIA', -118.6, 45.9, 14), ('COLORADO', -110.7, 35.2, 14), ('GREAT BASIN', -116.6, 40.4, 13), ('GULF COAST', -90.4, 27.6, 15), ('ATLANTIC COAST', -72.6, 35.2, 15), ('GREAT LAKES', -82.0, 47.4, 14), ('RIO GRANDE', -106.0, 30.0, 12), ('PACIFIC\nCOAST', -125.6, 37.6, 14), ('HUDSON BAY', -98.0, 50.1, 12)):
        p.place(s, lon, lat, size, space=2.0, **dark)
    p.title('WHERE DOES THE RIVER GO?', 'The rivers and streams of the lower 48 states, colored by the place where their water ends up. A thicker line carries more water.', [('1.2 million', 'miles of river'), ('4,103', 'separate river systems'), ('39%', 'of the miles lead to the Mississippi'), ('9%', 'never reach any sea')], cap=78)
    x, y, full = p.m, p.h - 32.5, p.w - 2 * p.m; total = sum(q[3] for q in ENDS)                            # the legend is a bar: its parts are as long as their share of the miles
    for key, color, name, share in ENDS:
        w = full * share / total; p.rect(x, y, w - 0.8, 4, color)
        last = key == 'hudson'; p.text(f'{name}  {share:.0f}%' if w > 55 else f"{name.replace(' ', chr(10))} {share:.0f}%" if w < 32 else f'{name}\n{share:.0f}%', p.w - p.m - 24 if last else x, y + 5, 24 if last else w - 1, 11, 10.5, True, line=0.95, align='right' if last else 'left'); x += w
    p.credit('Rivers: HydroRIVERS 1.0 (Lehner and Grill, 2013), www.hydrosheds.org. Streams with a drainage area of 10 square km or a mean flow of 0.1 cubic m per second and up. Rivers are cut at the borders. Albers equal area, NAD 83.')
    p.done('PS-3', 'Where does the river go', out, say, flat=True)      # a picture: 450,000 lines make a PDF that few devices open
    return p


# --- PS-4 ------------------------------------------------------------------------------------------------------------
DUSK = [(2500, '#3b6fb6'), (4500, '#5fb0d6'), (6000, '#b7e0d2'), (7500, '#ffe9a8'), (9500, '#ffb25c'), (12500, '#ff6f59')]


def ridges(say, out):
    prj = start('Utah in ridgelines', 26912); g = ROOT / 'ridges.gpkg'; v = vector(g, 'lines', 'Ground along a line'); s = line('#ffffff', 0.55); lo, hi = DUSK[0][0], DUSK[-1][0]
    parts = ' '.join(f"WHEN \"ft\" < {b} THEN color_mix_rgb('{p}', '{q}', ((\"ft\" - {a}) / {b - a}))" if False else f"WHEN \"ft\" < {b} THEN color_mix('{p}', '{q}', max(0, (\"ft\" - {a}) / {b - a}.0))" for (a, p), (b, q) in zip(DUSK, DUSK[1:]))
    s.symbolLayer(0).setDataDefinedProperty(D.PropertyStrokeColor, QgsProperty.fromExpression(f"CASE {parts} ELSE '{DUSK[-1][1]}' END")); v.setRenderer(QgsSingleSymbolRenderer(s)); load(prj, [v])
    p = Poster(prj, 'PS-4 Utah in ridgelines', QgsRectangle(229470, 4087000, 673800, 4682000), 1235000, paper='#0c0d12')
    p.title('UTAH', 'The whole state in 104 slices, from the red desert in the south to the Bear River Range in the north. Each line is the shape of the ground along it, as if you cut the state every 3.3 miles.',
            [('104', 'lines, 3.3 miles apart'), ('17 times', 'taller than real life'), ('13,528 ft', 'Kings Peak, the highest point')], loose=0.3)
    p.bar(DUSK, [(2500, '2,500'), (6000, '6,000'), (9000, '9,000'), (12500, '12,500 ft')], 'Height of the ground'); p.ruler(50, 50)
    p.credit('Heights are averaged over about 1.4 km across each line, so single summits are lower here than on the ground. Terrain: USGS 3D Elevation Program. State: Natural Earth. UTM zone 12N, NAD 83.')
    p.done('PS-4', 'Utah in ridgelines', out, say); return p


# --- PS-5 ------------------------------------------------------------------------------------------------------------
DEPTHS = [('shallow', '#ffc84a', 'Shallow: less than 70 km down'), ('middle', '#ff5f7e', 'Middle: 70 to 300 km'), ('deep', '#8d7bff', 'Deep: more than 300 km')]
SIZE = '0.38 * 2.05 ^ ({} - 5.5)'


def fire(say, out):
    prj = start('Fifty years of earthquakes', 4326); g = ROOT / 'fire.gpkg'; q = vector(g, 'quakes', 'Earthquakes, magnitude 5.5 and up'); prj.setCrs(q.crs()); cats = []
    for key, color, name in DEPTHS:
        s = QgsMarkerSymbol(); s.deleteSymbolLayer(0)
        for times, alpha in ((3.4, 16), (1.9, 40), (0.75, 235)):
            c = QColor(color).lighter(125) if times < 1 else QColor(color); c.setAlpha(alpha); m = QgsSimpleMarkerSymbolLayer(Qgis.MarkerShape.Circle, 1.0); m.setColor(c); m.setStrokeStyle(Qt.PenStyle.NoPen); m.setDataDefinedProperty(D.PropertySize, QgsProperty.fromExpression(f'{times} * ' + SIZE.format('"mag"'))); s.appendSymbolLayer(m)
        cats.append((key, s, name))
    by(q, 'depth', cats); q.setFeatureBlendMode(Mode.CompositionMode_Plus)
    land = vector(g, 'land', 'Land'); land.setRenderer(QgsSingleSymbolRenderer(fill('#232a3a'))); sea = vector(g, 'sea', 'Sea'); sea.setRenderer(QgsSingleSymbolRenderer(fill('#0d1220'))); load(prj, [q, land, sea])
    p = Poster(prj, 'PS-5 Ring of Fire', QgsRectangle(-17243960, -8392928, 17243960, 8392928), 58800000, paper='#070910', wide=True, band=118)
    p.title('RING OF FIRE', 'Every earthquake of magnitude 5.5 and up since 1976. No plate boundaries are drawn here. The earthquakes draw them.', [('24,021', 'earthquakes in 51 years'), ('9.1', 'the two strongest: Sumatra 2004 and Japan 2011'), ('700 km', 'the depth of the deepest one')], cap=92, loose=0.12)
    for s, lon, lat, side in (('Japan 2011\nmagnitude 9.1', 149.0, 37.5, 'left'), ('Kamchatka 2025\nmagnitude 8.8', 166.0, 48.5, 'left'), ('Sumatra 2004\nmagnitude 9.1', 87.0, 1.5, 'right'), ('Chile 2010\nmagnitude 8.8', -79.5, -33.0, 'right')):
        p.place(s, lon, lat, 12, align=side, halo='#0d1220')
    x, y = p.m, p.h - 25
    for key, color, name in DEPTHS:
        p.circle(x + 2, y, 3.4, color); p.text(name, x + 6, y - 2.8, 90, 7, 11.5, True); x += 82 if key == 'shallow' else 68
    x = p.w - p.m - 110; p.text('Magnitude', x - 28, y - 2.8, 28, 7, 11.5, True)
    for m in (6, 7, 8, 9):
        d = 0.38 * 2.05 ** (m - 5.5) * 1.9; p.circle(x + 6, y, d, '#c9ced8'); p.text(str(m), x + 7.5 + d / 2, y - 2.8, 10, 7, 11.5); x += 18 + d
    p.credit('Earthquakes: U.S. Geological Survey, ANSS Comprehensive Catalog, 1 January 1976 to 21 December 2026. Land: Natural Earth. Equal Earth projection centered on 160° W: areas are true, shapes and distances are not.')
    p.done('PS-5', 'Ring of Fire', out, say); return p


# --- PS-6 ------------------------------------------------------------------------------------------------------------
DAWN = [(0, '#120b2e'), (180, '#2f1b52'), (330, '#6b2f6e'), (450, '#b84f73'), (580, '#ee8a63'), (700, '#ffc27a'), (850, '#fff1cf')]


def timp(say, out):
    prj = start('Mount Timpanogos at sunrise', 26912); g = ROOT / 'timp.gpkg'; osm(ROOT / 'timp.json', g, 26912); old, common.DATA = common.DATA, ROOT; _, cont = terrain(ROOT / 'timp.tif', 'timp', 200); common.DATA = old
    light = tint(ROOT / 'timp_light.tif', DAWN, 'Sunrise light', unit=''); c = vector(cont, 'contours', 'Contours'); rules(c, [('Contour, every 1,000 ft', '"ft" % 1000 = 0', line('255,255,255,120', 0.22)), ('Contour, every 200 ft', '"ft" % 1000 <> 0', line('255,255,255,58', 0.1))])
    label(c, 'if("ft" % 1000 = 0, format_number("ft", 0), NULL)', text(7, color='#ffffff', halo='#4b2350', width=0.5), along='curved', every=140)
    r = vector(g, 'roads', 'Roads and trails'); path = "\"class\" IN ('path', 'footway', 'bridleway', 'steps')"; main = "coalesce(\"name\" IN ('Mount Timpanogos Trail', 'Timpooneke Trail', 'Timpanogos Summit Trail'), false)"
    rules(r, [('Trail to the summit', f'{path} AND {main}', line('#ffffff', 0.7, casing=('#2a1440', 0.3))), ('Other trail', f'{path} AND NOT {main}', line('255,255,255,200', 0.26, dash='1.5;0.9')), ('Road', "\"class\" IN ('primary', 'secondary', 'tertiary', 'trunk')", line('#ffe2ae', 0.55, casing=('#2a1440', 0.18)))])
    lake = vector(g, 'water', 'Lakes'); lake.setRenderer(QgsSingleSymbolRenderer(fill('#8fd0ff', '#ffffff', 0.15)))
    big = "'Mount Timpanogos'"; other = "'North Timpanogos','South Timpanogos','Big Baldy','Mahogany Mountain','North Cascade Mountain','Cascade Springs Hill','Little Baldy'"; feet = "format_number(round(to_real(\"ele\") * 3.28084 / 10) * 10, 0) || ' ft'"
    top = pins(g, 'places', 'Mount Timpanogos', {'name': 'triangle', 'size': '5.4', 'color': '#ffffff', 'outline_color': '#2a1440', 'outline_width': '0.5'}, "\"name\" || '\\n11,752 ft'", text(20, True, '#ffffff', '#3a1a4a', 1.4), where=f'"name" = {big}')
    peaks = pins(g, 'places', 'Other summits', {'name': 'triangle', 'size': '3', 'color': '#ffffff', 'outline_color': '#2a1440', 'outline_width': '0.35'}, f'"name" || if("ele" IS NOT NULL, \'\\n\' || {feet}, \'\')', text(11.5, True, '#ffffff', '#3a1a4a', 1.1), where=f'"name" IN ({other})')
    spots = pins(g, 'places', 'Places', {'name': 'circle', 'size': '2', 'color': '#8fd0ff', 'outline_color': '#2a1440', 'outline_width': '0.35'}, '"name"', text(11, color='#ffffff', halo='#3a1a4a', width=1.1), where="\"name\" IN ('Stewart Falls','Scout Falls','Aspen Grove','Emerald Lake','Bridal Veil Falls','Battle Creek Falls','Pleasant Grove','Lindon')")
    load(prj, [top, peaks, spots, r, lake, c, light]); p = Poster(prj, 'PS-6 Timpanogos', QgsRectangle(435200, 4462000, 456800, 4484600), 45800, paper='#120b2e')
    for name, lon, lat, side in (('Timpooneke Trail', -111.6445, 40.4235, 'right'), ('Aspen Grove Trail', -111.6120, 40.4095, 'left')):
        p.place(name, lon, lat, 13, align=side, italic=True, halo='#3a1a4a')
    p.title('TIMPANOGOS', 'First light on the mountain above Utah Valley. The sun stands low in the east, and every ridge throws its real shadow, worked out from the height of the ground.', [('11,752 ft', 'summit'), ('7,270 ft', 'from the lowest ground on this sheet to the top'), ('200 ft', 'between contour lines')])
    p.bar(DAWN, [(0, 'shadow'), (850, 'full sun')], 'Sunlight', w=90); p.ruler(1, 1)
    p.credit('Sun 11 to 17 degrees above the horizon, slightly south of east. Not for navigation. Terrain: USGS 3D Elevation Program. Trails, roads and names: © OpenStreetMap contributors (ODbL). UTM zone 12N, NAD 83.')
    p.done('PS-6', 'Timpanogos', out, say, flat=True); return p


ALL = {'PS-1': bonneville, 'PS-2': bear, 'PS-3': rivers, 'PS-4': ridges, 'PS-5': fire, 'PS-6': timp}


def make(say, out):
    for k in os.environ.get('POSTER', ','.join(ALL)).split(','):
        ALL[k](say, out)
