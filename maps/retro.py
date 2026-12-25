"""PS-7 to PS-12: three futuristic and three retro posters, 18 x 24 inches. Runs inside QGIS or qTabGIS; prepare_retro.py makes the layers first."""
import math

from maps.posters import *
from maps.posters import MADE, ROOT, Poster, D
from osgeo import ogr, osr
from qgis.core import QgsFillSymbol, QgsGradientFillSymbolLayer, QgsGradientColorRamp, QgsGradientStop, QgsLineSymbol, QgsMarkerSymbol, QgsProperty, QgsSimpleFillSymbolLayer, QgsSimpleLineSymbolLayer
from qgis.PyQt.QtGui import QFontDatabase, QFontMetricsF, QTransform

FACES = {'tech': ('TH Chakra Petch.ttf', 'Regular'), 'techb': ('TH Chakra Petch Bold.ttf', 'Bold'), 'black': ('Montserrat-BlackItalic.otf', 'Black Italic'), 'brush': ('TH Charmonman Bold.ttf', 'Bold'),
         'roman': ('C059-Roman.otf', 'Roman'), 'romanb': ('C059-Bold.otf', 'Bold'), 'italic': ('C059-Italic.otf', 'Italic'), 'script': ('Z003-MediumItalic.otf', 'Medium Italic')}
_fonts, _glyphs = {}, {}


def face(name):
    if name not in _fonts:
        file, style = FACES[name]; n = QFontDatabase.addApplicationFont(str(Path(__file__).parent / 'fonts' / file)); f = QFontDatabase.applicationFontFamilies(n)[0]; q = QFontDatabase.font(f, style, 12); q.setPixelSize(1000); q.setKerning(False); _fonts[name] = (q, QFontMetricsF(q))
    return _fonts[name]


def glyph(name, ch):
    """The outline of a letter, one unit high, and how far the next one stands from it."""
    if (name, ch) not in _glyphs:
        q, m = face(name); p = QPainterPath(); p.addText(0, 0, q, ch); g = QgsGeometry()
        for ring in p.toSubpathPolygons(QTransform()):
            r = QgsGeometry.fromPolygonXY([[QgsPointXY(k.x() / 1000, -k.y() / 1000) for k in ring]]); r = r if r.isGeosValid() else r.makeValid(); g = r if g.isNull() else g.symDifference(r)
        _glyphs[name, ch] = (g, m.horizontalAdvance(ch) / 1000)
    return _glyphs[name, ch]


def rgba(c, a=255):
    q = QColor(c); return f'{q.red()},{q.green()},{q.blue()},{a}'


