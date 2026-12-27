"""Letter pages with text, tables and charts, for white paper: what packet.py and packet_metro.py share. (matplotlib)"""
import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt                                                       # noqa: E402

from correlate import W                                                               # noqa: E402

plt.rcParams.update({'font.family': 'Open Sans', 'font.size': 8.5, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': '#666666', 'axes.labelcolor': '#000000', 'xtick.color': '#333333', 'ytick.color': '#333333', 'axes.grid': True, 'grid.color': '#e4e4e4', 'grid.linewidth': 0.5, 'axes.axisbelow': True, 'pdf.fonttype': 42, 'savefig.facecolor': 'white'})
INK, SOFT, BLUE, ORANGE = '#000000', '#4a4a4a', '#1c5cab', '#d9601a'; PW, PH = 8.5, 11; L, R = 0.75, 8.13; DAY = '27 December 2026'
S = W / 'study'
load = lambda n: json.loads((S / n).read_text())                                       # noqa: E731


def page(title, sub, number):
    f = plt.figure(figsize=(PW, PH)); f.text(L / PW, (PH - 0.5) / PH, title, size=17, weight='bold', va='center'); f.text(L / PW, (PH - 0.8) / PH, sub, size=8.8, color=SOFT, va='center'); f.text(R / PW, (PH - 0.5) / PH, number, size=13, weight='bold', va='center', ha='right'); rule(f, PH - 0.97, 1.4); rule(f, 0.54, 0.6)
    f.text(L / PW, 0.44 / PH, f'Research. Not for design, insurance or permits. Harrison Stewart, {DAY}.', size=6, color=SOFT, va='center'); return f


def rule(f, y, w=0.6, x0=L, x1=R, c='#000000'): f.add_artist(plt.Line2D([x0 / PW, x1 / PW], [y / PH] * 2, color=c, lw=w))


FONT = {}


def width(s, size, bold):
    """Inches, as it will be printed."""
    from matplotlib.font_manager import FontProperties
    from matplotlib.textpath import TextPath
    k = (s, bold)
    if k not in FONT: FONT[k] = TextPath((0, 0), s.replace('$', r'\$'), size=10, prop=FontProperties(family='Open Sans', weight='bold' if bold else 'normal')).get_extents().width / 72 / 10 if s.strip() else 0
    return FONT[k] * size


def words(f, x, y, s, wide, size=9, bold=False, color=INK, gap=0.09, lead=1.42):
    """Text from (x, y) down, wrapped at `wide` inches; returns where it ends."""
    line, out, space = '', [], 0.27 * size / 72; wide *= 0.955                       # letters have a little room around them
    at = 0
    for w in s.split():
        n = width(w, size, bold)
        if line and at + space + n > wide: out.append(line); line, at = w, n
        else: line, at = (f'{line} {w}', at + space + n) if line else (w, n)
    out.append(line)
    for t in out: f.text(x / PW, y / PH, t.replace('$', r'\$'), size=size, va='top', color=color, weight='bold' if bold else 'normal'); y -= size * lead / 72
    return y - gap


def block(f, x, y, head, body, wide, size=9): y = words(f, x, y, head, wide, size + 1.8, True, gap=0.05); return [y := words(f, x, y, b, wide, size) for b in body][-1] - 0.07


def table(f, x, y, cols, rows, size=8.2, step=None):
    """cols: (head, width, 'l' or 'r'). Rows are wrapped; a rule under each."""
    at = x; low = y
    if not any(c[0] for c in cols): low = y + 0.02
    for h, w, a in cols if any(c[0] for c in cols) else (): low = min(low, words(f, at, y, h, w - 0.08, size, True, gap=0) if a == 'l' else right(f, at + w - 0.08, y, h, size, True)); at += w
    y = low - 0.03; rule(f, y, 0.8, x, x + sum(c[1] for c in cols)); y -= 0.05
    for r in rows:
        at, low = x, y
        for v, (_, w, a) in zip(r, cols):
            b = isinstance(v, tuple); v = v[0] if b else v; low = min(low, words(f, at, y, v, w - 0.1, size, b, gap=0) if a == 'l' else right(f, at + w - 0.08, y, v, size, b)); at += w
        y = low - 0.035; rule(f, y, 0.3, x, x + sum(c[1] for c in cols), '#999999'); y -= 0.05
    return y


def right(f, x, y, s, size, bold):
    for t in s.split('\n'): f.text(x / PW, y / PH, t.replace('$', r'\$'), size=size, va='top', ha='right', weight='bold' if bold else 'normal'); y -= size * 1.42 / 72
    return y


def axes(f, x, y, w, h, title, sub=''):
    a = f.add_axes([x / PW, y / PH, w / PW, h / PH]); a.title_ = f.text(x / PW, (y + h + 0.36) / PH, title, size=10, weight='bold'); f.text(x / PW, (y + h + 0.17) / PH, sub, size=7.8, color=SOFT); return a


def before_after(a, rows, xlim=(0, 1), size=8.5):
    """rows: (name, before, after, bold) or a heading (text,). White dot before, filled dot after."""
    y, ticks, names = 0, [], []
    for r in rows:
        if len(r) == 1: y -= 0.35; a.text(xlim[0], y, r[0], size=size + .3, weight='bold', va='center'); y -= 1; continue
        n, u, v = r[:3]; a.plot([u, v], [y, y], color='#9a9a9a', lw=2, zorder=1); a.scatter([u], [y], s=34, color='white', ec=INK, lw=1.1, zorder=3); a.scatter([v], [y], s=40, marker='o' if v >= u - .005 else 'v', color=BLUE if v >= u - .005 else ORANGE, zorder=4 if abs(v - u) > .012 else 2); lo, hi = sorted((u, v)); g = 0.022 * (xlim[1] - xlim[0]); a.text(lo - g, y, f'{lo:.2f}', ha='right', va='center', size=size - 1); a.text(hi + g, y, f'{hi:.2f}', ha='left', va='center', size=size - 1); ticks.append(y); names.append(n); y -= 1
    a.set(xlim=xlim, ylim=(y + .3, .8), yticks=ticks); a.set_yticklabels(names, size=size); a.grid(axis='y', visible=False); a.spines['left'].set_visible(False); a.tick_params(axis='y', length=0)


def key(f, x, y):
    a = f.add_axes([x / PW, y / PH, 3.6 / PW, 0.16 / PH]); a.axis('off'); a.set(xlim=(0, 3.6), ylim=(-1, 1)); a.scatter([.06], [0], s=34, color='white', ec=INK, lw=1.1); a.text(.16, 0, 'before', va='center', size=8); a.scatter([.86], [0], s=40, color=BLUE); a.text(.96, 0, 'after, better or equal', va='center', size=8); a.scatter([2.46], [0], s=40, marker='v', color=ORANGE); a.text(2.56, 0, 'after, worse', va='center', size=8)
