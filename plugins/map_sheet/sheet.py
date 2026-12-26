"""Draws an engineering map sheet: border, grid, map, legend, notes, location map, revisions, seal space and title block.

Everything is placed in millimeters. The side panel is filled from the bottom (the title block) and the top
(title, legend), and the notes take what is left, so any subject fits.
"""
import math
from dataclasses import dataclass, field

from qgis.core import (Qgis, QgsBasicNumericFormat, QgsColorRampLegendNodeSettings, QgsRasterBandStats, QgsCentroidFillSymbolLayer, QgsMarkerSymbol, QgsPointXY, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFillSymbol, QgsLayerTree, QgsLayoutExporter, QgsLayoutItemLabel, QgsLayoutItemLegend,
                       QgsLayoutItemElevationProfile, QgsLayoutItemMap, QgsLayoutItemMapGrid, QgsLayoutItemPicture, QgsLayoutItemScaleBar, QgsLayoutItemShape, QgsLayoutPoint,
                       QgsLayoutSize, QgsLegendStyle, QgsLineSymbol, QgsMapLayerLegendUtils, QgsPrintLayout, QgsRasterLayer, QgsRectangle, QgsTextFormat, QgsTextBufferSettings, QgsUnitTypes)
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor, QFont

PAPER = {'ANSI A (11 × 8.5 in)': (279.4, 215.9), 'ANSI B (17 × 11 in)': (431.8, 279.4), 'ANSI D (34 × 22 in)': (863.6, 558.8),
         'A4': (297, 210), 'A3': (420, 297), 'A1': (841, 594)}
SCALES = [n * 10 ** e for e in range(1, 7) for n in (1, 1.25, 1.5, 2, 2.5, 3, 4, 5, 6, 7.5, 8)]
FEET_SCALES = [12 * n * 10 ** e for e in range(1, 6) for n in (1, 1.5, 2, 3, 4, 5, 6, 8)]          # 1 inch = 10, 15, 20 ... ft
INK, SOFT, LINE = '#1a1a1a', '#555555', '#1a1a1a'
NORTH = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 60"><path d="M20 4 32 44 20 36z" fill="#1a1a1a"/><path d="M20 4 8 44 20 36z" fill="#fff" stroke="#1a1a1a" '
         'stroke-width="1.600" stroke-linejoin="round"/><path d="M15 58V48l10 10V48" fill="none" stroke="#1a1a1a" stroke-width="2.200"/></svg>')


@dataclass
class Look:
    """A drawing style. The parts of a sheet stay the same: only where they are and how they look changes."""
    about: str
    paper: str = '#ffffff'
    panel: str = '#ffffff'
    ink: str = INK
    soft: str = SOFT
    line: str = LINE
    ground: str = '#ffffff'                              # under the map, where no layer covers it
    head: str = ''                                       # a colored band behind the title
    head_ink: str = '#ffffff'
    font: str = 'Open Sans'
    side: str = 'right'                                  # of the panel: right, left or below
    grid: str = 'ticks'                                  # ticks, lines, crosses or zebra
    grid_color: str = LINE
    base: str = ''                                       # what happens to photos and street maps: gray, faded, dark or blue
    capitals: bool = False
    border: float = 0.7
    double: bool = False                                 # a second thin border outside
    rules: bool = True                                   # lines between the parts of the panel


STYLES = {
    'Classic': Look('White sheet, panel on the right'),
    'Plan sheet': Look('Black and white, heavy border, grid crosses, capitals', capitals=True, base='gray', grid='crosses', border=1.1, double=True),
    'Blueprint': Look('White lines on blue', paper='#0d3b6e', panel='#0d3b6e', ink='#ffffff', soft='#b9d3ee', line='#dbe9f7', ground='#0d3b6e', grid='lines', grid_color='#6f9ccb', base='blue', capitals=True, double=True),
    'Topographic': Look('Cream paper, striped frame, title strip below', paper='#fbf7ea', panel='#fbf7ea', ink='#2b2118', soft='#7a6a55', line='#5c4a34', side='below', grid='zebra', grid_color='#8a6b43', border=0.35),
    'Flood study': Look('Navy title band, gray background map', head='#12355b', ink='#1b2733', soft='#56697d', line='#12355b', base='gray', border=0.9),
    'Model output': Look('Dark gray panel on the left, for aerial photos', paper='#2b2f33', panel='#2b2f33', ink='#f3f4f5', soft='#a9b1b8', line='#6b747c', side='left', grid_color='#ffffff', border=0.5),
    'Night operations': Look('Black, with a darkened background map', paper='#0b0f14', panel='#10161d', ink='#e9f1f7', soft='#7f93a5', line='#2f4152', ground='#0b0f14', head='#f2b705', head_ink='#10161d', grid='lines', grid_color='#243646', base='dark', border=0.5),
    'Report figure': Look('No boxes, one red accent, for reports', side='left', ink='#111111', soft='#6b6b6b', line='#d5d5d5', head='', base='faded', border=0, rules=False),
}