class Page(Poster):
    """A sheet without the usual band. Letters become shapes, so the poster looks the same on a device that lacks the fonts. Places on the page: millimeters from the top left corner."""
    def __init__(self, prj, number, name, stem, left, top, scale, paper, wide=False):
        super().__init__(prj, f'{number} {name}', QgsRectangle(left, top - 1, left + 1, top), scale, paper=paper, wide=wide, band=0)
        self.map.setExtent(QgsRectangle(left, top - self.h * scale / 1000, left + self.w * scale / 1000, top)); self.box = self.map.extent(); self.number, self.name, self.stem = number, name, stem; self.rows = {'letters': [], 'chrome': [], 'ink': [], 'panels': []}

    def word(self, s, x, y, size, font='tech', color='#ffffff', align='left', space=0.0, glow=None, halo=1.6, strong=70, turn=0.0, along=None, table='letters', squeeze=1.0):
        """y is the line the letters stand on; size in points; space in parts of the size; along: a curve to follow."""
        em = size * 0.352778 * (1.5 if font.startswith('tech') else 1); steps = [(c, *glyph(font, c)) for c in s]; long = sum(a * squeeze + space for _, _, a in steps) * em - space * em; at = {'left': 0, 'center': -long / 2, 'right': -long}[align]; parts = []; path = None
        if along:
            path = [QPointF(*p) for p in along]; far = [0.0]
            for a, b in zip(path, path[1:]):
                far.append(far[-1] + math.hypot(b.x() - a.x(), b.y() - a.y()))
            at = {'left': 0, 'center': (far[-1] - long) / 2, 'right': far[-1] - long}[align]
        for c, g, a in steps:
            if not g.isNull():
                k = QgsGeometry(g); t = QTransform()
                if along:
                    d = min(max(at + a * em * squeeze / 2, 0.01), far[-1] - .01); i = next(i for i in range(len(far) - 1) if d <= far[i + 1]); p, q = path[i], path[i + 1]; f = (d - far[i]) / (far[i + 1] - far[i]); an = math.atan2(-(q.y() - p.y()), q.x() - p.x())
                    t.translate(p.x() + (q.x() - p.x()) * f, self.h - (p.y() + (q.y() - p.y()) * f)); t.rotateRadians(an); t.translate(-a * em * squeeze / 2, 0)
                else:
                    t.translate(x, self.h - y); t.rotate(turn); t.translate(at, 0)
                t.scale(em * squeeze, em); k.transform(t); parts.append(k)
            at += (a * squeeze + space) * em
        self.rows[table].append((QgsGeometry.collectGeometry(parts), s, rgba(color) if ',' not in color else color, rgba(glow, round(strong * .42)) if glow else '0,0,0,0', halo)); return long

    def lines(self, s, x, y, size, step=1.22, **more):
        for i, l in enumerate(s.split('\n')):
            self.word(l, x, y + i * size * 0.352778 * step, size, **more)

    def mark(self, pts, color, width=0.3, glow=None, strong=60):
        self.rows['ink'].append((QgsGeometry.fromPolylineXY([QgsPointXY(x, self.h - y) for x, y in pts]), '', color if ',' in color else rgba(color), rgba(glow, strong) if glow else '0,0,0,0', width))

    def panel(self, pts, color, edge=None, width=0.0):
        if len(pts) == 2:
            (a, b), (c, d) = pts; pts = [(a, b), (c, b), (c, d), (a, d)]
        self.rows['panels'].append((QgsGeometry.fromPolygonXY([[QgsPointXY(x, self.h - y) for x, y in pts]]), '', color if ',' in color else rgba(color), rgba(edge) if edge else '0,0,0,0', width))

    def disc(self, x, y, r, color, edge=None, width=0.0, n=72):
        self.panel([(x + r * math.cos(i * 2 * math.pi / n), y + r * math.sin(i * 2 * math.pi / n)) for i in range(n)], color, edge, width)

    def spot(self, lon, lat):
        q = QgsCoordinateTransform(QgsCoordinateReferenceSystem('EPSG:4326'), self.prj.crs(), self.prj).transform(QgsPointXY(lon, lat)); return self.page(q.x(), q.y())

    def small(self, s, x, y, w, size=8.6, color=None, align='left', h=14):
        """The credit line: real text, because it names the program that drew the map."""
        self.text(s.replace('{by}', f'Map by {AUTHOR}, {DATE}. Made with {MADE}.'), x, y, w, h, size, color=color or self.soft, align=align, line=1.05)

    def finish(self, layers, out, say, chrome=None, mars=False):
        path = ROOT / f'{self.stem}_page.gpkg'; Path(path).unlink(missing_ok=True); ds = ogr.GetDriverByName('GPKG').CreateDataSource(str(path)); crs = osr.SpatialReference(); crs.ImportFromWkt(self.prj.crs().toWkt()); made = []; ds.StartTransaction()
        for name, kind in (('letters', ogr.wkbMultiPolygon), ('chrome', ogr.wkbMultiPolygon), ('ink', ogr.wkbMultiLineString), ('panels', ogr.wkbMultiPolygon)):
            if self.rows[name]:
                l = ds.CreateLayer(name, crs, kind); made.append(name)
                for f, k in (('text', ogr.OFTString), ('color', ogr.OFTString), ('glow', ogr.OFTString), ('width', ogr.OFTReal)):
                    l.CreateField(ogr.FieldDefn(f, k))
                for g, *v in self.rows[name]:
                    f = ogr.Feature(l.GetLayerDefn()); o = ogr.CreateGeometryFromWkb(bytes(g.asWkb())); f.SetGeometry(ogr.ForceToMultiLineString(o) if name == 'ink' else ogr.ForceToMultiPolygon(o)); [f.SetField(i, x) for i, x in enumerate(v)]; l.CreateFeature(f)
        ds.CommitTransaction(); l = f = ds = None; top = []
        for name in made:
            v = vector(path, name, {'letters': 'Lettering', 'chrome': 'Title', 'ink': 'Lines on the page', 'panels': 'Panels on the page'}[name]); v.setCrs(self.prj.crs()); field = QgsProperty.fromField
            def edge(color, times, kind=QgsSimpleLineSymbolLayer):
                e = kind(); e.setDataDefinedProperty(D.PropertyStrokeColor, color); e.setDataDefinedProperty(D.PropertyStrokeWidth, QgsProperty.fromExpression(f'"width" * {times}')); e.setPenJoinStyle(Qt.PenJoinStyle.RoundJoin); return e
            if name == 'ink':
                s = QgsLineSymbol(); s.deleteSymbolLayer(0)
                for color, times in ((field('glow'), 9), (field('glow'), 4.5), (field('color'), 1)):
                    e = edge(color, times); e.setPenCapStyle(Qt.PenCapStyle.RoundCap); s.appendSymbolLayer(e)
            elif name == 'chrome':
                s = chrome
            else:
                s = QgsFillSymbol(); s.deleteSymbolLayer(0)
                for times in ((2, 1.72, 1.44, 1.16, .88, .6, .32) if name == 'letters' else ()):
                    s.appendSymbolLayer(edge(field('glow'), times))
                b = QgsSimpleFillSymbolLayer(); b.setStrokeStyle(Qt.PenStyle.NoPen); b.setDataDefinedProperty(D.PropertyFillColor, field('color')); s.appendSymbolLayer(b); name == 'panels' and s.appendSymbolLayer(edge(field('glow'), 1))
            v.setRenderer(QgsSingleSymbolRenderer(s)); top.append(v)
        load(self.prj, layers, top); self.map.setLayers(layers); self.map.setKeepLayerSet(True); m = QgsLayoutItemMap(self.layout); self.put(m, 0, 0, self.w, self.h); m.setId('Page'); m.setCrs(self.prj.crs()); m.setBackgroundEnabled(False); m.setLayers(top); m.setKeepLayerSet(True); m.setExtent(QgsRectangle(0, 0, self.w, self.h))
        for i in self.layout.items():                                           # the credit line stays on top
            isinstance(i, QgsLayoutItemLabel) and self.layout.moveItemToTop(i)
        self.done(self.number, self.name, out, say, flat=True); return self


def gray(path, name, mode, opacity=1.0, stops=((0, '#000000'), (255, '#ffffff'))):
    r = tint(path, list(stops), name, opacity, ''); r.setBlendMode(mode); return r


def begin(title, epsg=26912, crs=None):
    prj = start(title, epsg); crs and prj.setCrs(crs); return prj


