"""Tables and charts for the side panel of a sheet, or anywhere else on it."""
import base64
import html
import math

from qgis.core import QgsLayoutItemPicture

INK, SOFT, GRID = '#1a1a1a', '#555555', '#d5d5d5'


def table(b, title, heads, rows, widths, y, size=6.0, x=None, w=None, note=None):
    """Rows of text under a heading. `widths` are parts of the whole. Returns where the next thing can go."""
    k = b.k; x = b.x + 4 * k if x is None else x; w = b.side - 8 * k if w is None else w; step = size * 0.575 * k
    b.text(title.upper(), x, y, w, 4 * k, 6.6, True); y += 4.8 * k; at = [x + w * sum(widths[:i]) for i in range(len(widths))]
    tall = max(h.count('\n') + 1 for h in heads)
    for a, t, p in zip(at, heads, widths): b.text(t, a, y, w * p, 2.7 * tall * k + 1, 5.4, color=SOFT)
    y += 2.7 * tall * k + 0.6 * k; b.box(x, y, w, 0.001, 0.2)
    for row in rows:
        for a, t, p in zip(at, row, widths): b.text(str(t), a, y + 0.6 * k, w * p, step + 0.5, size)
        y += step
    if note: y = b.paragraphs([note], x, y + 1.2 * k, w, 5.4)
    return y + 1.8 * k


