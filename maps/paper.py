"""Pages for a home or office printer: US Letter, white ground, room for a hole punch, and blues that stay apart in black and white.

Used by print_sheets.py. A page is a title, a square map, and three columns of legend, numbers and notes. Works in QGIS and in TabGIS (3.44 and 4).
"""
import base64

from qgis.core import (Qgis, QgsFillSymbol, QgsLayoutExporter, QgsLayoutItemLabel, QgsLayoutItemMap, QgsLayoutItemPicture, QgsLayoutItemPolygon, QgsLayoutItemShape, QgsLayoutMeasurement, QgsLayoutPoint, QgsLayoutSize, QgsPrintLayout, QgsRectangle, QgsTextFormat)
from qgis.PyQt.QtCore import QPointF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QFontMetricsF, QPolygonF

W, H, LEFT, RIGHT, TOP, SIDE = 215.9, 279.4, 19.0, 9.4, 10.0, 187.5                    # mm. SIDE: of the square map
INK, SOFT, LINE, FONT, DPI = '#000000', '#444444', '#000000', 'Open Sans', 400
NORTH = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 60"><path d="M20 4 32 44 20 36z" fill="#000"/><path d="M20 4 8 44 20 36z" fill="#fff" stroke="#000" stroke-width="1.6"/><path d="M15 58V48l10 10V48" fill="none" stroke="#000" stroke-width="2.2"/></svg>'


