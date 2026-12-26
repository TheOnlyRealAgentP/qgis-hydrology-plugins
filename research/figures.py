"""The two pages of charts and the research plan of the map set, in the look of the Flood study sheets. (matplotlib; after all other steps)"""
import json
import textwrap

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt                                                       # noqa: E402
import numpy as np                                                                    # noqa: E402

from correlate import W                                                               # noqa: E402

plt.rcParams.update({'font.family': 'Open Sans', 'font.size': 9, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.edgecolor': '#8a96a3', 'axes.labelcolor': '#1b2733', 'xtick.color': '#56697d', 'ytick.color': '#56697d', 'axes.grid': True, 'grid.color': '#e6eaee', 'grid.linewidth': 0.6, 'axes.axisbelow': True, 'pdf.fonttype': 42})
NAVY, INK, SOFT, BLUE, ORANGE = '#12355b', '#1b2733', '#56697d', '#1c5cab', '#eb6834'
STATES = {'Alabama': 'tuscaloosa montgomery selma elba huntsville', 'Texas': 'kerrville braunfels houston dallas austin', 'Utah': 'provo saltlake stgeorge ogden logan'}
M = {c: json.loads((W / 'study' / f'mosaic-{c}.json').read_text()) for s in STATES.values() for c in s.split()}


def total(run, cities): return {k: sum(M[c][run][k] for c in cities) for k in ('hit', 'false', 'miss')}


def csi(run, cities): t = total(run, cities); return t['hit'] / sum(t.values())


def page(title, sub, number):
    f = plt.figure(figsize=(17, 11)); m = 0.315; box = lambda x, y, w, h, **k: f.add_artist(plt.Rectangle((x / 17, y / 11), w / 17, h / 11, transform=f.transFigure, **k))      # noqa: E731
    box(m, 11 - m - 1.15, 17 - 2 * m, 1.15, color=NAVY); f.text(0.55 / 17, (11 - m - 0.36) / 11, title, color='white', size=22, weight='bold', va='center'); f.text(0.55 / 17, (11 - m - 0.83) / 11, sub, color='#d5e0ec', size=11, va='center')
    y = m + 0.55; f.add_artist(plt.Line2D([m / 17, 1 - m / 17], [y / 11] * 2, color=NAVY, lw=0.8)); box(m, m, 17 - 2 * m, 11 - 2 * m, fill=False, ec=NAVY, lw=2.4)
    for x, head, what in ((0.55, 'PROJECT', 'Teaching HAND with flood zones'), (5.6, 'PREPARED BY', 'Harrison Stewart'), (8.6, 'STATUS', 'Research, not for design'), (12.2, 'DATE', '25 December 2026'), (15.2, 'SHEET', number)): f.text(x / 17, (y - 0.16) / 11, head, size=6, color=SOFT, va='center'); f.text(x / 17, (y - 0.37) / 11, what, size=9.5, weight='bold', color=INK, va='center')
    return f


def words(f, x, y, s, wide, size=10.5, gap=0.19, **k):
    """Text from (x, y) down, in inches; returns where it ends. wide: letters in a line."""
    for line in textwrap.wrap(s, wide, break_on_hyphens=False): f.text(x / 17, y / 11, line, size=size, va='top', color=k.get('color', INK), weight=k.get('weight', 'normal')); y -= gap
    return y


def axes(f, x, y, w, h, title, sub=''):
    a = f.add_axes([x / 17, y / 11, w / 17, h / 11]); f.text(x / 17, (y + h + 0.52) / 11, title, size=12, weight='bold', color=INK); f.text(x / 17, (y + h + 0.27) / 11, sub, size=9, color=SOFT); return a


def case():
    r = np.load(W / 'study' / 'result.npz', allow_pickle=True); every = [c for s in STATES.values() for c in s.split()]; f = page('Can areas that flood statistically teach HAND?', f'The case in one page. {len(r["now"]):,} river reaches with a FEMA study, in 15 cities of Alabama, Texas and Utah', 'T-1'); t = total('raw100', every)
    y = 9.15; x = 0.6
    for head, body in (('The question', ['HAND turns a flow (cfs) into a water level, and the level into a flood map. Can the areas that flood statistically, FEMA\'s zones, tell us where its levels are wrong, so that other floods come out right?']),
                       ('The answer so far', [f'There is a link, and it can be used. HAND finds {t["hit"] / (t["hit"] + t["miss"]):.0%} of FEMA\'s 1% zone today. Its errors follow the size of the stream and what it flows into, so they can be learned.',
                                              f'Corrected with the 1% zone, HAND predicts the 0.2% flood much better: overlap {csi("raw500", every):.2f} before, {csi("own500", every):.2f} after. That flood was never used for the correction.',
                                              'A rule carried to a new city helps in Alabama, changes little in Texas and hurts in Utah.', 'Letting big rivers also fill their side valleys (sheet T-4) lifts Alabama to 0.64. In Texas and Utah it hurts so far.']),
                       ('What was known, what is new', ['Richardson and Beighley (2024) fitted HAND to FEMA\'s maps across North Carolina. Agreement rose from 47% to 76%, on the maps used for the fit. They name places without data as future work.', 'Here every correction is judged on what it never saw: another city, another flood size, a real hurricane.']),
                       ('The weak spot', ['On real floods the correction does not make water levels more accurate yet (sheet T-9). That is what the research plan is for (sheet T-10).'])):
        y = words(f, x, y, head, 60, 13, 0.27, weight='bold', color=NAVY)
        for b in body: y = words(f, x, y, b, 58, 10.5, 0.2) - 0.09
        y -= 0.14
    a = axes(f, 5.95, 1.75, 4.9, 6.75, 'The link: HAND\'s level against the one that fits FEMA', 'Each dot is a reach. 1% flood, height above the stream in feet'); ft = 3.28084; k = np.random.default_rng(1).permutation(len(r['now'])); size = np.clip(np.log10(r['q']), 0, 4)
    a.scatter(r['now'][k] * ft, r['best'][k] * ft, s=10 + 9 * size[k], color=BLUE, alpha=0.38, lw=0.4, ec='white'); a.set(xscale='log', yscale='log', xlim=(0.3, 100), ylim=(0.3, 100), xlabel='HAND\'s level, NOAA\'s rating curve (ft)', ylabel='Level that fits FEMA\'s 1% zone best (ft)'); a.plot([0.3, 100], [0.3, 100], color=INK, lw=1)
    for v in (a.xaxis, a.yaxis): v.set_major_formatter(lambda q, _: f'{q:g}')
    from scipy.stats import spearmanr
    a.text(0.36, 72, f'Rank correlation {spearmanr(r["now"], r["best"])[0]:.2f}', size=11, weight='bold', color=INK); a.text(0.36, 54, 'Larger dots: larger flows', size=9, color=SOFT); a.text(30, 23, 'equal', size=9, color=INK, rotation=45, ha='center', va='center'); tag = dict(size=10.5, color=INK, bbox=dict(fc='white', ec='none', alpha=0.85, pad=2)); a.text(0.45, 26, 'HAND too low', **tag); a.text(18, 0.75, 'HAND too high', ha='center', **tag)
    rows = [('0.2% flood, each reach taught\nby its own 1% zone', 'raw500', 'own500'), ('1% flood, rule from\nthe other cities', 'raw100', 'rule100')]; b = axes(f, 12.65, 1.75, 3.65, 6.75, 'The test: overlap with FEMA, before and after', 'Finished maps. 1 is perfect, 0 is no match'); at = 0; ticks, names = [], []
    for title, old, new in rows:
        b.text(0.0, at + 0.75, title, size=9.5, weight='bold', color=NAVY, va='center')
        for name, c in (('All 15 cities', every), *((s, v.split()) for s, v in STATES.items())):
            at -= 1; u, v = csi(old, c), csi(new, c); b.plot([u, v], [at, at], color='#b9c4cf', lw=2.5, zorder=1, solid_capstyle='round'); b.scatter([u], [at], s=62, color='white', ec=SOFT, lw=1.6, zorder=3); b.scatter([v], [at], s=70, color=BLUE if v >= u else ORANGE, zorder=4 if abs(v - u) > .02 else 2); ticks.append(at); names.append(name)
            lo, hi = sorted((u, v)); b.text(lo - 0.035, at, f'{lo:.2f}', ha='right', va='center', size=9, color=INK); b.text(hi + 0.035, at, f'{hi:.2f}', ha='left', va='center', size=9, color=INK)
        at -= 2.2
    b.set(xlim=(0, 1), ylim=(at + 0.2, 1.4), yticks=ticks); b.set_yticklabels(names, size=9.5, color=INK); b.grid(axis='y', visible=False); b.spines['left'].set_visible(False); b.tick_params(axis='y', length=0)
    y0 = at + 0.85; b.scatter([0.03], [y0], s=55, color='white', ec=SOFT, lw=1.6, clip_on=False); b.text(0.07, y0, 'before', size=9, va='center'); b.scatter([0.30], [y0], s=60, color=BLUE); b.text(0.34, y0, 'after, better', size=9, va='center'); b.scatter([0.68], [y0], s=60, color=ORANGE); b.text(0.72, y0, 'after, worse', size=9, va='center'); return f


def evidence():
    r = np.load(W / 'study' / 'result.npz', allow_pickle=True); every = [c for s in STATES.values() for c in s.split()]; f = page('Where the error comes from, and what real floods say', 'Left: what FEMA\'s zones reveal. Right: gauges and high-water marks, which know nothing of FEMA\'s maps', 'T-9')
    t = [M[c]['raw100'] for c in every]; miss = sum(x['miss'] for x in t); gone, near = sum(x['miss_gone'] for x in t) / miss, sum(x['miss_near'] for x in t) / miss
    a = axes(f, 2.95, 6.35, 4.75, 2.2, f'HAND misses {miss / 2.58999:.0f} of {(miss + sum(x["hit"] for x in t)) / 2.58999:.0f} square miles. Why?', 'Share of the missed part of FEMA\'s 1% zone, all 15 cities'); v = [gone, near, 1 - gone - near]; a.barh([2, 1, 0], v, 0.52, color=BLUE); a.set(xlim=(0, 0.5), yticks=[2, 1, 0], xticks=[]); a.set_yticklabels(['River cut out of HAND\nas a reservoir', 'A much bigger river\nis close (backwater)', 'Other: flow, roughness,\nchannel, FEMA itself'], size=9.5, color=INK); a.grid(visible=False); a.spines['bottom'].set_visible(False); a.tick_params(length=0)
    for y, q in zip((2, 1, 0), v): a.text(q + 0.008, y, f'{q:.0%}', va='center', size=12, weight='bold', color=INK)
    b = axes(f, 1.3, 1.65, 6.4, 3.5, 'The smaller the stream, the more HAND is too low', 'Level that fits FEMA divided by HAND\'s level. Line: median of ten equal groups'); q = r['q'] * 35.3147; ratio = r['best'] / r['now']; b.scatter(q, ratio, s=11, color=BLUE, alpha=0.3, lw=0); e = np.quantile(q, np.linspace(0, 1, 11)); mid = [np.median(ratio[(q >= e[i]) & (q <= e[i + 1])]) for i in range(10)]; b.plot([np.median(q[(q >= e[i]) & (q <= e[i + 1])]) for i in range(10)], mid, color=INK, lw=2, marker='o', ms=5, mec='white')
    b.axhline(1, color=SOFT, lw=1); b.set(xscale='log', yscale='log', ylim=(0.08, 60), xlim=(10, q.max() * 1.3), xlabel='1% flow (cfs)', ylabel='times HAND\'s level'); b.xaxis.set_major_formatter(lambda z, _: f'{z:,.0f}'); b.yaxis.set_major_formatter(lambda z, _: f'{z:g}×'); b.text(12, 1.12, 'right level', size=9, color=SOFT)
    g = json.loads((W / 'study' / 'gauges.json').read_text()); real, hand, fixed = (np.concatenate([x[k] for x in g]) * 3.28084 for k in ('real', 'hand', 'fixed')); c = axes(f, 9.35, 1.65, 3.1, 6.9, 'Gauges: how far does it rise?', f'{len(real)} large peaks at {len(g)} USGS gauges'); lim = (0.3, 60); c.scatter(real, np.clip(hand, 0.3, None), s=13, color=BLUE, alpha=0.4, lw=0); c.plot(lim, lim, color=INK, lw=1); c.set(xscale='log', yscale='log', xlim=lim, ylim=lim, xlabel='Measured rise above the 2-year flood (ft)', ylabel='Rise from HAND\'s curve, same flow (ft)')
    for z in (c.xaxis, c.yaxis): z.set_major_formatter(lambda q, _: f'{q:g}')
    c.text(0.36, 44, f'HAND rises {np.median([np.median(np.array(x["hand"]) / np.maximum(x["real"], .05)) for x in g]):.2f}× the real rise.', size=9.5, weight='bold', color=INK); c.text(0.36, 33, f'Corrected: {np.median([np.median(np.array(x["fixed"]) / np.maximum(x["real"], .05)) for x in g]):.2f}×.', size=9.5, color=INK); c.text(0.36, 24.5, f'Typical miss: {np.median(abs(hand - real)):.1f} ft before,\n{np.median(abs(fixed - real)):.1f} ft after.', size=9.5, color=INK, va='top')
    h = np.load(W / 'study' / 'harvey-result.npz', allow_pickle=True); up = h['up']; x = 13.2; f.text(x / 17, 9.07 / 11, 'Hurricane Harvey, 2017', size=12, weight='bold', color=INK); f.text(x / 17, 8.82 / 11, f'{len(up)} USGS high-water marks near Houston', size=9, color=SOFT); y = 8.2
    for head, p, q, good in (('of marks shown under water', f'{(h["raw"] > 0).mean():.0%}', f'{(h["new"] > 0).mean():.0%}', 'Better: fewer flooded places missed.'), ('typical miss of the level', f'{np.median(abs(h["raw"] - up)) * 3.28084:.1f} ft', f'{np.median(abs(h["new"] - up)) * 3.28084:.1f} ft', 'No better.'), ('middle of the errors', f'{np.median(h["raw"] - up) * 3.28084:+.1f} ft', f'{np.median(h["new"] - up) * 3.28084:+.1f} ft', 'From too low to too high.')):
        f.text(x / 17, y / 11, f'{p} to {q}', size=20, weight='bold', color=INK, va='center'); f.text(x / 17, (y - 0.36) / 11, head, size=10, color=SOFT, va='center'); f.text(x / 17, (y - 0.6) / 11, good, size=10, color=INK, va='center'); y -= 1.35
    y -= 0.05; y = words(f, x, y, 'What this means', 40, 12, 0.27, weight='bold', color=NAVY)
    for s in ('FEMA\'s zones fix the average level and the extent. They do not fix the errors of single places.', 'One zone gives one point of a curve. A curve needs several: a small flood, a middle one, a large one.', 'Harvey was larger than the 0.2% flood in places, and it moved between watersheds. It is a hard test, and one event is not enough.'): y = words(f, x, y, s, 37, 10, 0.19) - 0.1
    return f


PLAN = [('Let big rivers fill their side valleys', '29% of the missed area is close to a much bigger river. A first try, with the learned rule, raised Alabama from 0.40 to 0.64 (Huntsville from 0.26 to 0.72). It hurt Texas and Utah.', 'Add levees, a sloping water surface, and the timing of the two peaks. Score on all 15 cities again.', 'USGS elevation, National Levee Database, National Water Model'),
        ('Put reservoir rivers back into HAND', '34% of the missed area lies beside rivers NOAA cuts out as reservoirs: the Alabama at Montgomery, the Tennessee at Huntsville.', 'Build curves from the pool level and FEMA\'s base flood elevations. Test on the 0.2% zone.', 'FEMA flood profiles, Corps of Engineers and TVA pool levels'),
        ('Give each curve several points, not one', 'The 1% zone fixes the extent, but at gauges the typical miss stays 1.4 ft. One point cannot shape a curve.', 'Fit the 10% and 1% levels. Predict the 2% and 0.2% levels and the gauge records.', 'FEMA Flood Insurance Study profiles, USGS ratings, HEC-RAS models'),
        ('Separate wrong flow from wrong level', 'NOAA\'s 1% flows and the gauges differ by a factor of two at a typical gauge. A fit hides that error in the level.', 'Teach HAND with the flow FEMA used for its zone, then predict with the best flow for the day.', 'Flow tables in FEMA studies, USGS peak flows'),
        ('Roughness that changes with depth', 'HAND rises only 0.80 times as much as the real river in large floods.', 'One roughness for the channel, one for the fields and woods beside it, per reach. Judge the rise at 59 gauges.', 'USGS field measurements, National Land Cover Database'),
        ('Add the channel below the water', 'Laser elevation stops at the water surface, so the deep part of the channel is missing and small floods come out too high.', 'Estimate the hidden depth from flow and width, check it with surveyed sections.', 'USGS field measurements, surveys, our bathymetry plugin'),
        ('Learn by landscape, not by nation', 'The rule from other cities lifts Alabama from 0.39 to 0.53 and drops Utah from 0.29 to 0.13.', 'Train 100 or more cities by region. Leave out whole regions in the test.', 'FEMA zones, NOAA HAND, both free for most of the country'),
        ('Judge by real floods, and show a range', 'Harvey: more marks shown wet, but no smaller miss. A single line on a map hides that.', 'Ten or more floods with marks or satellite images. Give a low, middle and high level.', 'USGS high-water marks, radar satellites, SWOT river levels')]


def plan():
    f = page('Research plan: better levels from the same cfs', 'Eight ideas, the most promising first. Each one starts from an error measured in this study, and each has a test it can fail', 'T-10'); cols = ((0.55, ''), (1.1, 'Idea'), (4.35, 'Why: what this study found'), (9.0, 'How to test it'), (13.2, 'Data, all public')); y = 9.2
    for x, h in cols: f.text(x / 17, y / 11, h, size=11, weight='bold', color=NAVY)
    y -= 0.17
    for i, (idea, why, test, data) in enumerate(PLAN, 1):
        f.add_artist(plt.Line2D([0.55 / 17, 16.45 / 17], [y / 11] * 2, color='#c5d0db', lw=0.8)); top = y - 0.14; f.text(0.55 / 17, top / 11, str(i), size=17, weight='bold', color=BLUE, va='top'); words(f, 1.1, top - 0.02, idea, 30, 11.5, 0.22, weight='bold')
        for x, s, n in ((4.35, why, 60), (9.0, test, 54), (13.2, data, 42)): words(f, x, top, s, n, 10, 0.195)
        y -= 0.985
    return f


if __name__ == '__main__':
    for n, make in ((1, case), (9, evidence), (10, plan)): g = make(); g.savefig(W / 'pdf' / f'theory-{n}.pdf'); plt.close(g); print('sheet', n)