# --- PS-7 ------------------------------------------------------------------------------------------------------------
def mars(say, out):
    g = ROOT / 'mars.gpkg'; grid = vector(g, 'grid', 'Latitude and longitude, every 30 degrees'); prj = begin('Mars with an ocean', 4326, grid.crs()); M = 3396190.0
    sea = tint(ROOT / 'mars_depth.tif', [(0, '#6fe0dc'), (120, '#3bb9cf'), (500, '#1c86b8'), (1500, '#115a96'), (3000, '#0b3a74'), (6200, '#061e4a')], 'Water depth', unit='m')
    land = tint(ROOT / 'mars_land.tif', [(0, '#c9a06b'), (900, '#c98a55'), (2500, '#b96a3d'), (4500, '#a5522e'), (7500, '#8c4128'), (12000, '#8a5a48'), (17000, '#c4b1a6'), (23500, '#fbf6f0')], 'Height above the sea', unit='m')
    green = gray(ROOT / 'mars_green.tif', 'Green, imagined', Mode.CompositionMode_SourceOver, 1.0); shader = [(0, '#00000000'), (12, '#005f8a3c'), (40, '#8c5f8a3c'), (70, '#d23f7434'), (100, '#f02c5c2e')]; colors(green, [(v, c, '') for v, c in shader], 0)
    ice = gray(ROOT / 'mars_ice.tif', 'Ice, imagined', Mode.CompositionMode_SourceOver); colors(ice, [(0, '#00ffffff', ''), (30, '#90eaf6ff', ''), (60, '#f0f6fcff', ''), (100, '#ffffffff', '')], 0)
    light = gray(ROOT / 'mars_light.tif', 'Sunlight', Mode.CompositionMode_Multiply); glint = gray(ROOT / 'mars_glint.tif', 'Sun on the water', Mode.CompositionMode_SourceOver); colors(glint, [(0, '#00ffffff', ''), (255, '#ffffffff', '')], 0); air = gray(ROOT / 'mars_air.tif', 'Air', Mode.CompositionMode_SourceOver); colors(air, [(0, '#0030a0e0', ''), (60, '#4030a0e0', ''), (150, '#a04fc0f0', ''), (255, '#f0b8f0ff', '')], 0)
    grid.setRenderer(QgsSingleSymbolRenderer(line('255,255,255,46', 0.18))); scale = 2 * M / 0.428; cx, cy = 228.6, 247.0
    p = Page(prj, 'PS-7', 'Ocean Mars', 'mars', -cx / 1000 * scale, cy / 1000 * scale, scale, '#04060d'); cyan, soft = '#8fe9ff', '#7fa6bd'
    for i in range(0, 360, 2):
        a = math.radians(i); r0, r1 = 219.6, 219.6 + (4.6 if i % 30 == 0 else 2.6 if i % 10 == 0 else 1.3); p.mark([(cx + r0 * math.sin(a), cy - r0 * math.cos(a)), (cx + r1 * math.sin(a), cy - r1 * math.cos(a))], rgba(cyan, 190 if i % 10 == 0 else 110), .28 if i % 10 == 0 else .16)
    at = {f['name']: (*p.page(f.geometry().asPoint().x(), f.geometry().asPoint().y()), f['above_sea']) for f in vector(g, 'places', 'x').getFeatures()}
    for n, dx, dy, side in (('Olympus Mons', -10, -34, 'left'), ('Ascraeus Mons', 26, -26, 'left'), ('Pavonis Mons', 30, 10, 'left'), ('Arsia Mons', -16, 34, 'left'), ('Alba Mons', -14, -26, 'left'), ('Viking 1', 26, -18, 'left'), ('Pathfinder', 12, 20, 'left')):
        x, y, h = at[n]; u, v = x + dx, y + dy; feet = round(abs(h) / .3048 / 100) * 100; what = f'{feet:,.0f} ft above this sea' if h > 0 else f'{feet:,.0f} ft under water'
        a = p.word(n, u + 1, v - 1.8, 17, 'techb', '#ffffff', glow='#04060d', halo=1.4, strong=130); b = p.word(what, u + 1, v + 5.6, 12.5, 'tech', '#d8f6ff', glow='#04060d', halo=1.3, strong=150); p.mark([(x, y), (u, v), (u + max(a, b) + 2, v)], '#ffffff', .3, '#04060d', 120); p.disc(x, y, 1.5, '#ffffff', '#04060d', .3)
    for s, lat, lon, size in (('CHRYSE PLANITIA', 31, 321, 14), ('ACIDALIA PLANITIA', 50, 334, 13), ('VASTITAS BOREALIS', 66, 285, 13), ('VALLES MARINERIS', -18.5, 299, 14), ('THARSIS', 4, 262, 15), ('LUNAE PLANUM', 12, 294, 11), ('TEMPE TERRA', 41, 290, 11)):
        row = []
        for k in range(-26, 27, 2):
            a, b, c = math.radians(lat), math.radians(lon + k + 72), math.radians(14); row.append(p.page(M * math.cos(a) * math.sin(b), M * (math.cos(c) * math.sin(a) - math.sin(c) * math.cos(a) * math.cos(b))))
        p.word(s, 0, 0, size, 'tech', '#eefcff', 'center', .28, '#04202e', 1.2, 90, along=row)
    p.word('OCEAN MARS', p.w / 2, 521, 158, 'techb', '#f2fdff', 'center', .06, '#27b7e6', 5.5, 34)
    p.lines('Mars as if its old sea were back. Heights are real,\nmeasured by laser from orbit. The water, the green\nand the ice are imagined.', 24, 540, 14.5, color='#dff3fb')
    for i, (a, b) in enumerate((('36%', 'of the planet under water'), ('20,400 ft', 'deepest water, on the far side'), ('6,560 ft', 'below zero height: the level of this sea'))):
        x = 200 + i * 80; p.mark([(x - 5, 533), (x - 5, 562)], rgba(cyan, 120), .3); p.word(a, x, 543, 30, 'techb', cyan); p.lines(b.replace(', ', ',\n').replace('planet ', 'planet\n').replace('height: ', 'height:\n'), x, 552, 12.5, color='#dff3fb')
    stops = ['#061e4a', '#0b3a74', '#115a96', '#1c86b8', '#6fe0dc', '#5f8a3c', '#b96a3d', '#8c4128', '#8a5a48', '#fbf6f0']
    for i, c in enumerate(stops):
        p.panel([(24 + i * 14, 574), (38.1 + i * 14, 578)], c)
    for x, s in ((24, 'deep water'), (94, 'shore'), (164, 'high ground')):
        p.word(s, x, 584.2, 10.5, color=soft, align={24: 'left', 94: 'center', 164: 'right'}[x])
    p.small('{by} Heights: Mars Global Surveyor, Mars Orbiter Laser Altimeter (NASA, PDS Geosciences Node). Seen from above 14° N, 72° W. Hills are steepened nine times so they show.', 24, 590, p.w - 48)
    p.finish([grid, air, glint, light, ice, green, land, sea], out, say)


