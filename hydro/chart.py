"""A small chart for dock panels, drawn with Qt alone (there is no matplotlib on a tablet).

One x and one y axis, linear, logarithmic, or by probability. Follows the QGIS theme, light or dark.
Moving over it, or touching it, reads the values off every line.
"""
import math
from statistics import NormalDist

from qgis.PyQt.QtCore import QPointF, QRectF, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QFontMetricsF, QImage, QPainter, QPainterPath, QPalette, QPen, QPolygonF
from qgis.PyQt.QtWidgets import QSizePolicy, QToolTip, QWidget

LIGHT = dict(surface='#ffffff', ink='#191919', soft='#666666', grid='#e6e6e6', series=('#257de0', '#f47230', '#00b894'), ground='#8a7f70')
DARK = dict(surface='#191919', ink='#efefef', soft='#9c9c9c', grid='#333333', series=('#338ced', '#e76624', '#00a888'), ground='#8a7f70')
_normal = NormalDist()


def number(v):
    if v == 0:
        return '0'
    a = abs(v)
    if a >= 10000:
        return f'{v / 1000:,.0f}K' if a < 1e6 else f'{v / 1e6:,.1f}M'.replace('.0M', 'M') if a < 1e9 else f'{v / 1e9:,.1f} billion'.replace('.0 b', ' b')
    return f'{v:,.0f}' if a >= 100 else f'{v:.3g}'


class Axis:
    def __init__(self, title='', kind='linear', low=None, high=None):
        self.title, self.kind, self.low, self.high = title, kind, low, high

    def fit(self, values):
        v = [x for x in values if x is not None and math.isfinite(x) and (self.kind == 'linear' or x > 0)]
        lo, hi = (min(v), max(v)) if v else (0.0, 1.0)
        a, b = self.low if self.low is not None else lo, self.high if self.high is not None else hi
        if self.kind == 'linear':
            b = b if b > a else a + 1
            step = self.step(a, b)
            self.a, self.b = (a if self.low is not None else math.floor(a / step) * step), (b if self.high is not None else math.ceil(b / step) * step)
            self.ticks = [i * step for i in range(math.ceil(self.a / step - 1e-9), math.floor(self.b / step + 1e-9) + 1)]
        elif self.kind == 'log':
            self.a, self.b = 10 ** math.floor(math.log10(a) + 1e-9), 10 ** math.ceil(math.log10(max(b, a * 1.01)) - 1e-9)
            tens = [10.0 ** i for i in range(round(math.log10(self.a)), round(math.log10(self.b)) + 1)]
            self.ticks = tens if len(tens) > 3 else sorted(t * m for t in tens for m in (1, 2, 5) if t * m <= self.b * 1.0001)
        else:                                                # return period in years, spaced like probability paper
            self.a, self.b = max(1.01, min(a, 1.05)), max(b, 100) * 1.15
            self.ticks = [t for t in (1.25, 2, 5, 10, 25, 50, 100, 200, 500) if self.a <= t <= self.b]

    @staticmethod
    def step(a, b, want=5):
        raw = (b - a) / want
        size = 10 ** math.floor(math.log10(raw))
        return next(m * size for m in (1, 2, 2.5, 5, 10) if m * size >= raw * 0.999)

    def _on(self, v):
        return v if self.kind == 'linear' else math.log10(v) if self.kind == 'log' else _normal.inv_cdf(1 - 1 / v)

    def at(self, v):
        """0..1 along the axis, or None where the value has no place on it."""
        if v is None or not math.isfinite(v) or (self.kind == 'log' and v <= 0) or (self.kind == 'years' and v <= 1):
            return None
        a, b = self._on(self.a), self._on(self.b)
        return (self._on(v) - a) / (b - a)

    def back(self, f):
        a, b = self._on(self.a), self._on(self.b); v = a + f * (b - a)
        return v if self.kind == 'linear' else 10 ** v if self.kind == 'log' else 1 / (1 - _normal.cdf(v))