class Page:
    def __init__(self, project, name, title, place, number, box=None, layers=(), scale=None, side=SIDE, foot=''):
        self.layout = QgsPrintLayout(project); self.layout.initializeDefaults(); self.layout.setName(name); self.layout.pageCollection().page(0).setPageSize(QgsLayoutSize(W, H)); self.project = project; self.wide = W - LEFT - RIGHT
        self.text(title, LEFT, TOP - 1.2, self.wide - 26, 8, 16, True); self.text(place, LEFT, TOP + 6.9, self.wide - 26, 5, 8.6, color=SOFT); self.text(number, W - RIGHT - 26, TOP - 0.4, 26, 7, 13, True, align='right')
        self.rule(TOP + 12.6, 0.5); self.y = TOP + 14.6; self.map = None
        if box is not None: self.map = self.chart(LEFT, self.y, side, side, box, layers, scale); self.key(self.map, LEFT + 3, self.y + side - 3); self.y += side + 3.2
        self.low = H - 15.2; self.rule(H - 13.6, 0.25); self.text(foot, LEFT, H - 12.7, self.wide - 14, 5.5, 5.8, color=SOFT)

    # --- parts -----------------------------------------------------------------------------------------------
    def put(self, item, x, y, w, h): self.layout.addLayoutItem(item); item.attemptMove(QgsLayoutPoint(x, y)); item.attemptResize(QgsLayoutSize(w, h)); return item

    def format(self, size, bold=False, color=INK, italic=False):
        f, q = QgsTextFormat(), QFont(FONT); q.setBold(bold); q.setItalic(italic); f.setFont(q); f.setSize(size); f.setSizeUnit(Qgis.RenderUnit.Points); f.setColor(QColor(color)); f.setLineHeight(1.0); return f

    def text(self, s, x, y, w, h, size=7, bold=False, color=INK, align='left', middle=False):
        t = QgsLayoutItemLabel(self.layout); t.setText(str(s)); t.setTextFormat(self.format(size, bold, color)); t.setMargin(0); t.setHAlign({'left': Qt.AlignmentFlag.AlignLeft, 'center': Qt.AlignmentFlag.AlignHCenter, 'right': Qt.AlignmentFlag.AlignRight}[align]); t.setVAlign(Qt.AlignmentFlag.AlignVCenter if middle else Qt.AlignmentFlag.AlignTop); return self.put(t, x, y, w, h)

    def box(self, x, y, w, h, fill=None, line=0.2, color=LINE, symbol=None):
        s = QgsLayoutItemShape(self.layout); s.setShapeType(QgsLayoutItemShape.Shape.Rectangle); s.setSymbol(symbol or QgsFillSymbol.createSimple({'color': fill or '255,255,255,0', 'style': 'solid' if fill else 'no', 'outline_color': color, 'outline_width': str(line), 'outline_style': 'solid' if line else 'no', 'joinstyle': 'miter'})); return self.put(s, x, y, w, h)

    def rule(self, y, width=0.25, x=LEFT, w=None, color=LINE): self.box(x, y, w or self.wide, 0.001, None, width, color)

    def lines(self, s, w, size, bold=False):
        q = QFont(FONT); q.setPointSizeF(100); q.setBold(bold); m = QFontMetricsF(q); mm = lambda t: m.horizontalAdvance(t) / m.height() * size * 0.3528 * 1.385; n, now = 1, ''      # noqa: E731
        for word in s.split():
            if now and mm(f'{now} {word}') > w: n, now = n + 1, word
            else: now = f'{now} {word}'.strip()
        return n

    def words(self, s, x, y, w, size=6.6, bold=False, color=INK, gap=0.9):
        h = self.lines(s, w, size, bold) * size * 0.3528 * 1.37; self.text(s, x, y, w, h + 1, size, bold, color); return y + h + gap

    def head(self, s, x, y, w): self.text(s, x, y, w, 4, 7.6, True); return y + 4.3

    def swatches(self, items, x, y, w, step=4.15, size=6.8):
        """items: (color or symbol, label)."""
        for c, label in items: self.box(x, y + 0.3, 7, step - 1.15, None if not isinstance(c, str) else c, 0.15, symbol=None if isinstance(c, str) else c); self.text(label, x + 8.6, y, w - 8.6, step, size, middle=True); y += step
        return y

    def facts(self, items, x, y, w):
        each = w / len(items)
        for i, (v, what) in enumerate(items): self.text(v, x + i * each, y, each - 1, 6, 11.5, True); self.words(what, x + i * each, y + 5.6, each - 2, 5.9, color=SOFT)
        return y + 5.6 + 2.9 * max(self.lines(t, each - 2, 5.9) for _, t in items) + 1.4

    def bars(self, values, names, now, x, y, w, h, under='', whole=False):
        """now: the bar that is this page's; -1 for none."""
        top = max(values) or 1; step = w / len(values)
        for i, (v, t) in enumerate(zip(values, names)):
            b = max(h * v / top, 0.3); self.box(x + i * step + 0.6, y + 3 + h - b, step - 1.2, b, '#1a5a9c' if i == now or now < 0 else '#ffffff', 0.2); self.text(f'{v:.2f}' if top < 0.95 and not whole else f'{v:.1f}' if v < 99.5 and not whole else f'{v:,.0f}', x + i * step - 1, y + h - b - 0.1, step + 2, 3, 5.6, i == now, align='center'); self.text(t, x + i * step - 1, y + 3.6 + h, step + 2, 3, 5.6, i == now, align='center')
        self.text(under, x, y + h + 6.6, w, 3, 5.6, color=SOFT, align='center'); return y + h + 10.4

    # --- maps ------------------------------------------------------------------------------------------------
    def chart(self, x, y, w, h, box, layers, scale=None, frame=0.35):
        m = QgsLayoutItemMap(self.layout); self.put(m, x, y, w, h); m.setCrs(self.project.crs()); m.setBackgroundColor(QColor('#ffffff')); m.setLayers(list(layers)); m.setKeepLayerSet(True); m.zoomToExtent(QgsRectangle(*box))
        if scale: m.setScale(scale)
        m.setFrameEnabled(bool(frame)); m.setFrameStrokeWidth(QgsLayoutMeasurement(frame or 0.1)); return m

    def key(self, m, x, low):
        """North arrow, bars in miles and kilometers, and the scale, in a white box."""
        h, w = 14.6, 66; y = low - h; self.box(x, y, w, h, '#ffffff', 0.2); n = QgsLayoutItemPicture(self.layout); n.setPicturePath('base64:' + base64.b64encode(NORTH.encode()).decode()); self.put(n, x + 1.5, y + 1.5, 8, h - 3)
        for i, (unit, one) in enumerate((('mi', 1609.344), ('km', 1000.0))):
            step = max(v for v in (0.1, 0.25, 0.5, 1, 2, 5, 10, 20) if v * 4 * one / m.scale() * 1000 <= 45) * one / m.scale() * 1000; each = step * m.scale() / 1000 / one; top = y + 3.7 + i * 4.6
            for k in range(4): self.box(x + 12 + k * step, top, step, 1.1, '#000000' if k % 2 == 0 else '#ffffff', 0.15)
            for k in (0, 2, 4): self.text(f'{each * k:g}' + (f' {unit}' if k == 4 else ''), x + 7 + k * step, top - 2.7, 10 if k < 4 else 13, 2.6, 5.4, align='center')
        inch = m.scale() / 63360; self.text(f'1:{m.scale():,.0f}, 1 inch = {inch:.2g} miles', x + 12, y + h - 3.6, w - 13, 3, 5.6, True)

    def path(self, pts, line=0.3, color=LINE):
        s = QgsLayoutItemPolygon(QPolygonF([QPointF(*p) for p in pts]), self.layout); s.setSymbol(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': color, 'outline_width': str(line)})); self.layout.addLayoutItem(s); return s

    def export(self, path, dpi=DPI):
        e = QgsLayoutExporter(self.layout); o = QgsLayoutExporter.PdfExportSettings(); o.dpi = dpi; o.rasterizeWholeImage = False; o.simplifyGeometries = True; o.appendGeoreference = False; o.textRenderFormat = Qgis.TextRenderFormat.AlwaysText; r = e.exportToPdf(str(path), o)
        if int(getattr(r, 'value', r)): raise RuntimeError(f'{path}: export said {r}')