# --- PS-8 ------------------------------------------------------------------------------------------------------------
def city(say, out):
    g = ROOT / 'city.gpkg'; b = vector(g, 'buildings', 'Buildings'); prj = begin('Manhattan in neon', 26918); field = QgsProperty.fromField
    def look(edge):
        s = QgsFillSymbol(); s.deleteSymbolLayer(0); f = QgsSimpleFillSymbolLayer(); f.setDataDefinedProperty(D.PropertyFillColor, field('fill'))
        if edge:
            f.setDataDefinedProperty(D.PropertyStrokeColor, field('edge')); f.setStrokeWidth(edge); f.setPenJoinStyle(Qt.PenJoinStyle.RoundJoin)
        else:
            f.setStrokeStyle(Qt.PenStyle.NoPen)
        s.appendSymbolLayer(f); return s
    by(b, 'part', [('wall', look(.05), 'Wall'), ('window', look(0), 'Window, for looks'), ('roof', look(.11), 'Roof')]); shore = vector(g, 'shore', 'Shore'); s = QgsFillSymbol(); s.deleteSymbolLayer(0)
    for w, a in ((9, 14), (5.5, 22), (3, 38), (1.5, 70)):
        e = QgsSimpleLineSymbolLayer(QColor(25, 227, 255, a), w); e.setPenJoinStyle(Qt.PenJoinStyle.RoundJoin); s.appendSymbolLayer(e)
    s.appendSymbolLayer(QgsSimpleFillSymbolLayer(QColor('#0b0722'), Qt.BrushStyle.SolidPattern, QColor('#7df3ff'), Qt.PenStyle.SolidLine, .35)); shore.setRenderer(QgsSingleSymbolRenderer(s))
    water = vector(g, 'water', 'Grid, 250 m'); rules(water, [('1 km', '"km" = 1', line('60,110,255,95', .26)), ('250 m', '"km" = 0', line('60,90,220,48', .12))]); scale = 10700
    p = Page(prj, 'PS-8', 'Manhattan', 'city', -2875, 5530, scale, '#05030f'); at = {f['name']: (*p.page(f.geometry().asPoint().x(), f.geometry().asPoint().y()), f['height']) for f in vector(g, 'names', 'x').getFeatures()}
    for n, x, y in (('Central Park Tower', 46, 18), ('30 Hudson Yards', 12, 98), ('Empire State Building', 12, 182), ('Flatiron Building', 12, 246), ('Washington Square', 12, 318), ('One World Trade Center', 12, 392), ('432 Park Avenue', 346, 18), ('One Vanderbilt', 372, 62), ('Chrysler Building', 384, 104), ('United Nations', 394, 146), ('Woolworth Building', 352, 424), ('Brooklyn Bridge', 362, 456)):
        a, c, h = at[n]; left = x < 200; end = x + (0 if left else 0); wide = p.word(n, x, y, 13.5, 'techb', '#ffffff', glow='#05030f', halo=1.5, strong=150)
        if h and n not in ('Washington Square', 'Brooklyn Bridge'):
            p.word(f'{math.floor(h / .3048 / 10 + .5) * 10:,.0f} ft', x, y + 6, 11.5, 'tech', '#ff9bd2', glow='#05030f', halo=1.3, strong=150)
        q = (x + wide + 2, y - 1.8) if left else (x - 2, y - 1.8); p.mark([q, (q[0] + (6 if left else -6), q[1]), (a, c)], rgba('#7df3ff', 220), .24, '#05030f', 90); p.disc(a, c, .9, '#ffffff')
    p.panel([(0, 520), (p.w, p.h)], rgba('#05030f', 242)); p.mark([(0, 520), (p.w, 520)], '#ff2fd0', .5, '#ff2fd0', 40)
    p.word('MANHATTAN', p.w / 2, 560, 136, 'techb', '#fff4fd', 'center', .10, '#ff2fd0', 5.2, 40)
    p.lines('Every building from the Battery to Central Park, drawn at\nits real height. The taller, the brighter.', 24, 574, 13.5, color='#e9e2ff')
    for i, (a, b_) in enumerate((('21,300', 'buildings'), ('1,550 ft', 'the tallest roof here'), ('5 miles', 'from end to end'))):
        x = 236 + i * 70; p.mark([(x - 5, 568), (x - 5, 587)], rgba('#7df3ff', 130), .3); p.word(a, x, 576.5, 25, 'techb', '#7df3ff'); p.word(b_, x, 584.5, 12, color='#e9e2ff')
    p.small('{by} Buildings and shoreline: City of New York, NYC Open Data. Seen from the southwest, 38 degrees above the ground, so distances up the page are shortened. Heights are roofs, without spires. The lit windows are made up.', 24, 592.5, p.w - 48)
    p.finish([b, shore, water], out, say)


# --- PS-9 ------------------------------------------------------------------------------------------------------------
ICE = [(650, '#1b6fd0'), (1100, '#1f9be8'), (1600, '#25cdf2'), (2100, '#8cf0ff'), (2600, '#f2ffff')]