class Chart:
    """One plot area with its axes, drawn as SVG so it prints as sharp as the map."""

    def __init__(self, w, h, x, y, xlog=False, ylog=False, xname='', yname='', xticks=None, yticks=None, size=2.0, left=9.5, unit=1.0):
        self.w, self.h, self.u = w, h, unit; self.x0, self.x1, self.y0, self.y1 = *x, *y; self.xlog, self.ylog = xlog, ylog; self.size = size * unit
        self.l, self.t, self.r, self.b = left * unit, 1.5 * unit, w - 4.2 * unit, h - 7.5 * unit; self.over, self.out = [], []
        for v, t in xticks or self._ticks(*x, xlog):
            p = self.px(v); self.out.append(self._line(p, self.t, p, self.b, GRID, 0.12)); self.out.append(self._text(t, p, self.b + 1.25 * self.size, 'middle', color='#333333'))
        for v, t in yticks or self._ticks(*y, ylog):
            p = self.py(v); self.out.append(self._line(self.l, p, self.r, p, GRID, 0.12)); self.out.append(self._text(t, self.l - 0.8 * unit, p + 0.35 * self.size, 'end', color='#333333'))
        self.out.append(self._text(xname, (self.l + self.r) / 2, h - 0.7 * unit, 'middle', color=SOFT))
        if yname: self.out.append(f'<g transform="translate({1.9 * unit:.3f} {(self.t + self.b) / 2:.3f}) rotate(-90)">{self._text(yname, 0, 0, "middle", color=SOFT)}</g>')

    @staticmethod
    def _ticks(a, b, log):
        if log: return [(10 ** e, f'{10 ** e:,.0f}' if e >= 0 else f'{10 ** e:g}') for e in range(math.ceil(math.log10(a) - 1e-9), math.floor(math.log10(b) + 1e-9) + 1)]
        step = min((n * 10 ** e for e in range(-4, 7) for n in (1, 2, 2.5, 5)), key=lambda s: abs((b - a) / s - 5)); n = math.ceil(a / step - 1e-9); out = []
        while n * step <= b + 1e-9 * step: out.append((n * step, f'{n * step:,.0f}' if step >= 1 else f'{n * step:g}')); n += 1
        return out

    def _line(self, x1, y1, x2, y2, color, width, dash=''): return f'<line x1="{x1:.3f}" y1="{y1:.3f}" x2="{x2:.3f}" y2="{y2:.3f}" stroke="{color}" stroke-width="{width * self.u:.3f}"{f" stroke-dasharray=\"{dash}\"" if dash else ""}/>'

    def _text(self, t, x, y, anchor='start', color=INK, bold=False, size=None):
        # sizes in the SVG are small numbers, and Qt rounds small font sizes: draw ten times larger and scale back
        return f'<g transform="translate({x:.3f} {y:.3f}) scale(0.1)"><text font-family="Open Sans" font-size="{(size or self.size) * 10:.1f}" {"font-weight=\"bold\" " if bold else ""}fill="{color}" text-anchor="{anchor}">{html.escape(str(t))}</text></g>'

    def px(self, v): a, b, v = (math.log10(max(q, 1e-12)) for q in (self.x0, self.x1, v)) if self.xlog else (self.x0, self.x1, v); return self.l + (v - a) / (b - a) * (self.r - self.l)

    def py(self, v): a, b, v = (math.log10(max(q, 1e-12)) for q in (self.y0, self.y1, v)) if self.ylog else (self.y0, self.y1, v); return self.b - (v - a) / (b - a) * (self.b - self.t)

    def _points(self, pts): return ' '.join(f'{min(max(self.px(x), self.l), self.r):.3f},{min(max(self.py(y), self.t), self.b):.3f}' for x, y in pts)

    def line(self, pts, color, width=0.45, dash=''):
        self.over.append(f'<polyline points="{self._points(pts)}" fill="none" stroke="{color}" stroke-width="{width * self.u:.3f}" stroke-linejoin="round"{f" stroke-dasharray=\"{dash}\"" if dash else ""}/>'); return self

    def area(self, pts, color, opacity=1.0): self.over.append(f'<polygon points="{self._points(pts)}" fill="{color}" fill-opacity="{opacity}"/>'); return self

    def bars(self, items, color):
        """items: (from, to, height)"""
        for a, b, v in items: self.over.append(f'<rect x="{self.px(a):.3f}" y="{self.py(v):.3f}" width="{max(self.px(b) - self.px(a) - 0.15 * self.u, 0.05):.3f}" height="{self.b - self.py(v):.3f}" fill="{color}"/>')
        return self

    def dots(self, pts, color, size=0.55, opacity=1.0, ring='white'):
        for x, y in pts: self.over.append(f'<circle cx="{self.px(x):.3f}" cy="{self.py(y):.3f}" r="{size * self.u:.3f}" fill="{color}" fill-opacity="{opacity}" stroke="{ring}" stroke-width="{0.12 * self.u:.3f}"/>')
        return self

    def say(self, t, x, y, color=INK, anchor='start', bold=False, dx=0.0, dy=0.0): self.over.append(self._text(t, self.px(x) + dx * self.u, self.py(y) + dy * self.u, anchor, color, bold)); return self

    def svg(self):
        frame = f'<rect x="{self.l:.3f}" y="{self.t:.3f}" width="{self.r - self.l:.3f}" height="{self.b - self.t:.3f}" fill="none" stroke="{INK}" stroke-width="{0.2 * self.u:.3f}"/>'
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.w:.2f}mm" height="{self.h:.2f}mm" viewBox="0 0 {self.w:.3f} {self.h:.3f}">{"".join(self.out)}{"".join(self.over)}{frame}</svg>'

    def put(self, b, x, y):
        p = QgsLayoutItemPicture(b.layout); p.setPicturePath('base64:' + base64.b64encode(self.svg().encode()).decode()); b.put(p, x, y, self.w, self.h); return y + self.h


def chart(b, title, y, h, x=None, w=None, **axes):
    """A chart as wide as the panel, under a heading. Fill it, then call put(b, *place)."""
    k = b.k; x = b.x + 4 * k if x is None else x; w = b.side - 8 * k if w is None else w; b.text(title.upper(), x, y, w, 4 * k, 6.6, True)
    c = Chart(w, h * k, axes.pop('x_range'), axes.pop('y_range'), unit=k, **axes); return c, (x, y + 4.6 * k)