@dataclass
class Sheet:
    """What the sheet says. Empty parts are left out."""
    title: str
    subtitle: str = ''
    project: str = ''
    author: str = ''
    date: str = ''
    number: str = '1'
    status: str = ''                                     # for example "For information only"
    notes: list = field(default_factory=list)
    sources: list = field(default_factory=list)
    revisions: list = field(default_factory=list)        # (number, date, what changed)
    legend: list = field(default_factory=list)           # layers, or (layer, name on the sheet); empty: all visible ones
    facts: list = field(default_factory=list)            # (value, what it is): the numbers the map is about
    location: list = field(default_factory=list)         # layers for the small location map
    location_text: list = field(default_factory=list)    # what the location map shows
    section: tuple = ()                                  # (raster layer, line as QgsLineString, name, unit): the ground along a line
    vertical: str = ''                                   # the vertical datum
    seal: bool = True


class Builder:
    def __init__(self, project, sheet, extent, name=None, paper='ANSI B (17 × 11 in)', scale=None, layers=None, font=None, feet=True, style='Classic'):
        self.look = look = STYLES[style]; self.project, self.sheet, self.font, self.feet = project, sheet, font or look.font, feet
        self.w, self.h = PAPER[paper]
        self.k = min(max(self.h / 279.4, 0.78), 1.6)                 # everything grows with the paper
        self.layout = QgsPrintLayout(project); self.layout.initializeDefaults()
        self.layout.setName(name or sheet.title)
        self.layout.pageCollection().page(0).setPageSize(QgsLayoutSize(self.w, self.h))
        self.m = 8 * self.k; self.side = 92 * self.k; m, w, h = self.m, self.w - 2 * self.m, self.h - 2 * self.m
        self.x = m if look.side == 'left' else self.w - m - self.side; strip = 66 * self.k
        self.area = (m, m, w, h - strip) if look.side == 'below' else (m + self.side if look.side == 'left' else m, m, w - self.side, h)          # of the map
        if look.paper != '#ffffff':
            self.box(0, 0, self.w, self.h, 0, look.paper).setLocked(True)
        self.map = self._map(extent, scale, layers)
        if look.side == 'below':
            self._strip(m, self.h - m - strip, w, strip)
        else:
            self._panel()
        if look.border:
            self.box(m, m, w, h, look.border).setLocked(True)                                        # taps go through the border to the map
        if look.double:
            d = 2 * self.k; self.box(m - d, m - d, w + 2 * d, h + 2 * d, 0.2).setLocked(True)

    # --- small parts ----------------------------------------------------------------------------------------
    def caps(self, s):
        return s.upper() if self.look.capitals else s

    def put(self, item, x, y, w, h):
        self.layout.addLayoutItem(item)
        item.attemptMove(QgsLayoutPoint(x, y)); item.attemptResize(QgsLayoutSize(w, h))
        return item

    def box(self, x, y, w, h, line=0.25, fill=None, color=LINE):
        s = QgsLayoutItemShape(self.layout); s.setShapeType(QgsLayoutItemShape.Shape.Rectangle)
        s.setSymbol(QgsFillSymbol.createSimple({'color': self.look.panel if fill == '#ffffff' else fill or '255,255,255,0', 'style': 'solid' if fill else 'no', 'outline_color': self.look.line if color == LINE else color,
                                                'outline_width': str(line), 'outline_style': 'solid' if line else 'no', 'joinstyle': 'miter'}))
        return self.put(s, x, y, w, h)

    def style(self, size, bold=False, color=INK, italic=False):
        f = QgsTextFormat(); q = QFont(self.font); q.setBold(bold); q.setItalic(italic)
        f.setFont(q); f.setSize(size * self.k); f.setSizeUnit(Qgis.RenderUnit.Points); f.setColor(QColor({INK: self.look.ink, SOFT: self.look.soft, '#333333': self.look.soft if self.look.panel != '#ffffff' else '#333333'}.get(color, color))); f.setLineHeight(1.0)
        return f

    def text(self, s, x, y, w, h, size=7, bold=False, color=INK, center=False, middle=False, html=False):
        t = QgsLayoutItemLabel(self.layout); t.setText(s); t.setTextFormat(self.style(size, bold, color)); t.setMargin(0)
        if html:
            f = t.textFormat(); f.setAllowHtmlFormatting(True); t.setTextFormat(f)
        t.setHAlign(Qt.AlignmentFlag.AlignHCenter if center else Qt.AlignmentFlag.AlignLeft)
        t.setVAlign(Qt.AlignmentFlag.AlignVCenter if middle else Qt.AlignmentFlag.AlignTop)
        return self.put(t, x, y, w, h)

    def lines(self, s, w, size, bold=False):
        """How many lines a text will take."""
        from qgis.PyQt.QtGui import QFontMetricsF
        q = QFont(self.font); q.setPointSizeF(100); q.setBold(bold); fm = QFontMetricsF(q); mm = lambda t: fm.horizontalAdvance(t) / fm.height() * size * self.k * 0.3528 * 1.39
        n, now = 1, ''
        for word in s.split():
            if mm(now + ' ' + word) > w and now:
                n, now = n + 1, word
            else:
                now = (now + ' ' + word).strip()
        return n

    def paragraphs(self, items, x, y, w, size=6.2, mark=False):
        step = size * self.k * 0.3528 * 1.36
        for i, s in enumerate(items, 1):
            n = self.lines(s, w - (5 * self.k if mark else 0), size); h = n * step + 0.4
            if mark:
                self.text(f'{i}.', x, y, 5 * self.k, h, size)
            self.text(s, x + (5 * self.k if mark else 0), y, w - (5 * self.k if mark else 0), h + 1, size); y += h + 0.9 * self.k
        return y

    def heading(self, s, y):
        self.text(s.upper(), self.x + 4 * self.k, y, self.side - 8 * self.k, 4 * self.k, 6.6, True)
        return y + 4.8 * self.k

    def rule(self, y):
        if self.look.rules:
            self.box(self.x, y, self.side, 0.001, 0.25)

    # --- the map --------------------------------------------------------------------------------------------
    def _map(self, extent, scale, layers):
        m = QgsLayoutItemMap(self.layout); left, top, w, h = self.area; look = self.look
        if look.grid == 'zebra':                                                                # the striped frame and the numbers go around the map
            e = 7 * self.k; left, top, w, h = left + e, top + e, w - 2 * e, h - 2 * e
        if not look.border:
            left += 6 * self.k; w -= 6 * self.k
        self.area = (left, top, w, h)
        self.put(m, left, top, w, h); m.setId('Map'); m.setCrs(self.project.crs()); m.setBackgroundColor(QColor(look.ground))
        if layers:
            m.setLayers(layers); m.setKeepLayerSet(True)
        self._restyle(m, layers or self.project.layerTreeRoot().checkedLayers())
        m.zoomToExtent(extent)
        m.setScale(scale or next((s for s in (FEET_SCALES if self.feet else SCALES) if s >= m.scale()), m.scale()))
        size = m.extent().width() / m.scale() * 1000 / w                                       # map units per metre on the ground
        want = m.extent().width() / 5
        step = min((n * 10 ** e for e in range(-4, 7) for n in (1, 2, 5)), key=lambda s: abs(s - want))
        g = m.grid(); g.setEnabled(True); g.setIntervalX(step); g.setIntervalY(step)
        kind = QgsLayoutItemMapGrid.GridStyle; frame = QgsLayoutItemMapGrid.FrameStyle; zebra = look.grid == 'zebra'
        g.setStyle({'lines': kind.Solid, 'crosses': kind.Cross}.get(look.grid, kind.FrameAnnotationsOnly)); g.setCrossLength(2.5 * self.k)
        g.setLineSymbol(QgsLineSymbol.createSimple({'color': look.grid_color, 'width': '0.18' if look.grid == 'crosses' else '0.1'}))
        g.setFrameStyle(frame.Zebra if zebra else frame.InteriorTicks); g.setFrameWidth((1.4 if zebra else 2) * self.k); g.setFramePenSize(0.2 if zebra else 0.25); g.setFramePenColor(QColor(look.grid_color))
        g.setFrameFillColor1(QColor(look.panel)); g.setFrameFillColor2(QColor(look.grid_color))
        g.setAnnotationEnabled(True); g.setAnnotationPrecision(0 if step >= 1 else 3)
        ends = "map_get(item_variables('Map'), 'map_extent')"                                     # numbers near a corner would run into each other
        g.setAnnotationFormat(QgsLayoutItemMapGrid.AnnotationFormat.CustomFormat)
        g.setAnnotationExpression(f"with_variable('e', {ends}, with_variable('d', x_max(@e) - x_min(@e), if(if(@grid_axis = 'x', min(@grid_number - x_min(@e), x_max(@e) - @grid_number), "
                                  f"min(@grid_number - y_min(@e), y_max(@e) - @grid_number)) < 0.022 * @d, '', format_number(@grid_number, {0 if step >= 1 else 3}, omit_group_separators:=true))))")
        f = self.style(5.4, color='#333333' if look.panel == '#ffffff' or zebra else INK); b = QgsTextBufferSettings(); b.setEnabled(True); b.setSize(0.7); b.setColor(QColor(look.panel)); f.setBuffer(b); g.setAnnotationTextFormat(f)
        for s in ('Left', 'Right', 'Top', 'Bottom'):
            side = getattr(QgsLayoutItemMapGrid.BorderSide, s)
            g.setAnnotationPosition(QgsLayoutItemMapGrid.AnnotationPosition.OutsideMapFrame if zebra else QgsLayoutItemMapGrid.AnnotationPosition.InsideMapFrame, side)
            g.setAnnotationDirection(QgsLayoutItemMapGrid.AnnotationDirection.Vertical if s in ('Left', 'Right') else QgsLayoutItemMapGrid.AnnotationDirection.Horizontal, side)
        g.setAnnotationFrameDistance(0.8)
        m.setFrameEnabled(True); m.setFrameStrokeWidth(self._mm(0.35 if look.border else 0.2)); m.setFrameStrokeColor(QColor(look.line))
        self._scale_and_north(m)
        return m

    def _restyle(self, m, layers):
        """Photos and street maps take the colors of the style, on this sheet only: the project keeps its own."""
        from qgis.core import QgsMapLayerStyle
        look, changed = self.look.base, {}
        for layer in layers if look else ():
            if not isinstance(layer, QgsRasterLayer) or not (layer.providerType() == 'wms' or layer.bandCount() >= 3) or not layer.hueSaturationFilter():
                continue
            c = layer.clone(); hue, light = c.hueSaturationFilter(), c.brightnessFilter()
            if look == 'faded':
                hue.setSaturation(-55); light.setBrightness(35); light.setContrast(-20)
            else:
                hue.setGrayscaleMode(hue.GrayscaleMode.GrayscaleLuminosity)
            if look == 'gray':
                light.setBrightness(30); light.setContrast(-15)
            elif look in ('dark', 'blue'):
                hue.setInvertColors(True); light.setBrightness(-16 if look == 'dark' else 0); light.setContrast(0 if look == 'dark' else -27)
                if look == 'blue':
                    hue.setGrayscaleMode(hue.GrayscaleMode.GrayscaleOff); hue.setColorizeOn(True); hue.setColorizeColor(QColor('#1c62ad')); hue.setColorizeStrength(100)
            kept = QgsMapLayerStyle(); kept.readFromLayer(c); changed[layer.id()] = kept.xmlData()
        if changed:
            m.setKeepLayerStyles(True); m.setLayerStyleOverrides(changed)

    @staticmethod
    def _mm(v):
        from qgis.core import QgsLayoutMeasurement
        return QgsLayoutMeasurement(v)

    def _scale_and_north(self, m):
        k = self.k; w, h = 82 * k, (19 if self.feet else 15) * k; x, y = self.area[0] + 6 * k, self.area[1] + self.area[3] - 7 * k - h
        self.box(x, y, w, h, 0.2, '#ffffff')
        n = QgsLayoutItemPicture(self.layout)
        import base64
        n.setPicturePath('base64:' + base64.b64encode(NORTH.replace('#fff', '@').replace('#1a1a1a', self.look.ink).replace('@', self.look.panel).encode()).decode()); n.setLinkedMap(m)
        self.put(n, x + 2.5 * k, y + 2 * k, 10 * k, h - 4 * k); n.setNorthMode(QgsLayoutItemPicture.NorthMode.GridNorth)
        for i, (unit, name, size) in enumerate(((Qgis.DistanceUnit.Feet, 'ft', 1.0), (Qgis.DistanceUnit.Meters, 'm', 1.0)) if self.feet else ((Qgis.DistanceUnit.Meters, 'm', 1.0),)):
            long = 50 * k * m.scale() / 1000 / (0.3048 if name == 'ft' else 1)
            if long > (8000 if name == 'ft' else 3000):
                unit, name = (Qgis.DistanceUnit.Miles, 'mi') if name == 'ft' else (Qgis.DistanceUnit.Kilometers, 'km')
                long /= 5280 if name == 'mi' else 1000
            seg = max(n * 10 ** e for e in range(-3, 7) for n in (1, 2, 2.5, 5) if n * 10 ** e * 4 <= long)
            b = QgsLayoutItemScaleBar(self.layout); b.setStyle('Single Box'); b.setLinkedMap(m); b.setUnits(unit); b.setUnitLabel(name)
            b.setNumberOfSegments(4); b.setNumberOfSegmentsLeft(0); b.setUnitsPerSegment(seg); b.setHeight(1.3 * k); b.setLabelBarSpace(0.7 * k); b.setBoxContentSpace(0)
            b.setTextFormat(self.style(5.6)); b.setLineSymbol(QgsLineSymbol.createSimple({'color': self.look.ink, 'width': '0.2'}))
            b.setFillSymbol(QgsFillSymbol.createSimple({'color': self.look.ink, 'outline_style': 'no'})); b.setAlternateFillSymbol(QgsFillSymbol.createSimple({'color': self.look.panel, 'outline_style': 'no'}))
            self.put(b, x + 16 * k, y + 2 * k + i * 6.8 * k, 60 * k, 6 * k)
        miles = m.scale() / 63360
        inch = f'{miles:,.0f} mi' if miles >= 9.5 else f'{miles:,.2g} mi' if miles >= 0.95 else f'{m.scale() / 12:,.0f} ft'
        text = f'1:{m.scale():,.0f}' + (f'   (1 in = {inch})' if self.feet else '')
        self.text(text, x + 16 * k, y + h - 3.6 * k, 62 * k, 3 * k, 5.6, True)

    # --- the side panel -------------------------------------------------------------------------------------
    def _panel(self):
        s, k, x, w = self.sheet, self.k, self.x, self.side
        self.box(x, self.m, w, self.h - 2 * self.m, 0.35 if self.look.border else 0, '#ffffff')
        end = self.h - self.m - self._title_block(); inner = w - 8 * k; left = x + 4 * k
        y = self._head(self.m)
        y = self.heading('Legend', y); y = self._legend(left, y, inner) + 2.5 * k; self.rule(y); y += 3 * k
        if s.location:
            y = self._location(left, y, inner) + 2.5 * k; self.rule(y); y += 3 * k
        if s.section:
            y = self._section(left, y, inner) + 2.5 * k; self.rule(y); y += 3 * k
        y = self._words(y)
        self.bottom, self.spare = end, end - y                                                                    # negative: the panel is too full

    def _strip(self, x, top, w, h):
        """The same parts side by side, below the map: title and numbers, legend, notes, title block."""
        s, k = self.sheet, self.k; self.box(x, top, w, h, 0.35, '#ffffff'); block = 100 * k; free = w - block; spare = []
        for part, wide in (('head', 0.33), ('legend', 0.27), ('words', 0.40)):
            self.x, self.side = x, free * wide; inner, left = self.side - 8 * k, x + 4 * k
            if part == 'head':
                y = self._head(top, rule=False)
                if s.location:
                    y = self._location(left, y, inner)
            elif part == 'legend':
                y = self._legend(left, self.heading('Legend', top + 4 * k), inner)
            else:
                y = self._words(top + 4 * k)
            spare.append(top + h - y); x += self.side; self.box(x, top, 0.001, h, 0.25)
        self.x, self.side = x, block; tall = self._title_block(0 if s.section else h); self.bottom = top + h; spare.append(h - tall)
        if s.section:
            self._section(x + 4 * k, top + 3 * k, block - 8 * k); spare[-1] -= 45 * k
        self.spare = min(spare)

    def _head(self, top, rule=True):
        """Title, place and the numbers the map is about."""
        s, k, w = self.sheet, self.k, self.side; inner, left = w - 8 * k, self.x + 4 * k; look = self.look; y = top + 5 * k; title = self.caps(s.title); sub = look.head_ink if look.head else SOFT
        n = self.lines(title, inner, 14.5, True); m = self.lines(s.subtitle, inner, 7.6) if s.subtitle else 0; tall = n * 7.1 * k + 1.2 * k + (m * 3.7 * k + 1.5 * k if m else 0)
        if look.head:
            self.box(self.x, top, w, tall + 5.5 * k, 0, look.head)
        if not look.border:
            self.box(left, top + 0.5 * k, 14 * k, 1.1 * k, 0, '#c8102e')
        self.text(title, left, y, inner, n * 7.1 * k + 1, 14.5, True, look.head_ink if look.head else INK); y += n * 7.1 * k + 1.2 * k
        if m:
            self.text(s.subtitle, left, y, inner, m * 3.7 * k + 1, 7.6, color=sub); y += m * 3.7 * k + 1.5 * k
        y += 1.5 * k
        if rule:
            self.rule(y)
        y += 3 * k
        if s.facts:
            each = inner / len(s.facts)
            for i, (value, what) in enumerate(s.facts):
                self.text(value, left + i * each, y, each - 2 * k, 6.5 * k, 12, True)
                self.text(what, left + i * each, y + 6.6 * k, each - 2 * k, 8 * k, 5.8, color=SOFT)
            y += 6.6 * k + 2.9 * k * max(self.lines(what, each - 2 * k, 5.8) for _, what in s.facts) + 1.6 * k
            if rule:
                self.rule(y)
            y += 3 * k
        return y

    def _words(self, y):
        """Notes, coordinate system and sources."""
        s, k = self.sheet, self.k; inner, left = self.side - 8 * k, self.x + 4 * k
        if s.notes:
            y = self.paragraphs(s.notes, left, self.heading('Notes', y), inner, mark=True) + 1.2 * k
        crs = self.project.crs()
        about = [f'Horizontal: {crs.description()}{f" ({crs.authid()})" if crs.authid() else ""}, {"US survey feet" if "feet" in QgsUnitTypes.toString(crs.mapUnits()).lower() else QgsUnitTypes.toString(crs.mapUnits())}.']
        if s.vertical:
            about.append(f'Vertical: {s.vertical}.')
        y = self.paragraphs(about, left, self.heading('Coordinate system', y), inner) + 1.2 * k
        if s.sources:
            y = self.paragraphs(s.sources, left, self.heading('Sources', y), inner)
        return y

    def _legend(self, x, y, w):
        chosen = self.sheet.legend or [l for l in self.project.layerTreeRoot().checkedLayers()]
        g = QgsLayoutItemLegend(self.layout); g.setTitle(''); g.setLinkedMap(self.map); g.setAutoUpdateModel(False); g.setBackgroundEnabled(self.look.panel == '#ffffff')
        tree = g.model().rootGroup(); tree.clear()
        for entry in chosen:
            layer, name = entry if isinstance(entry, tuple) else (entry, None)
            node = tree.addLayer(layer)
            if name is not None:
                node.setCustomProperty('cached_name', name); node.setCustomProperty('legend/title-label', name)
            if name == '':
                QgsLegendRendererHide(node)
            if isinstance(layer, QgsRasterLayer):                    # "Band 1" says nothing to a reader
                g.model().refreshLayerLegend(node)
                keep = [i for i, n in enumerate(g.model().layerOriginalLegendNodes(node)) if not str(n.data(Qt.ItemDataRole.DisplayRole)).startswith('Band ')]
                QgsMapLayerLegendUtils.setLegendNodeOrder(node, keep); g.model().refreshLayerLegend(node)
                stat = layer.dataProvider().bandStatistics(1, QgsRasterBandStats.Stats.Min | QgsRasterBandStats.Stats.Max, layer.extent(), 100000); wide = stat.maximumValue - stat.minimumValue
                if wide > 0:                                          # -1,714.058105 is more than anyone needs
                    f = QgsBasicNumericFormat(); f.setNumberDecimalPlaces(0 if wide > 50 else 1 if wide > 5 else 2); look = QgsColorRampLegendNodeSettings(); look.setNumericFormat(f)
                    for i in range(len(keep)):
                        QgsMapLayerLegendUtils.setLegendNodeColorRampSettings(node, keep[i], look)
                    g.model().refreshLayerLegend(node)
        k = self.k
        for part, size, bold in ((Qgis.LegendComponent.Subgroup, 6.6, True), (Qgis.LegendComponent.SymbolLabel, 6.4, False), (Qgis.LegendComponent.Group, 6.8, True)):
            g.rstyle(part).setTextFormat(self.style(size, bold))
        g.setSymbolWidth(7 * k); g.setSymbolHeight(3.1 * k); g.setBoxSpace(0)
        g.rstyle(Qgis.LegendComponent.Symbol).setMargin(QgsLegendStyle.Side.Top, 1.15 * k); g.rstyle(Qgis.LegendComponent.Subgroup).setMargin(QgsLegendStyle.Side.Top, 1.7 * k)
        g.rstyle(Qgis.LegendComponent.SymbolLabel).setMargin(QgsLegendStyle.Side.Left, 2.2 * k)
        g.rstyle(Qgis.LegendComponent.Title).setMargin(QgsLegendStyle.Side.Bottom, 0); g.rstyle(Qgis.LegendComponent.Group).setMargin(QgsLegendStyle.Side.Top, 0)
        g.setColumnCount(2 if len(chosen) > 3 else 1); g.setSplitLayer(False); g.setColumnSpace(3 * k); g.setEqualColumnWidth(True)
        self.put(g, x, y, w, 20 * k); g.setId('Legend'); g.adjustBoxSize(); self.legend = g
        # the size is only known once it has been drawn
        from qgis.core import QgsLegendRenderer, QgsRenderContext
        r = QgsLegendRenderer(g.model(), g.legendSettings()); size = r.minimumSize()
        g.attemptResize(QgsLayoutSize(size.width(), size.height()))
        return y + size.height()

    def _location(self, x, y, w):
        k, h = self.k, (27 if self.sheet.section else 36) * self.k
        if self.sheet.location_text:
            self.heading('Location', y); self.paragraphs(self.sheet.location_text, x, y + 4.8 * k, w * 0.5)
            x, w = x + w * 0.55, w * 0.45
        o = QgsLayoutItemMap(self.layout); self.put(o, x, y, w, h); o.setId('Location')
        o.setCrs(self.project.crs()); o.setLayers(self.sheet.location); o.setKeepLayerSet(True)
        full = QgsRectangle()
        for l in self.sheet.location:
            full.combineExtentWith(QgsCoordinateTransform(l.crs(), self.project.crs(), self.project).transformBoundingBox(l.extent()))
        full.scale(1.08); o.zoomToExtent(full); o.setFrameEnabled(True); o.setFrameStrokeWidth(self._mm(0.2)); o.setFrameStrokeColor(QColor(self.look.line)); o.setBackgroundColor(QColor('#f7f7f5' if self.look.panel == '#ffffff' else self.look.panel))
        v = o.overview(); v.setLinkedMap(self.map); v.setEnabled(True)
        frame = QgsFillSymbol.createSimple({'color': '230,85,20,60', 'outline_color': '#c2410c', 'outline_width': '0.5'})
        if self.map.extent().width() / o.extent().width() * w < 4 * k:                               # too small to see: add a dot
            dot = QgsCentroidFillSymbolLayer(); dot.setSubSymbol(QgsMarkerSymbol.createSimple({'name': 'circle', 'size': str(2.4 * k), 'color': '#c2410c', 'outline_color': '#ffffff', 'outline_width': '0.3'}))
            frame.appendSymbolLayer(dot)
        v.setFrameSymbol(frame)
        return y + h

    def _section(self, x, y, w):
        """The ground along a line, drawn by QGIS itself, so it follows the data."""
        layer, curve, name, unit = self.sheet.section; k, h = self.k, 30 * self.k
        y = self.heading(f'Section {name}', y)
        e = layer.elevationProperties(); e.setEnabled(True); e.setProfileSymbology(Qgis.ProfileSurfaceSymbology.FillBelow)
        e.setProfileFillSymbol(QgsFillSymbol.createSimple({'color': '#d8cfc0', 'outline_style': 'no'})); e.setProfileLineSymbol(QgsLineSymbol.createSimple({'color': INK, 'width': '0.35'}))
        points = [curve.interpolatePoint(curve.length() * i / 400) for i in range(401)]; values = [layer.dataProvider().sample(QgsPointXY(p), 1) for p in points]
        values = [v for v, ok in values if ok]; nice = [n * 10 ** i for i in range(-2, 6) for n in (1, 2, 2.5, 5)]
        up = min(n for n in nice if n * 4 >= max(values) - min(values)); low, high = math.floor(min(values) / up) * up, math.ceil(max(values) / up) * up
        far = self.feet and curve.length() * 3.28084 / 5280 or curve.length() / 1000; along = min(n for n in nice if n * 6 >= far)
        o = QgsLayoutItemElevationProfile(self.layout); self.put(o, x, y, w, h); o.setId('Section'); o.setCrs(self.project.crs()); o.setLayers([layer]); getattr(o, 'setSources', o.setLayers)([layer]); o.setProfileCurve(curve.clone())
        o.setDistanceUnit(Qgis.DistanceUnit.Miles if self.feet else Qgis.DistanceUnit.Kilometers)
        p = o.plot(); p.setXMinimum(0); p.setXMaximum(far); p.setYMinimum(low); p.setYMaximum(high)
        for axis, step, suffix in ((p.xAxis(), along, ''), (p.yAxis(), up, '')):
            axis.setGridIntervalMajor(step); axis.setGridIntervalMinor(step); axis.setLabelInterval(step); axis.setTextFormat(self.style(5.4, color='#333333'))
            axis.setGridMajorSymbol(QgsLineSymbol.createSimple({'color': '#b9b9b9', 'width': '0.12'})); axis.setGridMinorSymbol(QgsLineSymbol.createSimple({'color': '#b9b9b9', 'width': '0', 'line_style': 'no'}))
        p.setChartBorderSymbol(QgsFillSymbol.createSimple({'color': '0,0,0,0', 'style': 'no', 'outline_color': INK, 'outline_width': '0.2'})); p.setChartBackgroundSymbol(QgsFillSymbol.createSimple({'color': '#ffffff', 'outline_style': 'no'}))
        taller = (h - 5 * k) / (high - low) / ((w - 9 * k) / (curve.length() * (3.28084 if unit == 'ft' else 1)))
        y += h + 0.6 * k
        self.text(f'Distance in {"miles" if self.feet else "kilometers"}, height in {"feet" if unit == "ft" else "meters"}. Heights drawn about {taller:.1f} times taller than distances.', x, y, w, 6 * k, 5.4, color=SOFT)
        self.sheet_section = o
        return y + 2.7 * k * self.lines('Distance in kilometers, height in meters. Heights drawn about 10 times taller than distances.', w, 5.4)

    def _title_block(self, tall=0):
        """Built upward from the bottom; returns how tall it is."""
        s, k, x, w = self.sheet, self.k, self.x, self.side; bottom = self.h - self.m; thin = 0.25 if self.look.rules else 0
        small = lambda t, a, b, c: self.text(t.upper(), a + 1.5 * k, b + 1.1 * k, c - 2 * k, 2.6 * k, 4.6, color=SOFT)
        value = lambda t, a, b, c, size=7.2, bold=True: self.text(self.caps(t), a + 1.5 * k, b + 3.9 * k, c - 2 * k, 4.4 * k, size, bold)
        h = 9.5 * k; y = bottom - h
        cells = (('Scale', f'1:{self.map.scale():,.0f}', 0.3), ('Date', s.date, 0.4), ('Sheet', s.number, 0.3)); a = x
        for name, v, part in cells:
            self.box(a, y, w * part, h, thin); small(name, a, y, w * part); value(v, a, y, w * part); a += w * part
        y -= h
        self.box(x, y, w * 0.55, h, thin); small('Prepared by', x, y, w * 0.55); value(s.author, x, y, w * 0.55)
        self.box(x + w * 0.55, y, w * 0.45, h, thin); small('Status', x + w * 0.55, y, w * 0.45); value(s.status or 'Draft', x + w * 0.55, y, w * 0.45, 6.6)
        h2 = 11 * k; y -= h2
        self.box(x, y, w, h2, thin); small('Project', x, y, w); value(s.project or s.title, x, y, w, 8.4)
        if s.seal:
            h3 = max(25 * k, tall - (bottom - y)); y -= h3; half = w * 0.42
            self.box(x, y, half, h3, thin); small('Seal and signature', x, y, half)
            self.text('Left blank. Not sealed.', x + 1.5 * k, y + h3 - 3.8 * k, half - 2 * k, 3 * k, 5, color=SOFT)
            self._revisions(x + half, y, w - half, h3)
        return bottom - y

    def _revisions(self, x, y, w, h):
        k = self.k; rows = 4; line = (h - 4.4 * k) / rows; parts = (0.12, 0.3, 0.58)
        self.box(x, y, w, h, 0.25 if self.look.rules else 0)
        a = x
        for name, part in zip(('Rev', 'Date', 'Description'), parts):
            self.text(name.upper(), a + 1.2 * k, y + 1.1 * k, w * part - 1.5 * k, 2.8 * k, 4.6, color=SOFT)
            self.box(a, y, w * part, h, 0.15 if self.look.rules else 0); a += w * part
        for i in range(rows):
            top = y + 4.4 * k + i * line; self.box(x, top, w, line, 0.15)
            for text, start, part in zip(self.sheet.revisions[i] if i < len(self.sheet.revisions) else (), (0, 0.12, 0.42), parts):
                self.text(str(text), x + w * start + 1.2 * k, top, w * part - 1.5 * k, line, 5.2, middle=True)

    def export(self, path, dpi=200):
        e = QgsLayoutExporter(self.layout)
        if str(path).endswith('.pdf'):
            o = QgsLayoutExporter.PdfExportSettings(); o.dpi = dpi; return e.exportToPdf(str(path), o)
        o = QgsLayoutExporter.ImageExportSettings(); o.dpi = dpi; return e.exportToImage(str(path), o)


def QgsLegendRendererHide(node):
    from qgis.core import QgsLegendRenderer
    QgsLegendRenderer.setNodeLegendStyle(node, Qgis.LegendComponent.Hidden)