def canyon(say, out):
    g = ROOT / 'canyon.gpkg'; prj = begin('Grand Canyon hologram'); shade = f"ramp_color(create_ramp(map({', '.join(f'{(v - 650) / 1950:.4f}, {chr(39)}{c}{chr(39)}' for v, c in ICE)})), (\"height\" - 650) / 1950)"
    def glow(width, alpha):
        s = QgsLineSymbol(); s.deleteSymbolLayer(0)
        for w, a in ((width * 4.5, alpha * .16), (width, alpha)):
            e = QgsSimpleLineSymbolLayer(QColor('#25cdf2'), w); e.setDataDefinedProperty(D.PropertyStrokeColor, QgsProperty.fromExpression(f"set_color_part({shade}, 'alpha', {round(a)})")); s.appendSymbolLayer(e)
        return s
    seen = vector(g, 'seen', 'Height lines in view'); rules(seen, [('every 100 m', '"hundred" = 1', glow(.26, 255)), ('every 25 m', '"hundred" = 0', glow(.12, 175))]); hid = vector(g, 'hidden', 'Height lines behind the ground'); rules(hid, [('every 100 m', '"hundred" = 1', line('37,150,242,34', .12))])
    river = vector(g, 'river', 'Colorado River'); s = QgsLineSymbol(); s.deleteSymbolLayer(0); [s.appendSymbolLayer(QgsSimpleLineSymbolLayer(QColor(255, k, 80, a), w)) for k, a, w in ((176, 40, 3.4), (176, 90, 1.8), (214, 255, .7))]; rules(river, [('In view', '"hundred" = 0', s), ('Behind the walls', '"hundred" = 1', line('255,176,64,120', .45, dash='1.4;1.2'))])
    block = vector(g, 'block', 'Edge of the block'); rules(block, [('Floor', '"kind" = \'floor\'', line('37,140,242,70', .14)), ('Cut', '"kind" = \'cut\'', line('37,205,242,72', .12)), ('Edge', '"kind" = \'edge\'', line('#8cf0ff', .4))]); scale = 60500
    p = Page(prj, 'PS-9', 'Grand Canyon', 'canyon', -304.8 / 1000 * scale, 15300, scale, '#02070d', wide=True); c, soft = '#8cf0ff', '#6fb7cc'; W, H = p.w, p.h
    for x, y, i, j in ((14, 14, 1, 1), (W - 14, 14, -1, 1), (14, H - 14, 1, -1), (W - 14, H - 14, -1, -1)):
        p.mark([(x, y + 22 * j), (x, y), (x + 22 * i, y)], c, .7, c, 40)
    for i in range(1, 60):
        x = 36 + (W - 72) * i / 60; p.mark([(x, 14), (x, 16.5 if i % 5 else 19)], rgba(c, 120), .18); p.mark([(x, H - 14), (x, H - (16.5 if i % 5 else 19))], rgba(c, 120), .18)
    q = {f['name']: (*p.page(f.geometry().asPoint().x(), f.geometry().asPoint().y()), f['height'], f['lat'], f['lon']) for f in vector(g, 'places', 'x').getFeatures()}
    for n, up, dx in (('Bright Angel Point', 34, 6), ('Shiva Temple', 62, -10), ('Isis Temple', 44, 12), ('Phantom Ranch', 86, 30), ('Grand Canyon Village', 40, 22), ('Hermits Rest', 34, -14), ('Point Sublime', 44, -10), ('Tower of Ra', 60, -22), ('Hopi Point', 62, 4), ('Mather Point', 30, 40), ('Confucius Temple', 54, -4)):
        x, y, h, la, lo = q[n]; u, v = x + dx, y - up; p.mark([(x, y), (u, v), (u + 44, v)], rgba('#ffffff', 215), .24, '#02070d', 130); p.disc(x, y, 1.9, '0,0,0,0', '#ffffff', .35, 28); p.disc(x, y, .6, '#ffffff', n=16)
        p.word(n.upper(), u + .8, v - 1.7, 11.5, 'techb', '#ffffff', space=.03, glow='#02070d', halo=1.4, strong=150); p.word(f'{round(h / .3048 / 10) * 10:,.0f} ft   {la:.3f} N  {-lo:.3f} W', u + .8, v + 4.8, 9.2, 'tech', c, glow='#02070d', halo=1.2, strong=150)
    p.word('GRAND', 26, 58, 92, 'techb', '#eafcff', space=.05, glow='#25cdf2', halo=5, strong=38); p.word('CANYON', 26, 96, 92, 'techb', '#eafcff', space=.05, glow='#25cdf2', halo=5, strong=38)
    p.lines('A block of the canyon 14.7 miles wide, built from height lines alone.\nWhat stands behind the ground is drawn faintly.', 27, 108, 12.5, color='#cdeef8'); x = W - 138
    for i, (a, b) in enumerate((('6,230 ft', 'from the lowest to the highest ground'), ('82 ft', 'between two lines (25 m)'), ('36.125 N  112.139 W', 'center of the block'))):
        y = 40 + i * 24; p.mark([(x - 5, y - 11), (x - 5, y + 8)], rgba(c, 130), .3); p.word(a, x, y, 22, 'techb', c); p.word(b, x, y + 7.2, 11, color='#cdeef8')
    n = 60; x, y0, y1 = W - 34, H - 40, H - 130
    for i in range(n):
        v = 650 + 1950 * (i + .5) / n; (a, e), (b, f) = next((ICE[k], ICE[k + 1]) for k in range(4) if v <= ICE[k + 1][0]); k = (v - a) / (b - a); e, f = QColor(e), QColor(f); yy = y0 + (y1 - y0) * i / n; p.mark([(x - 6, yy), (x, yy)], QColor(*(round(getattr(e, m)() * (1 - k) + getattr(f, m)() * k) for m in ('red', 'green', 'blue'))).name(), .55)
    for ft in (3000, 4000, 5000, 6000, 7000, 8000):
        yy = y0 + (y1 - y0) * (ft * .3048 - 650) / 1950; p.mark([(x + 1, yy), (x + 3, yy)], c, .25); p.word(f'{ft:,}', x - 8, yy + 1.4, 9, color='#cdeef8', align='right')
    p.word('HEIGHT, FEET', x, y1 - 5, 9, 'techb', c, 'right', .06); p.mark([(27, H - 52), (43, H - 52)], '#ffd08a', .7, '#ffb040', 70); p.word('Colorado River (dashed: behind the walls)', 47, H - 50.4, 11, color='#ffe2b4')
    p.small('{by} Terrain: USGS 3D Elevation Program. River and place names: © OpenStreetMap contributors (ODbL). Seen from the south-southwest, 36 degrees above the ground. Heights are stretched 1.55 times.', 27, H - 40, 210, h=20)
    p.finish([river, seen, hid, block], out, say)


