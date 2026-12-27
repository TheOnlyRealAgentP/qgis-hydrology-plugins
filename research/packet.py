"""The text and chart pages of the printed packet, US Letter, for white paper. (matplotlib; after all other steps of the study)

    packet.py            all pages → white/pages/front-*.pdf
"""
import json
import os
import sys
import textwrap

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt                                                       # noqa: E402
import numpy as np                                                                    # noqa: E402

from correlate import W                                                               # noqa: E402
from figures import STATES, csi, total                                                # noqa: E402

plt.rcParams.update({'font.family': 'Open Sans', 'font.size': 8.5, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': '#666666', 'axes.labelcolor': '#000000', 'xtick.color': '#333333', 'ytick.color': '#333333', 'axes.grid': True, 'grid.color': '#e4e4e4', 'grid.linewidth': 0.5, 'axes.axisbelow': True, 'pdf.fonttype': 42, 'savefig.facecolor': 'white'})
INK, SOFT, BLUE, ORANGE = '#000000', '#4a4a4a', '#1c5cab', '#d9601a'; PW, PH = 8.5, 11; L, R = 0.75, 8.13; DAY = '27 December 2026'
CITY = dict(provo='Provo', saltlake='Salt Lake City', stgeorge='St. George', ogden='Ogden', logan='Logan', kerrville='Kerrville', braunfels='New Braunfels', houston='Houston', dallas='Dallas', austin='Austin', tuscaloosa='Tuscaloosa', montgomery='Montgomery', selma='Selma', elba='Elba', huntsville='Huntsville')
EVERY = [c for s in STATES.values() for c in s.split()]; S = W / 'study'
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


# --- the pages -----------------------------------------------------------------------------------------------------------------------
Q = load('watersheds.json'); QM = load('watersheds-more.json'); QT = load('watershed-total.json'); REP = Q['report']; CLAIMS = sum(len(json.loads((W / 'print' / f'claims-{c}.json').read_text())) for c in EVERY)


def cover(at):
    """at: {part: (first page, last page)}"""
    f = plt.figure(figsize=(PW, PH)); f.text(L / PW, 9.75 / PH, 'Flood maps and\nbetter HAND models', size=34, weight='bold', va='top', linespacing=1.12); f.text(L / PW, 8.5 / PH, 'The 1 to 500-year floods of 15 cities in Utah, Texas and Alabama,\nand a study: can areas that flood statistically teach HAND how high the water gets?', size=11.5, va='top', color=SOFT, linespacing=1.5); rule(f, 7.85, 2); f.text(L / PW, 7.55 / PH, 'Harrison Stewart', size=14, weight='bold', va='center'); f.text(R / PW, 7.55 / PH, DAY, size=11, va='center', ha='right'); y = 7.05
    parts = [('summary', 'Summary', 'The theory, the new idea, and what the tests say'), ('theory', 'The theory', 'The link between HAND and FEMA\'s zones, the maps that show it, and what real floods say'), ('sub', 'A setting for every sub-watershed', 'The idea tested on reaches it never saw, and how to build it'), ('past', 'Where it has flooded before', 'Insurance claims, flood reports and satellites against the model'), ('next', 'Next steps', 'Ten things to do, in order'), ('spec', 'TabGIS spec sheet', 'What it can handle, and the same jobs on a computer'), ('compare', 'Often against deep', 'Eight comparison maps'), ('atlas', 'Flood atlas', 'Thirteen pages a city: overview, nine floods, a close-up, past floods, sub-watersheds')]
    f.text(L / PW, y / PH, 'Contents', size=13, weight='bold', va='center'); f.text(R / PW, y / PH, 'Page', size=9, color=SOFT, va='center', ha='right'); y -= 0.2
    for k, n, what in parts:
        rule(f, y, 0.4); f.text(L / PW, (y - 0.15) / PH, n, size=10.5, weight='bold', va='center'); f.text(L / PW, (y - 0.33) / PH, what, size=8.4, color=SOFT, va='center'); f.text(R / PW, (y - 0.23) / PH, str(at.get(k, '')), size=12, weight='bold', va='center', ha='right'); y -= 0.45
    y -= 0.02; cities = [(CITY[c], at.get(c)) for c in ('provo', 'saltlake', 'stgeorge', 'ogden', 'logan', 'kerrville', 'braunfels', 'houston', 'dallas', 'austin', 'tuscaloosa', 'montgomery', 'selma', 'elba', 'huntsville')]
    for i, (c, n) in enumerate(cities): x = L + (i // 5) * 2.5; f.text((x + 0.1) / PW, (y - 0.12 - (i % 5) * 0.185) / PH, c, size=9, va='center'); f.text((x + 1.75) / PW, (y - 0.12 - (i % 5) * 0.185) / PH, str(n or ''), size=9, weight='bold', va='center', ha='right')
    y -= 1.1; rule(f, y, 0.6); y -= 0.13; core = at.get('core', '')
    y = words(f, L, y, 'How to print', R - L, 10, True, gap=0.03); words(f, L, y, f'US Letter, both sides, "Actual size" (100%), so the scales on the maps stay true. There is room on the left for a hole punch. Pages 1 to {core} are the study alone. The maps also read in black and white: darker is always deeper or more often; the study maps with several colors are better in color.', R - L, 8.8)
    f.text(L / PW, 0.44 / PH, 'Screening maps and research. Not for design, insurance or permits, and not FEMA maps.', size=6, color=SOFT, va='center'); return f


def summary():
    f = page('Summary', 'What was asked, what was done, and what holds', ''); t, t2 = total('raw100', EVERY), QT['mix100']['All']; w = 3.5; x2 = L + 3.88; y = 9.8
    y = block(f, L, y, 'The theory', ['HAND turns a flow into a water level, and the level into a flood map. It uses one rating curve per stream, made from terrain and a guessed roughness.', 'The theory: areas that flood statistically, FEMA\'s zones, show where those curves are wrong. Correct the curves with them, and HAND will predict other floods better, from the same flow in cfs.'], w, 9.9)
    y = block(f, L, y, 'What was done', [f'{Q["n"]:,} river reaches with a FEMA study, in 15 cities. Every correction is judged on something it never saw: another reach, another city, another flood size, or a real flood.', 'The score is the overlap: the area both maps show, divided by the area either shows. 1 is a perfect match, 0 is none.'], w, 9.9)
    y = block(f, L, y, 'What holds', [f'There is a link. HAND\'s level and the level that fits FEMA go together (rank correlation 0.57).', f'HAND finds {t["hit"] / (t["hit"] + t["miss"]):.0%} of FEMA\'s 1% zone today. Its misses have reasons: rivers cut out as reservoirs (34%) and larger rivers backing up into small streams (29%).', f'Curves corrected with the 1% zone predict the 0.2% flood much better: overlap {csi("raw500", EVERY):.2f} before, {csi("own500", EVERY):.2f} after.'], w, 9.9)
    y = block(f, L, y, 'What does not hold yet', ['The correction does not make water levels at gauges or for Hurricane Harvey more accurate. It fixes extents, not single levels.', 'Where FEMA has mapped the 1% zone, that zone alone is the better guess for the 0.2% flood (0.80). The gain of HAND is for flows and streams FEMA never mapped.'], w, 9.9)
    y = 9.8; y = block(f, x2, y, 'The new idea: a setting for every sub-watershed', ['Give each sub-watershed (USGS HUC12) its own values for terrain and land cover, and build custom HAND parameters from them.', f'It works, with a condition. Set from FEMA\'s zone on other reaches of the same sub-watershed, the overlap goes from {REP["raw"]["all"]:.2f} to {REP["fitted, two"]["all"]:.2f}. Reach by reach it is the first fix that also helps in Utah.', f'The condition: some streams nearby must have been studied. Terrain and land cover alone bring {REP["learned from the land only"]["all"]:.2f}, and sorting the land into kinds brings nothing.', f'On finished maps HAND then finds {t2["found"]:.0%} of FEMA\'s zone instead of {QT["raw100"]["All"]["found"]:.0%} (overlap {QT["raw100"]["All"]["overlap"]:.2f} to {t2["overlap"]:.2f}). It helps most where HAND is weakest and hurts where it was already good.', 'One setting for a whole city did as well as one for each sub-watershed. So what counts is learning from places nearby. How near is still open.'], w, 9.9)
    y = block(f, x2, y, 'Against real flood damage', [f'{CLAIMS:,} insurance claims since 1978 were set against the maps: {QT["claims"]["raw"]["inside"]:.0%} lie in block groups that HAND floods today, {QT["claims"]["mix"]["inside"]:.0%} after the correction. But the corrected maps also flood more homes, so the claims do not prove a gain (link {QT["claims"]["raw"]["median"]:.2f} before, {QT["claims"]["mix"]["median"]:.2f} after; FEMA {QT["claims"]["FEMA"]["median"]:.2f}).'], w, 9.9)
    y = block(f, x2, y, 'What to do next', ['First put back what HAND leaves out: backwater from large rivers, with levees, and the reservoir rivers. Settings of 40 and more times NOAA\'s roughness are standing in for these today.', 'Then set the parameters by sub-watershed, on finished maps instead of reach by reach, and only where HAND is poor.', 'Then judge by measured levels, not only by extents.'], w, 9.9)
    return f


def link():
    r = np.load(S / 'result.npz', allow_pickle=True); f = page('The link, and the first test', f'{len(r["now"]):,} river reaches with a FEMA study, in 15 cities of Alabama, Texas and Utah', 'T-1'); ft = 3.28084; a = axes(f, L + 0.45, 5.05, 4.0, 4.4, 'HAND\'s level against the one that fits FEMA', 'One dot a reach. 1% flood, height above the stream in feet'); k = np.random.default_rng(1).permutation(len(r['now'])); a.scatter(r['now'][k] * ft, r['best'][k] * ft, s=5 + 5 * np.clip(np.log10(r['q'][k]), 0, 4), color=BLUE, alpha=0.4, lw=0.3, ec='white'); a.set(xscale='log', yscale='log', xlim=(0.3, 100), ylim=(0.3, 100), xlabel='HAND\'s level, NOAA\'s rating curve (ft)', ylabel='Level that fits FEMA\'s 1% zone best (ft)'); a.plot([0.3, 100], [0.3, 100], color=INK, lw=0.9)
    for v in (a.xaxis, a.yaxis): v.set_major_formatter(lambda q, _: f'{q:g}')
    a.text(0.36, 72, 'Rank correlation 0.57', size=9.5, weight='bold'); a.text(0.36, 53, 'Larger dots: larger flows', size=8, color=SOFT); a.text(0.45, 22, 'HAND too low', size=9, bbox=dict(fc='white', ec='none', alpha=.85, pad=1.5)); a.text(20, 0.8, 'HAND too high', size=9, ha='center', bbox=dict(fc='white', ec='none', alpha=.85, pad=1.5)); x = 5.55; y = 9.85
    y = block(f, x, y, 'How to read it', ['On the line HAND\'s level is right. Most dots lie above it: HAND is too low for them. In the middle FEMA\'s level is 1.7 times HAND\'s.', 'The dots do not scatter at random. They rise together, so one can be told from the other.'], 2.55, 8.8); y = block(f, x, y, 'What goes with the error', ['The smaller the stream, the more HAND is too low. Slope matters little.', 'Within 3 mi of a river five times as large, HAND finds 17% of the zone. Elsewhere it finds 56%.'], 2.55, 8.8)
    rows = []
    for title, old, new in (('0.2% flood, each reach taught by its own 1% zone', 'raw500', 'own500'), ('1% flood, a rule from the other cities', 'raw100', 'rule100')): rows += [(title,), *((n, csi(old, c), csi(new, c)) for n, c in (('All 15 cities', EVERY), *((s, v.split()) for s, v in STATES.items())))]
    b = axes(f, L + 1.0, 1.05, 3.6, 3.0, 'The test: overlap with FEMA on finished maps', '1 is a perfect match, 0 is none'); before_after(b, rows); key(f, L + 1.0, 0.68); y = 4.55; x = 5.55; y = block(f, x, y, 'What the test says', ['Upper half: learned from one flood, applied to a larger one. Better in all three states.', 'Lower half: carried to a city it has not seen. It helps Alabama, does little in Texas and hurts Utah. A rule has to know the landscape it is used in. That led to the sub-watershed idea.'], 2.55, 8.8)
    y = block(f, x, y, 'Known before', ['Richardson and Beighley (2024) fitted HAND to FEMA\'s maps in North Carolina: agreement rose from 47% to 76% on the maps used for the fit. Here every number is from what the fit never saw.'], 2.55, 8.2); return f


def evidence():
    r = np.load(S / 'result.npz', allow_pickle=True); f = page('Where the error comes from, and what real floods say', 'Above: what FEMA\'s zones reveal. Below: gauges and high-water marks, which know nothing of FEMA\'s maps', 'T-10'); M = [load(f'mosaic-{c}.json')['raw100'] for c in EVERY]; miss = sum(x['miss'] for x in M); gone, near = sum(x['miss_gone'] for x in M) / miss, sum(x['miss_near'] for x in M) / miss
    a = axes(f, L + 1.55, 7.4, 1.75, 1.75, f'HAND misses {miss / 2.58999:.0f} of {(miss + sum(x["hit"] for x in M)) / 2.58999:.0f} square miles', 'Share of the missed part of FEMA\'s 1% zone'); a.title_.set_x(L / PW); f.texts[-1].set_x(L / PW); v = [gone, near, 1 - gone - near]; a.barh([2, 1, 0], v, 0.5, color=BLUE); a.set(xlim=(0, 0.5), yticks=[2, 1, 0], xticks=[]); a.set_yticklabels(['River cut out of HAND\nas a reservoir', 'A much larger river\nis close (backwater)', 'Other: flow, roughness,\nchannel, FEMA itself'], size=8.3); a.grid(visible=False); a.spines['bottom'].set_visible(False); a.tick_params(length=0)
    for y, q in zip((2, 1, 0), v): a.text(q + .012, y, f'{q:.0%}', va='center', size=10.5, weight='bold')
    b = axes(f, 4.75, 6.7, 3.3, 2.45, 'The smaller the stream, the more HAND is too low', 'Level that fits FEMA divided by HAND\'s. Line: median of ten groups'); q = r['q'] * 35.3147; ratio = r['best'] / r['now']; b.scatter(q, ratio, s=6, color=BLUE, alpha=.3, lw=0); e = np.quantile(q, np.linspace(0, 1, 11)); g = [(q >= e[i]) & (q <= e[i + 1]) for i in range(10)]; b.plot([np.median(q[k]) for k in g], [np.median(ratio[k]) for k in g], color=INK, lw=1.6, marker='o', ms=4, mec='white'); b.axhline(1, color=SOFT, lw=.8); b.set(xscale='log', yscale='log', ylim=(.08, 60), xlim=(10, q.max() * 1.3), xlabel='1% flow (cfs)'); b.xaxis.set_major_formatter(lambda z, _: f'{z:,.0f}'); b.yaxis.set_major_formatter(lambda z, _: f'{z:g}×')
    G = load('gauges.json'); real, hand, fixed = (np.concatenate([x[k] for x in G]) * 3.28084 for k in ('real', 'hand', 'fixed')); c = axes(f, L + .5, 2.05, 3.0, 3.35, 'Gauges: how far does the river rise?', f'{len(real)} large peaks at {len(G)} USGS gauges'); lim = (.3, 60); c.scatter(real, np.clip(hand, .3, None), s=8, color=BLUE, alpha=.4, lw=0); c.plot(lim, lim, color=INK, lw=.9); c.set(xscale='log', yscale='log', xlim=lim, ylim=lim, xlabel='Measured rise above the 2-year flood (ft)', ylabel='Rise from HAND\'s curve, same flow (ft)')
    for z in (c.xaxis, c.yaxis): z.set_major_formatter(lambda q, _: f'{q:g}')
    words(f, L, 1.52, f'HAND rises 0.80 times as much as the river did; corrected, 0.92 times. The typical miss stays: {np.median(abs(hand - real)):.1f} ft before, {np.median(abs(fixed - real)):.1f} ft after.', 3.6, 8.6); h = np.load(S / 'harvey-result.npz', allow_pickle=True); up = h['up']; x = 4.75; f.text(x / PW, 5.76 / PH, 'Hurricane Harvey, 2017', size=10, weight='bold'); f.text(x / PW, 5.57 / PH, f'{len(up)} USGS high-water marks near Houston', size=7.8, color=SOFT); y = 5.25
    for head, p, q in (('of the marks shown under water: better', f'{(h["raw"] > 0).mean():.0%}', f'{(h["new"] > 0).mean():.0%}'), ('typical miss of the level: no better', f'{np.median(abs(h["raw"] - up)) * 3.28084:.1f} ft', f'{np.median(abs(h["new"] - up)) * 3.28084:.1f} ft'), ('middle of the errors: from too low to too high', f'{np.median(h["raw"] - up) * 3.28084:+.1f} ft', f'{np.median(h["new"] - up) * 3.28084:+.1f} ft')): f.text(x / PW, y / PH, f'{p} to {q}', size=14, weight='bold', va='center'); f.text(x / PW, (y - .23) / PH, head, size=8.6, color=SOFT, va='center'); y -= .62
    block(f, x, y + .02, 'What this means', ['FEMA\'s zones fix the average level and the extent. They do not fix the errors of single places.', 'One zone gives one point of a curve. A curve needs several: a small flood, a middle one, a large one.', 'Harvey is one event, larger than the 0.2% flood in places. More floods are needed.'], 3.35, 8.8); return f


def idea():
    f = page('A setting for every sub-watershed', f'The idea, tested: {Q["n"]:,} reaches in {Q["subs"]} sub-watersheds (USGS HUC12) of 15 cities', 'S-1'); y = block(f, L, 9.85, 'The idea', ['Give each sub-watershed values for its terrain and land, and build custom HAND parameters for it. The parameter is one number: how many times rougher than NOAA assumes. It moves every rating curve in the sub-watershed up or down.', 'It can be set in two ways: fitted to FEMA\'s zone on some streams of the sub-watershed, or read from the land itself (slope, relief, flat ground, stream density, town, forest, wetland, crops).'], 7.38, 9)
    names = [('raw', 'HAND today'), ('one number for all', 'One setting for everything'), ('3 kinds of land', 'A setting for each kind of land'), ('learned from the land only', 'Learned from terrain and land cover'), ('fitted', 'Fitted to each sub-watershed, one number'), ('fitted, two', '... two: small streams and rivers'), ('one a city', 'Fitted to each city, one number'), ('learned from both', 'Learned from the reach and the land'), ('S', '... then moved for each sub-watershed'), ('C', '... then moved for each city'), ('ceiling: every reach by itself', 'The best any setting can do')]
    val = {k: (v['all'], v['gain'], [v[s] for s in STATES]) for k, v in REP.items()}
    for k, n in (('S', 'sub-watershed 1e+06'), ('C', 'city 1e+06')): v = QM['shift'][n]; val[k] = (v['all'], v['over_raw'], [v[s] for s in STATES])
    a = axes(f, L + 2.65, 4.6, 2.55, 3.55, 'Overlap with FEMA\'s 1% zone, on reaches the method has not seen', 'Bar: all cities. Line: 90% range of the gain, drawing the cities again and again'); a.title_.set_x(L / PW); f.texts[-1].set_x(L / PW); raw = val['raw'][0]
    for i, (k, n) in enumerate(names):
        v, g, st = val[k]; new = k in ('fitted', 'fitted, two', 'S'); a.barh(-i, v, .62, color=BLUE if new else '#c9c9c9', ec='none')
        if k != 'raw': a.plot([raw + g[1], raw + g[2]], [-i, -i], color=INK, lw=1.1); a.plot([raw + g[1]] * 2, [-i - .13, -i + .13], color=INK, lw=1.1); a.plot([raw + g[2]] * 2, [-i - .13, -i + .13], color=INK, lw=1.1)
        for j, q in enumerate((v, *st)): f.text((6.45 + j * .5) / PW, (4.6 + 3.55 * (1 - (i + .5) / len(names))) / PH, f'{q:.2f}', size=8.6, weight='bold' if j == 0 else 'normal', ha='right', va='center')
    a.axvline(raw, color=INK, lw=.8, ls=(0, (3, 2))); a.set(xlim=(0, .85), ylim=(-len(names) + .5, .5), yticks=[-i for i in range(len(names))]); a.set_yticklabels([n for _, n in names], size=8.6); a.grid(axis='y', visible=False); a.tick_params(axis='y', length=0)
    for j, h in enumerate(('All', 'Ala.', 'Texas', 'Utah')): f.text((6.45 + j * .5) / PW, 8.24 / PH, h, size=8.3, weight='bold', ha='right', va='bottom')
    y1 = block(f, L, 4.1, 'It works', [f'Fitted to other reaches of the same sub-watershed, the overlap rises from {raw:.2f} to {val["fitted, two"][0]:.2f}, in all three states. On the 0.2% flood it rises from {REP["raw"]["rare"]:.2f} to {REP["fitted, two"]["rare"]:.2f}.', f'On top of the learned rule it reaches {val["S"][0]:.2f} and is better than today in 14 of 15 cities.', f'It is not luck: with made-up sub-watersheds, reaches of a city thrown together at random, the result is {QM["fake"][0]:.2f} (at best {QM["fake"][2]:.2f}), with the real ones {REP["fitted"]["all"]:.2f}.', f'{Q["between"]:.0%} of all differences between reaches lie between sub-watersheds. By chance it would be {Q["chance"]:.0%}.'], 3.5, 8.8)
    block(f, L + 3.88, 4.1, 'But', [f'Whole cities do as well ({val["two a city"][0]:.2f} with two numbers, {val["C"][0]:.2f} on top of the rule). Sub-watersheds are smaller, but each has fewer studied streams: 10 in the middle.', f'Terrain and land cover alone bring only {val["learned from the land only"][0]:.2f}, and kinds of land bring nothing. The land says something, but not enough by itself.', 'Reaches of one sub-watershed often come from the same FEMA study. Part of the gain may be that study\'s habits, not the river\'s.', 'Many of the best numbers are far above any real roughness. They stand in for something HAND lacks, mostly backwater.'], 3.5, 8.8); return f


def meaning():
    f = page('Where the settings help, and what the land says', 'Finished maps, on which every cell can flood from any river: a harder test than reach by reach', 'S-2'); c = lambda r: r['hit'] / (r['hit'] + r['false'] + r['miss']); D = {k: load(f'watershed-{k}.json') for k in EVERY}; rows = [('All 15 cities', QT['raw100']['All']['overlap'], QT['mix100']['All']['overlap'])]      # noqa: E731
    for s, v in STATES.items(): rows += [(s,), *((CITY[k], c(D[k]['score']['raw100']), c(D[k]['score']['mix100'])) for k in sorted(v.split(), key=lambda k: c(D[k]['score']['raw100'])))]
    a = axes(f, L + 1.05, 4.15, 2.75, 5.2, 'Overlap with FEMA\'s 1% zone, city by city', 'Learned rule, moved for each sub-watershed. Never with a reach\'s own zone'); a.title_.set_x(L / PW); f.texts[-1].set_x(L / PW); before_after(a, rows, (-.06, .9)); key(f, L + .5, 3.72); x = 5.0; w = R - x
    y = block(f, x, 9.8, 'It helps where HAND is weakest', ['The largest gains are at Montgomery, Selma and Huntsville, on wide flat valleys where large rivers back up. There HAND misses most of the flood today.', 'Where HAND was already good (Tuscaloosa, Elba, St. George) it floods too much afterwards. The settings were chosen reach by reach, but on a finished map the reaches overlap, and too much from one is not taken back by another.', f'Over all: {QT["raw100"]["All"]["found"]:.0%} of the zone found before, {QT["mix100"]["All"]["found"]:.0%} after. False alarms: {QT["raw100"]["All"]["false"]:.0%} before, {QT["mix100"]["All"]["false"]:.0%} after.', f'Utah gains reach by reach, but its finished maps do not: {QT["raw100"]["Utah"]["overlap"]:.2f} before, {QT["mix100"]["Utah"]["overlap"]:.2f} after.', f'0.2% flood: overlap {QT["raw500"]["All"]["overlap"]:.2f} before, {QT["mix500"]["All"]["overlap"]:.2f} after.'], w, 8.8)
    y = block(f, x, y, 'What follows', ['Set the parameters on the finished map, all reaches of a sub-watershed together.', 'Leave a sub-watershed alone when HAND already fits there.'], w, 8.8); I = QM['inside']; label = dict(wet='Wetland', town='Town', streams='Stream density', crops='Crops', forest='Forest', relief='Relief', hollow='Hollow ground', dry='Shrub and bare', flat='Flat ground', slope='Slope'); mark = lambda v: f'{v[0]:+.2f}' + ('*' if v[1] < .05 else '')      # noqa: E731
    f.text(L / PW, 3.36 / PH, 'What goes with a high setting?', size=10, weight='bold'); y = table(f, L, 3.24, [('Of the sub-watershed', 1.45, 'l'), ('All 55', .62, 'r'), (f'Ala. {I["Alabama"]["n"]}', .66, 'r'), (f'Texas {I["Texas"]["n"]}', .7, 'r'), (f'Utah {I["Utah"]["n"]}', .62, 'r')], [(label[n], (mark(Q['link'][n]),), mark(I['Alabama'][n]), mark(I['Texas'][n]), mark(I['Utah'][n])) for n in sorted(label, key=lambda n: -abs(Q['link'][n][0]))], 7.8)
    block(f, x, 3.42, 'How to read the table', ['Rank correlation between the land and the setting for small streams, in sub-watersheds with four or more: +1 always together, 0 no link, -1 opposite. A star: unlikely to be chance (5% level, ten tests a column, so one false star in two columns is normal).', 'Wetland stands out: where the ground is wet, HAND is too low. That fits backwater and flat valleys, and it holds in Texas alone too. Much of the rest is the difference between the states: town changes sign from Alabama to Texas.'], w, 8.6); return f


def recipe():
    f = page('How to build the settings', 'A recipe that can be repeated for any HUC8 with NOAA\'s HAND data and some FEMA studies', 'S-3'); steps = [('Outline', 'Take the HUC12 sub-watersheds of the HUC8. Give each stream reach to the one it runs through.', 'USGS Watershed Boundary Dataset'), ('Land values', 'For each: relief, slope, share of flat ground, hollow ground, stream density, town, forest, wetland, crops, bare ground.', 'USGS elevation, NLCD 2021'), ('Known floods', 'For each reach with a detailed FEMA study: which cells the 1% zone covers. Leave rough zones without a study out.', 'FEMA National Flood Hazard Layer'), ('First guess', 'A rule learned in other regions gives each reach a multiplier from its flow, slope, size and land. It is the start where nothing is known.', 'This study, 15 cities'), ('Fit', 'Move all reaches of a sub-watershed by one amount, so that their finished map fits the known zone best. Few studied reaches: move less, and lean on the first guess.', 'Weight 1 km² of flooded land'), ('Test', 'Leave a fifth of the reaches out, five times. Keep the setting only if the ones left out get better. Else keep NOAA\'s curve.', 'Overlap; then gauges'), ('Use', 'Divide the flow in the rating curve by the multiplier. Every flow, from any forecast, then gives the corrected level and map.', 'HAND Flood Modeler in TabGIS')]
    y = table(f, L, 9.8, [('', .28, 'l'), ('Step', 1.05, 'l'), ('What to do', 4.05, 'l'), ('Data', 2.0, 'l')], [((str(i),), (a,), b, c) for i, (a, b, c) in enumerate(steps, 1)], 8.8) - .15
    y = words(f, L, y, 'What the parameters could be', 7.38, 10.8, True, gap=.06); y = table(f, L, y, [('Parameter', 1.75, 'l'), ('What it stands for', 2.75, 'l'), ('Tested here', .95, 'l'), ('What to expect', 1.93, 'l')], [(('Roughness of small streams',), 'Brush, culverts, bends; today also backwater', 'yes', 'Large gain in wet, flat land'), (('Roughness of rivers',), 'Usually below NOAA\'s: large rivers come out too high', 'yes', 'Small gain, but it keeps large rivers from spreading too far'), (('Backwater reach',), 'How far a large river fills its side valleys', 'first try', 'Largest gain in Alabama; needs levees'), (('Channel depth below the water',), 'Laser elevation stops at the water surface', 'no', 'Better small floods (1 to 10 years)'), (('Roughness that grows with depth',), 'Channel first, then fields and woods', 'no', 'Better rise at gauges'), (('Loss into fans and pipes',), 'Canyon creeks that sink in or run under a city', 'no', 'Utah, where nothing else helped')], 8.6) - .15
    ex = Q['final']; best = sorted((k for k, v in ex.items() if v['small'] is not None and v['river'] is not None and v['reaches'] >= 12), key=lambda k: -(ex[k]['after'] - ex[k]['before'])); L_ = {p: load(f'landscape-{p}.json') for p in EVERY}; choose = best[:4] + best[-2:]
    y = words(f, L, y, 'Six of them: the four that gained most, and the two that lost', 7.38, 10.8, True, gap=.06); x_ = lambda m: '>250' if m > 250 else f'{m:.1f}' if m < 9.95 else f'{m:.0f}'      # noqa: E731
    table(f, L, y, [('Sub-watershed', 2.3, 'l'), ('City', 1.05, 'l'), ('Reaches', .65, 'r'), ('Wetland', .7, 'r'), ('Town', .55, 'r'), ('Streams ×', .72, 'r'), ('Rivers ×', .65, 'r'), ('Overlap', .76, 'r')], [((L_[k.split()[0]][k.split()[1]]['name'],), CITY[k.split()[0]], str(ex[k]['reaches']), f'{L_[k.split()[0]][k.split()[1]]["wet"]:.0%}', f'{L_[k.split()[0]][k.split()[1]]["town"]:.0%}', x_(ex[k]['small']), x_(ex[k]['river']), f'{ex[k]["before"]:.2f} to {ex[k]["after"]:.2f}') for k in choose], 8.2); return f


def history():
    f = page('Where it has flooded before', 'Flood insurance claims since 1978, Weather Service reports since 1996, and water seen by satellites since 1984', 'H-1'); D = {k: load(f'watershed-{k}.json') for k in EVERY}; storms = json.loads((W / 'print' / 'storms.json').read_text()); rows = []; allc = paid = 0; cause = {}
    for s in ('Utah', 'Texas', 'Alabama'):
        for k in STATES[s].split():
            c = json.loads((W / 'print' / f'claims-{k}.json').read_text()); allc += len(c); p = sum(r[3] for r in c); paid += p; y = {}
            for r in c: y[r[1][:4]] = y.get(r[1][:4], 0) + 1; cause[r[4]] = cause.get(r[4], 0) + 1
            top = max(y, key=y.get); q = D[k]['claims']; ok = D[k]['with'] >= 10; n = lambda v: '' if v is None or not ok else f'{v:.2f}'; rows.append(((CITY[k],), f'{len(c):,}', f'${p / 1e6:,.1f} M' if p > 1e6 else f'${p / 1e3:,.0f} K', top, f'{y[top] / len(c):.0%}', str(sum(z['place'] == k for z in storms)), n(q['raw']['rho']), n(q['mix']['rho']), n(q['FEMA']['rho'])))      # noqa: E731
    rows.append((('All 15',), f'{allc:,}', f'${paid / 1e6:,.0f} M', '', '', str(len(storms)), (f'{QT["claims"]["raw"]["median"]:.2f}',), (f'{QT["claims"]["mix"]["median"]:.2f}',), (f'{QT["claims"]["FEMA"]["median"]:.2f}',)))
    y = table(f, L, 9.8, [('City', 1.35, 'l'), ('Claims', .7, 'r'), ('Paid', .95, 'r'), ('Worst\nyear', .65, 'r'), ('of all\nclaims', .65, 'r'), ('Flood\nreports', .7, 'r'), ('Link with\nHAND today', .82, 'r'), ('with HAND\ncorrected', .82, 'r'), ('with FEMA\'s\n1% zone', .74, 'r')], rows, 8.6) - .05
    y = words(f, L, y, 'Link: rank correlation over census block groups between the share of land under water on the map and claims per home. 0 is no link, 1 perfect; "All 15" is the middle city. Empty: fewer than ten block groups with claims. Dollars of the time of each flood.', 7.38, 7.8, color=SOFT) - .1; w = 3.5; y0 = y
    block(f, L, y0, 'What the record says', ['Claims are the only record here that no flood map took part in making. They show that maps and damage do go together, but loosely, FEMA\'s zone a little better than HAND.', f'HAND today reaches block groups with {QT["claims"]["raw"]["inside"]:.0%} of the claims and {QT["claims"]["raw"]["homes"]:.0%} of the homes. Corrected, it reaches {QT["claims"]["mix"]["inside"]:.0%} of the claims, but also {QT["claims"]["mix"]["homes"]:.0%} of the homes. That is wider, not sharper.', f'{allc - len(json.loads((W / "print" / "claims-houston.json").read_text())):,} claims are outside Houston. One city holds most of the record, and three storms hold most of Houston: 2001, 2015 and 2017.'], w, 8.8)
    block(f, L + 3.88, y0, 'Why the link is loose', ['Many claims come from rain that could not drain, far from any river. HAND models rivers only.', 'Claims exist only where people bought insurance. Inside FEMA\'s zone a mortgage demands it, so FEMA\'s zone looks better here than it is.', 'A block group is large. A flood along its creek colors all of it.', 'Page 11 of each city in the atlas maps the claims, the reports and the satellites\' water over the modeled 100-year flood.'], w, 8.8); return f


NEXT = [('Let big rivers fill their side valleys', '29% of the missed area is close to a much larger river. A first try lifts Alabama to 0.64 and hurts Dallas, where levees hold the river.', 'Add levees and a sloping water surface. Score all 15 cities again.', 'USGS elevation, National Levee Database'),
        ('Put reservoir rivers back into HAND', '34% of the missed area is beside rivers NOAA cuts out: the Alabama at Montgomery, the Tennessee at Huntsville.', 'Curves from the pool level and FEMA\'s flood elevations. Test on the 0.2% zone.', 'FEMA profiles, Corps and TVA pool levels'),
        ('Settings by sub-watershed, on finished maps', f'Reach by reach the overlap goes from 0.39 to 0.56, on finished maps only from {QT["raw100"]["All"]["overlap"]:.2f} to {QT["mix100"]["All"]["overlap"]:.2f}.', 'Fit all reaches of a sub-watershed together, after steps 1 and 2. Keep NOAA\'s curve where it already fits.', 'FEMA zones, HUC12'),
        ('Find the right size of a unit', 'A setting for each city did as well as one for each sub-watershed.', 'Fit HUC12, HUC10, HUC8 and ecoregions in 100 cities. Leave whole regions out.', 'FEMA zones and NOAA HAND, free for most of the country'),
        ('Give each curve several points', 'One zone fixes the extent, but at gauges the typical miss stays 1.4 ft.', 'Fit the 10% and 1% levels. Predict the 2% and 0.2% levels.', 'FEMA profiles, USGS ratings, HEC-RAS models'),
        ('Separate wrong flow from wrong level', 'NOAA\'s 1% flow and the gauges differ by a factor of two at a typical gauge. A fit hides that in the level.', 'Teach HAND with the flow FEMA used for its zone.', 'Flow tables in FEMA studies'),
        ('Roughness that changes with depth', 'HAND rises only 0.80 times as much as the real river.', 'One roughness for the channel, one for the land beside it. Judge the rise at 59 gauges.', 'USGS field measurements, NLCD'),
        ('Add the channel below the water', 'The deep part of the channel is missing, so small floods come out too high.', 'Estimate the depth from flow and width, check with surveys.', 'USGS measurements, bathymetry plugin'),
        ('A model for fans and city creeks', 'Salt Lake City and Provo stay under 0.20 with every method.', 'Treat canyon mouths apart: water that spreads, sinks in, or runs in pipes.', 'Utah storm drain maps, FEMA fan studies'),
        ('Judge by real floods, and show a range', 'Harvey: more marks shown wet, no smaller miss. Claims: wider, not sharper.', 'Ten or more floods with marks or radar images. Give a low, middle and high level.', 'USGS marks, radar satellites, SWOT')]


def steps():
    f = page('Next steps', 'Ten things to do, in order. Each starts from an error measured in this study, and each has a test it can fail', 'N-1'); y = table(f, L, 9.8, [('', .28, 'l'), ('Step', 1.6, 'l'), ('Why: what was found', 2.2, 'l'), ('How to test it', 1.95, 'l'), ('Data, all public', 1.35, 'l')], [((str(i),), (a,), b, c, d) for i, (a, b, c, d) in enumerate(NEXT, 1)], 8.4) - .1
    block(f, L, y, 'The order matters', ['Steps 1 and 2 repair what is missing. Only then do the settings of step 3 mean roughness, and only then can they be carried to streams no one has studied. Done the other way round, the settings learn to hide the missing parts, as they do today.'], 7.38, 8.8); return f


def main():
    out = W / 'white' / 'pages'; out.mkdir(parents=True, exist_ok=True); at = json.loads((W / 'white' / 'contents.json').read_text()) if (W / 'white' / 'contents.json').exists() else {}
    from specs import spec
    made = dict(cover=lambda: cover(at), summary=summary, link=link, evidence=evidence, idea=idea, meaning=meaning, recipe=recipe, history=history, steps=steps); only = sys.argv[1:]
    for n, make in made.items():
        if not only or n in only: g = make(); g.savefig(out / f'front-{n}.pdf'); plt.close(g); print(n, flush=True)
    if not only or 'spec' in only:
        for i, g in enumerate(spec(), 1): g.savefig(out / f'front-spec{i}.pdf'); plt.close(g); print('spec', i)


if __name__ == '__main__': main()