class Chart(QWidget):
    moved = pyqtSignal(float)

    def __init__(self, parent=None, height=230):
        super().__init__(parent)
        self.setMinimumHeight(height); self.setMouseTracking(True)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.clear()

    def clear(self, message=''):
        self.message, self.lines, self.marks = message, [], []
        self.x, self.y = Axis(), Axis()
        self.hover = None
        self.update()

    def show_lines(self, x, y, lines, marks=()):
        """lines: dicts with x, y, name and maybe kind='dots'|'band'|'ground'|'water', y2. marks: (axis, value, label)."""
        self.message, self.x, self.y, self.lines, self.marks = '', x, y, [dict(l, x=list(l['x']), y=list(l['y'])) for l in lines], list(marks)
        x.fit([v for l in lines for v in l['x']] + [v for a, v, _ in marks if a == 'x'])
        y.fit([v for l in lines for k in ('y', 'y2') for v in l.get(k, [])] + [v for a, v, _ in marks if a == 'y'])
        self.update()

    def theme(self):
        return DARK if self.palette().color(QPalette.ColorRole.Window).lightness() < 128 else LIGHT

    def picture(self, width, height, scale=2):
        """The chart as an image, for reports and map layouts."""
        img = QImage(int(width * scale), int(height * scale), QImage.Format.Format_ARGB32); img.setDevicePixelRatio(scale)
        p = QPainter(img); self.draw(p, QRectF(0, 0, width, height), LIGHT); p.end()
        return img

    def paintEvent(self, _):
        p = QPainter(self); self.draw(p, QRectF(self.rect()), self.theme()); p.end()

    def draw(self, p, area, c):
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(area, QColor(c['surface']))
        fm = QFontMetricsF(p.font()); h = fm.height(); center = Qt.AlignmentFlag.AlignCenter
        if not self.lines:
            p.setPen(QColor(c['soft'])); p.drawText(area.adjusted(12, 12, -12, -12), int(center) if not hasattr(center, 'value') else center.value | Qt.TextFlag.TextWordWrap.value, self.message)
            return
        named = [l for l in self.lines if l.get('name')]
        top = area.top() + h * 1.6 + (h * 1.4 if len(named) > 1 else 0)
        left = area.left() + max(fm.horizontalAdvance(number(t)) for t in self.y.ticks) + 14
        right = max(14, fm.horizontalAdvance(number(self.x.ticks[-1])) / 2 + 6 if self.x.ticks else 0)
        box = self.box = QRectF(left, top, area.right() - right - left, area.bottom() - h * 2.9 - top)
        soft, grid = QPen(QColor(c['soft'])), QPen(QColor(c['grid']), 1)

        def point(x, y):
            a, b = self.x.at(x), self.y.at(y)
            return None if a is None or b is None else QPointF(box.left() + a * box.width(), box.bottom() - min(max(b, -0.02), 1.02) * box.height())
        p.setPen(soft); p.drawText(QPointF(area.left() + 6, area.top() + h), self.y.title)
        for t in self.y.ticks:
            y = box.bottom() - self.y.at(t) * box.height()
            p.setPen(grid); p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y))
            p.setPen(soft); p.drawText(QPointF(box.left() - 6 - fm.horizontalAdvance(number(t)), y + h * 0.3), number(t))
        edge = -1e9
        for t in self.x.ticks:
            x, text = box.left() + self.x.at(t) * box.width(), number(t); w = fm.horizontalAdvance(text)
            if x - w / 2 > edge + 6:
                p.setPen(soft); p.drawText(QPointF(x - w / 2, box.bottom() + h * 1.15), text); edge = x + w / 2
        p.drawText(QRectF(box.left(), box.bottom() + h * 1.4, box.width(), h * 1.3), center, self.x.title)
        slot, keys = 0, []
        for l in self.lines:
            kind = l.get('kind', 'line')
            pts = [q for q in map(point, l['x'], l['y']) if q]
            color = QColor(c['ground'] if kind == 'ground' else c['series'][l.get('slot', slot) % 3])
            slot += kind not in ('ground', 'band')
            if kind in ('ground', 'water', 'band') and len(pts) > 1:
                fill = QColor(color); fill.setAlphaF(0.12 if kind == 'band' else 0.35)
                other = [q for q in map(point, l['x'], l['y2'])][::-1] if 'y2' in l else [QPointF(pts[-1].x(), box.bottom()), QPointF(pts[0].x(), box.bottom())]
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(fill); p.drawPolygon(QPolygonF(pts + [q for q in other if q])); p.setBrush(Qt.BrushStyle.NoBrush)
            if kind == 'dots':
                p.setPen(QPen(QColor(c['surface']), 1.5)); p.setBrush(color)
                for q in pts:
                    p.drawEllipse(q, 4, 4)
                p.setBrush(Qt.BrushStyle.NoBrush)
            elif kind not in ('band', 'water') and pts:
                path = QPainterPath(pts[0])
                for q in pts[1:]:
                    path.lineTo(q)
                p.setPen(QPen(color, 2, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)); p.drawPath(path)
            if l.get('name'):
                keys.append((color, kind, l['name']))
        if len(keys) > 1:
            x, y = box.left(), area.top() + h * 2.1
            for color, kind, name in keys:
                p.setPen(Qt.PenStyle.NoPen); p.setBrush(color)
                p.drawEllipse(QPointF(x + 5, y), 4, 4) if kind == 'dots' else p.drawRoundedRect(QRectF(x, y - 1.5 if kind == 'line' else y - 5, 12, 3 if kind == 'line' else 10), 1.5, 1.5)
                p.setBrush(Qt.BrushStyle.NoBrush); p.setPen(QColor(c['ink'])); p.drawText(QPointF(x + 17, y + h * 0.3), name)
                x += 32 + fm.horizontalAdvance(name)
        for axis, v, label in self.marks:
            f = (self.x if axis == 'x' else self.y).at(v)
            if f is None or not 0 <= f <= 1:
                continue
            p.setPen(QPen(QColor(c['soft']), 1.5, Qt.PenStyle.CustomDashLine)); pen = p.pen(); pen.setDashPattern([4, 3]); p.setPen(pen)
            if axis == 'x':
                x = box.left() + f * box.width(); p.drawLine(QPointF(x, box.top()), QPointF(x, box.bottom())); at = QPointF(x + 5, box.top() + h)
            else:
                y = box.bottom() - f * box.height(); p.drawLine(QPointF(box.left(), y), QPointF(box.right(), y)); at = QPointF(box.left() + 5, y - 5 if y - box.top() > h * 1.3 else y + h)
            w = fm.horizontalAdvance(label)
            at.setX(min(at.x(), box.right() - w)); p.setPen(QColor(c['ink'])); p.drawText(at, label)
        if self.hover is not None and box.left() <= self.hover <= box.right():
            p.setPen(QPen(QColor(c['soft']), 1)); p.drawLine(QPointF(self.hover, box.top()), QPointF(self.hover, box.bottom()))

    def mouseMoveEvent(self, e):
        if not self.lines or not hasattr(self, 'box') or not self.box.width():
            return
        pos = e.position() if hasattr(e, 'position') else e.localPos()
        self.hover = pos.x()
        f = (pos.x() - self.box.left()) / self.box.width()
        if 0 <= f <= 1:
            x = self.x.back(f); rows = [f'{self.x.title}: <b>{number(x)}</b>']
            for l in self.lines:
                pts = [(a, b) for a, b in zip(l['x'], l['y']) if a is not None and b is not None]
                if l.get('name') and pts and l.get('kind') != 'band':
                    a, b = min(pts, key=lambda q: abs((self.x.at(q[0]) if self.x.at(q[0]) is not None else 9) - f))
                    rows.append(f"{l['name']}: <b>{number(b)}</b>")
            glob = e.globalPosition().toPoint() if hasattr(e, 'globalPosition') else e.globalPos()
            QToolTip.showText(glob, '<br>'.join(rows), self); self.moved.emit(x)
        self.update()

    mousePressEvent = mouseMoveEvent

    def leaveEvent(self, _):
        self.hover = None; self.update()