# --- PS-10 -----------------------------------------------------------------------------------------------------------
def wasatch(say, out):
    g = ROOT / 'wasatch_neon.gpkg'; prj = begin('The Wasatch in neon'); field = QgsProperty.fromField; ground = vector(g, 'ground', 'Ground, squares of 400 m'); s = QgsFillSymbol(); s.deleteSymbolLayer(0); f = QgsSimpleFillSymbolLayer(); f.setDataDefinedProperty(D.PropertyFillColor, field('fill')); f.setDataDefinedProperty(D.PropertyStrokeColor, field('edge')); f.setDataDefinedProperty(D.PropertyStrokeWidth, field('width')); f.setPenJoinStyle(Qt.PenJoinStyle.RoundJoin); s.appendSymbolLayer(f); ground.setRenderer(QgsSingleSymbolRenderer(s))
    sky = vector(g, 'sky', 'Sky and sun'); s = QgsFillSymbol(); s.deleteSymbolLayer(0); f = QgsSimpleFillSymbolLayer(); f.setStrokeStyle(Qt.PenStyle.NoPen); f.setDataDefinedProperty(D.PropertyFillColor, field('fill')); s.appendSymbolLayer(f); sky.setRenderer(QgsSingleSymbolRenderer(s)); stars = vector(g, 'stars', 'Stars, for looks'); m = QgsMarkerSymbol.createSimple({'name': 'circle', 'color': '#ffffff', 'outline_style': 'no'}); m.symbolLayer(0).setDataDefinedProperty(D.PropertySize, field('size')); stars.setRenderer(QgsSingleSymbolRenderer(m))
    p = Page(prj, 'PS-10', 'Wasatch', 'wasatch', 0, 609.6, 1000, '#0a0526'); chrome = QgsFillSymbol(); chrome.deleteSymbolLayer(0)
    for w, c in ((9, '255,47,208,30'), (5.5, '255,47,208,60'), (2.6, '#ff2fd0'), (1.3, '#1a0540')):
        e = QgsSimpleLineSymbolLayer(QColor(*map(int, c.split(','))) if ',' in c else QColor(c), w); e.setPenJoinStyle(Qt.PenJoinStyle.RoundJoin); chrome.appendSymbolLayer(e)
    ramp = QgsGradientColorRamp(QColor('#fff6b8'), QColor('#f3fbff'), False, [QgsGradientStop(.18, QColor('#ffb347')), QgsGradientStop(.40, QColor('#c2347e')), QgsGradientStop(.485, QColor('#3a0d5e')), QgsGradientStop(.50, QColor('#ffffff')), QgsGradientStop(.68, QColor('#7fe6ff')), QgsGradientStop(.90, QColor('#2f7be0'))]); b = QgsGradientFillSymbolLayer(); b.setGradientColorType(Qgis.GradientColorSource.ColorRamp); b.setColorRamp(ramp); b.setReferencePoint1(QPointF(.5, 1)); b.setReferencePoint2(QPointF(.5, 0)); chrome.appendSymbolLayer(b)
    p.word('WASATCH', p.w / 2 - 3, 90, 186, 'black', '#ffffff', 'center', .035, table='chrome', squeeze=.92); p.word('Utah', 372, 122, 150, 'brush', '#ffe9fb', 'center', 0, '#ff2fd0', 3.6, 90, turn=9)
    q = {f['name']: (*p.page(f.geometry().asPoint().x(), f.geometry().asPoint().y()), f['height']) for f in vector(g, 'peaks', 'x').getFeatures()}
    for n, up, dx in (('Box Elder Peak', 20, -14), ('Mount Timpanogos', 34, -22), ('Cascade Mountain', 22, -14), ('Provo Peak', 34, -20)):
        x, y, h = q[n]; u, v = x + dx, y - up; h = 11752 if n == 'Mount Timpanogos' else h / .3048; p.mark([(x, y - 1), (x, v + 8)], '#ffffff', .3, '#1a0540', 120); p.word(n, max(u, 10), v, 14, 'techb', '#ffffff', glow='#1a0540', halo=1.7, strong=170); p.word(f'{h:,.0f} ft', max(u, 10), v + 6.4, 12, 'tech', '#fff2b0', glow='#1a0540', halo=1.6, strong=170)
    p.panel([(0, 548), (p.w, p.h)], rgba('#0a0526', 224)); p.mark([(0, 548), (p.w, 548)], '#19e3ff', .6, '#19e3ff', 60)
    p.lines('The Wasatch Range at sunup, seen from\nabove Utah Lake. Every square is 400 m\nof real ground. The flat part is the lake\nand the valley.', 24, 558, 13, color='#e6fbff')
    for i, (a, b_) in enumerate((('9,000', 'squares of ground'), ('4,900 ft', 'above the lake: your eye'), ('3 times', 'steeper than in real life'))):
        x = 182 + i * 88; p.mark([(x - 5, 554), (x - 5, 578)], rgba('#ff2fd0', 170), .4); p.word(a, x, 565, 29, 'techb', '#ff8fe4', glow='#ff2fd0', halo=1.6, strong=40); p.word(b_, x, 574, 12, color='#e6fbff')
    p.small('{by} Terrain: USGS 3D Elevation Program. Names: © OpenStreetMap contributors (ODbL). A view, not a map to measure on: near things are larger. Sun and stars are for looks.', 24, 591, p.w - 48)
    p.finish([ground, sky, stars], out, say, chrome)


# --- PS-11 -----------------------------------------------------------------------------------------------------------
SEPIA, PAPER = '#33241a', '#ead9b4'


def saltlake(say, out):
    g = ROOT / 'saltlake.gpkg'; prj = begin('Great Salt Lake, in the old style'); field = QgsProperty.fromField; ink = '51,36,26'
    paper = tint(ROOT / 'saltlake_paper.tif', [(0, '#c9ad7a'), (90, '#e2cd9f'), (170, '#eddcb8'), (255, '#f4e9cd')], 'Paper', unit='')
    h = vector(g, 'hachures', 'Slopes'); s = QgsLineSymbol.createSimple({'color': ink + ',235', 'capstyle': 'flat'}); s.symbolLayer(0).setDataDefinedProperty(D.PropertyStrokeWidth, field('width')); h.setRenderer(QgsSingleSymbolRenderer(s))
    lake = vector(g, 'lake', 'Great Salt Lake'); lake.setRenderer(QgsSingleSymbolRenderer(fill('#dfe0c8', SEPIA, .38))); wash = vector(g, 'wash', 'Hand tint along the shore'); wash.setRenderer(QgsSingleSymbolRenderer(fill('96,150,160,105')))
    ripple = vector(g, 'ripples', 'Lines along the shore'); s = QgsFillSymbol(); s.deleteSymbolLayer(0); e = QgsSimpleLineSymbolLayer(QColor(46, 70, 84, 215), .11); s.appendSymbolLayer(e); ripple.setRenderer(QgsSingleSymbolRenderer(s))
    river = vector(g, 'rivers', 'Rivers'); river.setRenderer(QgsSingleSymbolRenderer(line('46,70,84,235', .42))); rail = vector(g, 'rails', 'Railroads'); s = line(ink + ',230', .3); t = QgsLineSymbol.createSimple({'color': ink + ',230', 'width': '1.5', 'line_style': 'solid', 'use_custom_dash': '1', 'customdash': '0.18;1.9', 'capstyle': 'flat'}); s.appendSymbolLayer(t.symbolLayer(0).clone()); rail.setRenderer(QgsSingleSymbolRenderer(s))
    county = vector(g, 'counties', 'Counties'); looks = []
    for n, c in (('Box Elder', '196,110,96'), ('Cache', '214,170,70'), ('Weber', '110,140,90'), ('Morgan', '196,110,96'), ('Davis', '214,170,70'), ('Salt Lake', '196,110,96'), ('Tooele', '110,140,90'), ('Utah', '214,170,70')):
        s = QgsFillSymbol(); s.deleteSymbolLayer(0); a = QgsSimpleLineSymbolLayer(QColor(*map(int, c.split(',')), 92), 3.4); a.setOffset(1.7); s.appendSymbolLayer(a); b = QgsSimpleLineSymbolLayer(QColor(51, 36, 26, 200), .28); b.setUseCustomDashPattern(True); b.setCustomDashVector([2.4, 1.2, .5, 1.2]); s.appendSymbolLayer(b); looks.append((n, s, n + ' County'))
    by(county, 'name', looks); scale = 300000; p = Page(prj, 'PS-11', 'Great Salt Lake', 'saltlake', 313920, 4657000, scale, PAPER); L, T, R, B = 30, 122, p.w - 30, 574
    for q in (((0, 0), (p.w, T)), ((0, B), (p.w, p.h)), ((0, T), (L, B)), ((R, T), (p.w, B))):       # the margin
        p.panel(q, '237,221,186,255')
    def word(s, x, y, size, font='italic', align='center', **more):
        more.setdefault('glow', '#ecdcb7'); p.word(s, x, y, size, font, SEPIA, align, halo=more.pop('halo', 1.25), strong=more.pop('strong', 175), **more)
    def at(s, lon, lat, size, font='italic', align='center', dx=0, dy=0, **more):
        x, y = p.spot(lon, lat); word(s, x + dx, y + dy, size, font, align, **more)
    def bend(s, pts, size, font='italic', space=.3, **more):
        """Letters along a smooth curve through three places."""
        a, b, c = (p.spot(*q) for q in pts); m = (2 * b[0] - (a[0] + c[0]) / 2, 2 * b[1] - (a[1] + c[1]) / 2); word(s, 0, 0, size, font, along=[tuple((1 - t) ** 2 * a[i] + 2 * t * (1 - t) * m[i] + t * t * c[i] for i in (0, 1)) for t in (k / 60 for k in range(61))], space=space, **more)
    bend('GREAT SALT LAKE', ((-112.90, 41.45), (-112.56, 41.12), (-112.27, 40.76)), 38, 'romanb', .34, strong=120)
    for s, pts, size in (('Wasatch Mountains', ((-111.90, 41.66), (-111.86, 41.52), (-111.87, 41.36)), 20), ('Wasatch Mountains', ((-111.80, 41.10), (-111.79, 40.96), (-111.75, 40.80)), 20), ('Oquirrh Mountains', ((-112.20, 40.715), (-112.195, 40.645), (-112.19, 40.575)), 13.5), ('Stansbury Mountains', ((-112.66, 40.70), (-112.635, 40.62), (-112.62, 40.55)), 13.5), ('Promontory Mountains', ((-112.56, 41.60), (-112.49, 41.43), (-112.42, 41.27)), 16), ('Lakeside Mountains', ((-112.92, 41.12), (-112.84, 41.02), (-112.79, 40.90)), 15), ('Great Salt Lake Desert', ((-113.045, 41.19), (-113.03, 41.02), (-113.005, 40.85)), 18)):
        bend(s, pts, size, 'script' if size > 18 else 'italic', .16, strong=200, halo=1.5)
    for s, lon, lat, size in (('Antelope\nIsland', -112.215, 40.965, 13), ('Fremont\nIsland', -112.345, 41.17, 11), ('Stansbury\nIsland', -112.505, 40.84, 12), ('Carrington I.', -112.575, 41.035, 10), ('Gunnison I.', -112.85, 41.37, 10), ('Gunnison Bay', -112.70, 41.395, 14), ('Bear River\nBay', -112.29, 41.36, 12), ('Farmington\nBay', -112.06, 40.945, 11), ('Gilbert Bay', -112.40, 41.045, 14)):
        x, y = p.spot(lon, lat)
        for i, l in enumerate(s.split('\n')):
            word(l, x, y + i * size * .42, size)
    for s, lon, lat, side, size in (('SALT LAKE', -111.891, 40.761, 'right', 16), ('OGDEN', -111.974, 41.223, 'right', 15), ('Brigham City', -112.015, 41.510, 'right', 12.5), ('Tooele', -112.298, 40.531, 'left', 12.5), ('Grantsville', -112.464, 40.600, 'down', 12.5), ('Bountiful', -111.881, 40.889, 'right', 12.5), ('Farmington', -111.887, 40.981, 'right', 12.5), ('Corinne', -112.110, 41.551, 'left', 12.5), ('Willard', -112.036, 41.409, 'right', 12.5), ('Huntsville', -111.770, 41.261, 'down', 12.5), ('Kaysville', -111.939, 41.035, 'right', 12.5)):
        x, y = p.spot(lon, lat); big = s.isupper(); p.disc(x, y, 1.5 if big else 1.05, PAPER, SEPIA, .4); big and p.disc(x, y, .6, SEPIA); word(s, x + {'right': 3, 'left': -3, 'down': 0}[side], y + {'down': 5.6}.get(side, 1.6), size, 'romanb' if big else 'roman', {'right': 'left', 'left': 'right', 'down': 'center'}[side], space=.04 if big else .01)
    x, y = p.spot(-111.891, 40.761); word('CITY', x + 3, y + 7.6, 16, 'romanb', 'left', space=.04)
    x, y = p.spot(-112.548, 41.618); p.disc(x, y, 1.3, SEPIA); p.lines('Promontory Summit\nthe last spike, May 10, 1869', x - 3, y - 4.5, 12, font='italic', color=SEPIA, align='right', glow='#ecdcb7', halo=1.25, strong=175)
    for s, lon, lat, turn, size in (('Bear River', -112.155, 41.62, -62, 12), ('Weber River', -112.09, 41.165, 24, 11), ('Jordan River', -111.945, 40.70, 88, 11)):
        x, y = p.spot(lon, lat); word(s, x, y, size, 'italic', turn=turn)
    for s, lon, lat in (('BOX ELDER COUNTY', -112.28, 41.685), ('TOOELE COUNTY', -112.42, 40.645), ('DAVIS CO.', -111.83, 41.065), ('WEBER CO.', -111.90, 41.335), ('SALT LAKE CO.', -111.96, 40.62)):
        at(s, lon, lat, 11, 'roman', space=.22)
    # the frame, with a mark every five minutes of latitude and longitude
    for d, w in ((0, .9), (2.2, .25), (6.4, .25), (8.0, .5)):
        p.mark([(L - d, T - d), (R + d, T - d), (R + d, B + d), (L - d, B + d), (L - d, T - d)], SEPIA, w)
    back = QgsCoordinateTransform(prj.crs(), QgsCoordinateReferenceSystem('EPSG:4326'), prj); ground = lambda x, y: back.transform(QgsPointXY(313920 + x * scale / 1000, 4657000 - y * scale / 1000))
    for axis, fixed, lo, hi, outer in (('x', T, L, R, -1), ('x', B, L, R, 1), ('y', L, T, B, -1), ('y', R, T, B, 1)):
        n = 900; at_ = [lo + (hi - lo) * i / n for i in range(n + 1)]; v = [(ground(k, fixed).x() if axis == 'x' else ground(fixed, k).y()) * 12 for k in at_]; cross = [(lo, math.floor(min(v[0], v[-1]) if axis == 'x' else v[0]))]
        for a, b, c, d in zip(at_, at_[1:], v, v[1:]):
            if math.floor(c) != math.floor(d):
                m = max(math.floor(c), math.floor(d)); k = a + (b - a) * (m - c) / (d - c); cross.append((k, m))
                if m % 6 == 0:
                    deg = f'{abs(m) // 12}°' + ("30'" if m % 12 else ''); (p.word(deg, k, fixed + outer * 10.5 + (3.6 if outer > 0 else 0), 11, 'roman', SEPIA, 'center') if axis == 'x' else p.word(deg, fixed + outer * 10.5, k + 1.4, 11, 'roman', SEPIA, 'right' if outer < 0 else 'left')) if lo + 8 < k < hi - 8 else None
        cross.append((hi, 0))
        for i, ((a, m), (b, _)) in enumerate(zip(cross, cross[1:])):
            if i % 2 == 0:
                u0, u1 = fixed + outer * 2.2, fixed + outer * 6.4; p.panel(((a, u0), (b, u1)) if axis == 'x' else ((u0, a), (u1, b)), SEPIA)
    # title
    word('Map of the', p.w / 2, 30, 30, 'script'); p.word('GREAT SALT LAKE', p.w / 2 + .9, 62.9, 88, 'romanb', '196,110,96,170', 'center', .05); p.word('GREAT SALT LAKE', p.w / 2, 62, 88, 'romanb', SEPIA, 'center', .05); word('and the Mountains around it', p.w / 2, 79, 32, 'script'); word('UTAH: HOME OF BRINE SHRIMP, BISON AND GULLS', p.w / 2, 92, 14, 'roman', space=.24)
    for side in (-1, 1):
        x = p.w / 2 + side * 62; p.mark([(x, 26.5), (x + side * 112, 26.5)], SEPIA, .6); p.mark([(x, 28.3), (x + side * 112, 28.3)], SEPIA, .2)
        for k in (0, 112):
            c = x + side * k; p.panel([(c - 2.4, 27.4), (c, 25), (c + 2.4, 27.4), (c, 29.8)], SEPIA)
        x = p.w / 2 + side * 118; p.mark([(x, 75.5), (x + side * 66, 75.5)], SEPIA, .4); p.panel([(x - 1.8, 75.5), (x, 73.7), (x + 1.8, 75.5), (x, 77.3)], SEPIA)
    # compass rose
    x, y, r = 78, 502, 30
    for k, w in ((r * .62, .5), (r * .58, .2), (r * .30, .2)):
        p.disc(x, y, k, '0,0,0,0', SEPIA, w)
    for n, long, wide in ((16, .55, .10), (8, .74, .13), (4, 1.0, .16)):
        for i in range(n):
            if n == 4 or i % 2:
                a = 2 * math.pi * i / n; tip = (x + r * long * math.sin(a), y - r * long * math.cos(a)); s_, c_ = math.sin(a + math.pi / 4), math.cos(a + math.pi / 4); z = r * wide
                p.panel([(x, y), tip, (x + z * s_, y - z * c_)], SEPIA, SEPIA, .2); s_, c_ = math.sin(a - math.pi / 4), math.cos(a - math.pi / 4); p.panel([(x, y), tip, (x + z * s_, y - z * c_)], '#f1e4c4', SEPIA, .2)
    word('N', x, y - r - 2.5, 26, 'romanb')
    # scale
    x, y, mile = 46, 562, 1609.344 / scale * 1000; p.panel(((x - 8, y - 15), (x + 20 * mile + 8, y + 6)), '237,221,186,235', SEPIA, .3)
    for i in range(4):
        p.panel(((x + i * 5 * mile, y - 4), (x + (i + 1) * 5 * mile, y - 1.6)), SEPIA if i % 2 == 0 else '#f1e4c4', SEPIA, .25)
    for i in range(5):
        p.word(str(i * 5), x + i * 5 * mile, y + 3, 10, 'roman', SEPIA, 'center')
    p.word('Miles', x + 10 * mile, y - 7.5, 14, 'script', SEPIA, 'center')
    p.small('{by} A new map in the style of the 1800s, not an old one. Slopes: strokes run downhill and grow heavier with steepness, from USGS 3D Elevation Program heights. The lake is drawn at its average size, about 1,700 square miles; it is smaller now. Rivers and railroads of today: © OpenStreetMap contributors (ODbL). Counties: U.S. Census Bureau.', 30, 592.5, p.w - 60, 7.6, '#5b4632', 'center', 12)
    p.finish([h, rail, river, ripple, wash, lake, county, paper], out, say)


# --- PS-12 -----------------------------------------------------------------------------------------------------------
def game(say, out):
    prj = begin('Utah as an 8-bit game'); r = QgsRasterLayer(str(ROOT / 'game.tif'), 'Utah, squares of 10.5 km'); r.resampleFilter().setZoomedInResampler(None); p = Page(prj, 'PS-12', '8-bit Utah', 'game', 198000, 4684500, 504000 / .4572, '#101426')
    p.small('{by} Every square is 6.5 miles of real ground. Land cover: USGS NLCD 2021. Heights: USGS 3D Elevation Program. Roads and state line: U.S. Census Bureau. Rivers: Natural Earth.', 14, 598.6, p.w - 28, 8.2, '#c0cbdc', 'center', 8)
    p.finish([r], out, say)


ALL.update({'PS-7': mars, 'PS-8': city, 'PS-9': canyon, 'PS-10': wasatch, 'PS-11': saltlake, 'PS-12': game})
