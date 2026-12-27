"""The text and chart pages of a metropolitan packet, US Letter, for white paper, and the order of all its pages. (matplotlib; after metro.py scores and cut)

    packet_metro.py pages PLACE [NAMES...]     white/front/PLACE-front-*.pdf
    packet_metro.py order PLACE                white/order-PLACE.json: every page with its bookmark; the contents page reads it
"""
import collections
import json
import sys

import matplotlib.pyplot as plt
import numpy as np

from correlate import W
from letter import BLUE, DAY, INK, L, ORANGE, PH, PW, R, SOFT, axes, block, load, page, rule, table, words

PLACES = json.loads((W / 'places.json').read_text()); MI = 2.589988; GRAY = '#c9c9c9'
csi = lambda r: r['hit'] / (r['hit'] + r['false'] + r['miss'])                         # noqa: E731
found = lambda r: r['hit'] / (r['hit'] + r['miss'])                                    # noqa: E731
false = lambda r: r['false'] / (r['hit'] + r['false'])                                 # noqa: E731
mark = lambda r: f'{csi(r):.2f}' if r['hit'] + r['miss'] > .05 else '–'                   # noqa: E731  no zone of FEMA's there, no score
MAPS = (('raw100', 'HAND today'), ('spread100', '1. Large rivers fill side valleys'), ('rule100', '2. A rule from other cities'), ('mix100', '4. A setting for every sub-watershed'), ('labmove100', '5. HAND 2.0 (Lab 12), NOAA\'s flow'), ('lab100', 'HAND 2.0 with FEMA\'s water level'))
from metro_text import LAB, TEXT                                                            # noqa: E402  what was found, in words, for each area


def sheets(key, kind): return [k for k, p in PLACES.items() if p.get('of') == key and p['code'][1] == kind]


def order(key):
    """[(part, bookmark, [page names])]"""
    f = lambda n: f'{key}-front-{n}'; m = lambda *n: [f'{key}-{i:02d}' for i in n]; tables = [f(f'table{i + 1}') for i in range(pages_of_table(key))]      # noqa: E731
    out = [('cover', 'Contents', [f('cover')]), ('summary', 'Summary', [f('summary')]), ('index', 'Where the sheets lie', m(30, 31)), ('whole', 'The whole area: nine floods', m(*range(10))), ('past', 'Where it has flooded before', [f('history'), *m(11)]), ('often', 'Often against deep, and seen from space', m(13, 14)),
           ('study', 'HAND against FEMA, and the fixes', [f('scores'), *m(20, 21, 22, 23, 24)]), ('sub', 'A setting for every sub-watershed', [*m(12), *tables, *m(25)]), ('lab', 'HAND 2.0: Lab 12 on every river', [f('lab'), *m(26, 27, 28)]), ('next', 'Next steps', [f('steps')])]
    out += [(k, PLACES[k]['what'].replace('District ', f'{PLACES[k]["code"].split("-")[0]}-').replace(': ', ' '), [f'{k}-{i:02d}' for i in range(18) if i != 10]) for k in sheets(key, 'D')]
    return out + [('streets', 'Street sheets', [f'{k}-07' for k in sheets(key, 'S')])]


def numbers(key):
    at, n = {}, 1
    for k, _, fs in order(key): at[k] = n; n += len(fs)
    return at, n - 1


def cover(key):
    p = PLACES[key]; at, last = numbers(key); f = plt.figure(figsize=(PW, PH)); f.text(L / PW, 9.95 / PH, f'All of {p["city"]}', size=40, weight='bold', va='top'); f.text(L / PW, 9.13 / PH, TEXT[key]['cover'], size=11.5, va='top', color=SOFT, linespacing=1.5); rule(f, 8.42, 2); f.text(L / PW, 8.17 / PH, 'Harrison Stewart', size=14, weight='bold', va='center'); f.text(R / PW, 8.17 / PH, DAY, size=11, va='center', ha='right'); y = 7.8
    f.text(L / PW, y / PH, 'Contents', size=13, weight='bold', va='center'); f.text(R / PW, y / PH, 'Page', size=9, color=SOFT, va='center', ha='right'); y -= .2
    about = dict(summary='What the maps show, and what the study found', index='The districts and the street sheets on one map', whole='How often it floods, and the 1 to 500-year floods', past='Insurance claims, flood reports and satellites', often='How often against how deep; satellites against the model', study='Three fixes on maps, and the score of every map', sub='The multipliers, the land, and a map with them', lab='The Lab 12 corrections on every river with FEMA cross sections', next='What to do next, in order')
    for k, n, _ in order(key):
        if k not in about: continue
        rule(f, y, .4); f.text(L / PW, (y - .13) / PH, n, size=10, weight='bold', va='center'); f.text((L + 3.35) / PW, (y - .13) / PH, about[k], size=8.2, color=SOFT, va='center'); f.text(R / PW, (y - .13) / PH, str(at[k]), size=10.5, weight='bold', va='center', ha='right'); y -= .265
    y -= .12; d = sheets(key, 'D'); f.text(L / PW, y / PH, 'Districts: 17 pages each, 1 inch = 1.5 miles', size=10, weight='bold', va='center'); y -= .22; half = -(-len(d) // 2)
    for i, k in enumerate(d): x = L + i // half * 3.8; q = y - i % half * .2; f.text(x / PW, q / PH, PLACES[k]['code'], size=8.6, weight='bold', va='center'); f.text((x + .55) / PW, q / PH, PLACES[k]['what'].split(': ')[1], size=8.6, va='center'); f.text((x + 3.55) / PW, q / PH, str(at[k]), size=8.6, weight='bold', va='center', ha='right')
    y -= half * .2 + .1; s = sheets(key, 'S'); y = words(f, L, y, f'Street sheets: the 100-year flood with street names, 1 inch = 0.57 miles', R - L, 10, True, gap=.04); a, b = PLACES[s[0]]['code'], PLACES[s[-1]]['code']; y = words(f, L, y, f'{a} to {b} are pages {at["streets"]} to {last}. The page of a sheet is its number plus {at["streets"] - 1}. The map on page {at["index"] + 1} shows which sheet to take.', R - L, 8.8) - .06; rule(f, y, .6); y -= .12
    y = words(f, L, y, 'How to print', R - L, 10, True, gap=.03); words(f, L, y, f'US Letter, both sides, "Actual size" (100%), so the scales stay true. There is room on the left for a hole punch. Pages 1 to {at[d[0]] - 1} are the study of the whole area; after that, print only the districts you need. The flood maps also read in black and white: darker is always deeper or more often.', R - L, 8.8)
    f.text(L / PW, .44 / PH, 'Screening maps and research. Not for design, insurance or permits, and not FEMA maps.', size=6, color=SOFT, va='center'); return f


def summary(key):
    f = page('Summary', f'{PLACES[key]["city"]}: what was mapped, what was found, and what to be careful with', PLACES[key]['code']); s = load(f'score-{key}.json'); h = load(f'hand2-{key}.json'); w = 3.5
    for x, blocks in ((L, TEXT[key]['left']), (L + 3.88, TEXT[key]['right'])):
        y = 9.8
        for head, body in blocks: y = block(f, x, y, head, [b.format(**facts(key, s, h)) for b in body], w, 9.7)
    return f


def facts(key, s, h):
    c = json.loads((W / 'print' / f'claims-{key}.json').read_text()); q = load(f'watershed-{key}.json')['claims']; near = h['score']['near the studied rivers']; o = dict(claims=f'{len(c):,}', paid=f'{sum(r[3] for r in c) / 1e9:.1f} billion' if sum(r[3] for r in c) > 1e9 else f'{sum(r[3] for r in c) / 1e6:.1f} million', sections=f'{h["used"]:,}', km=f'{h["km"] / 1.609344:,.0f}', ratio=f'{h["ratio"]:.2f}', lowq=f'{h["middle"][0]:.2f}', highq=f'{h["middle"][1]:.2f}', districts=len(sheets(key, 'D')), streets=len(sheets(key, 'S')))
    for k, v in s.items():
        if isinstance(v, dict): o[k + '_o'], o[k + '_f'], o[k + '_x'] = f'{csi(v):.2f}', f'{found(v):.0%}', f'{false(v):.0%}'
    for k, v in near.items(): k = k.replace(' ', '_'); o['n_' + k], o['nf_' + k], o['nx_' + k] = f'{csi(v):.2f}', f'{found(v):.0%}', f'{false(v):.0%}'
    for k, v in h.get('rare', {}).items(): o['rare_' + k] = f'{csi(v):.2f}'
    for k in ('raw', 'mix', 'FEMA'): o['c_' + k] = '-' if q[k]['rho'] is None else f'{q[k]["rho"]:.2f}'; o['ci_' + k] = f'{q[k]["inside"] / max(q[k]["all"], 1):.0%}'; o['ch_' + k] = f'{q[k]["homes"] / max(q[k]["homes_all"], 1):.0%}'
    for a, b in (('sub_o', '_o'), ('sub_f', '_f'), ('sub_x', '_x')): o[a] = o[s['sub'] + '100' + b]
    o['rare_all'] = f'{csi(s["zone100 as 500"]):.2f}'; o['sub5_o'] = o[s['sub'] + '500_o']; r = s['raw100']; o['gone'], o['near'] = f'{r["miss_gone"] / r["miss"]:.0%}', f'{r["miss_near"] / r["miss"]:.0%}'; return o


def scores(key):
    s = load(f'score-{key}.json'); h = load(f'hand2-{key}.json'); f = page('Every map against FEMA', f'{PLACES[key]["city"]}: finished maps, the whole study square, reservoirs and rough zones left out', f'{PLACES[key]["code"]}.S'); have = [(s['sub'] + '100' if k == 'mix100' else k, n) for k, n in MAPS]; v = [csi(s[k]) for k, _ in have]
    a = axes(f, L + 2.6, 6.65, 2.6, 2.6, 'Overlap with FEMA\'s 1% zone', '1 is a perfect match, 0 is none. Gray: today. Orange: uses FEMA\'s own water level, so it is no forecast'); a.title_.set_x(L / PW); f.texts[-1].set_x(L / PW); a.barh([-i for i in range(len(v))], v, .6, color=[GRAY if k == 'raw100' else ORANGE if k == 'lab100' else BLUE for k, _ in have]); a.set(xlim=(0, max(v) * 1.12), yticks=[-i for i in range(len(v))], xticks=[]); a.set_yticklabels([n for _, n in have], size=8.8); a.grid(visible=False); a.spines['bottom'].set_visible(False); a.tick_params(length=0)
    for i, (k, _) in enumerate(have):
        a.text(v[i] + .006, -i, f'{v[i]:.2f}', va='center', size=9.5, weight='bold')
        for j, q in enumerate((found(s[k]), false(s[k]))): f.text((6.75 + j * .85) / PW, (6.65 + 2.6 * (len(v) - .5 - i + .02 + .0) / len(v)) / PH, f'{q:.0%}', size=9, ha='right', va='center')
    a.set_ylim(-len(v) + .5, .5)
    for j, t in enumerate(('of the zone\nfound', 'false\nalarms')): f.text((6.75 + j * .85) / PW, 9.29 / PH, t, size=7.8, weight='bold', ha='right', va='bottom')
    r = s['raw100']; g, n = r['miss_gone'] / r['miss'], r['miss_near'] / r['miss']; b = axes(f, L + 1.6, 4.1, 1.9, 1.6, f'HAND misses {r["miss"] / MI:.0f} of {(r["miss"] + r["hit"]) / MI:.0f} square miles', 'Why, as a share of what is missed'); b.title_.set_x(L / PW); f.texts[-1].set_x(L / PW); e = (g, n, 1 - g - n); b.barh([2, 1, 0], e, .5, color=BLUE); b.set(xlim=(0, max(e) * 1.2), yticks=[2, 1, 0], xticks=[]); b.set_yticklabels(['River cut out of HAND\nas a reservoir', 'A much larger river\nis close (backwater)', 'Other: flow, roughness,\nchannel, FEMA itself'], size=8.3); b.grid(visible=False); b.spines['bottom'].set_visible(False); b.tick_params(length=0)
    for y, q in zip((2, 1, 0), e): b.text(q + .012, y, f'{q:.0%}', va='center', size=10.5, weight='bold')
    x = 5.0; o = facts(key, s, h)
    y = 6.1
    for head, body in TEXT[key]['scores']: y = block(f, x, y, head, [t.format(**o) for t in body], R - x, 8.8)
    y = 3.62; f.text(L / PW, y / PH, 'The 0.2% flood', size=10, weight='bold'); table(f, L, y - .12, [('Map', 2.35, 'l'), ('Overlap', .75, 'r'), ('Found', .6, 'r')], [(n, f'{csi(s[k]):.2f}', f'{found(s[k]):.0%}') for k, n in (('raw500', 'HAND today'), ('own500', '3. Taught by the 1% zone'), (s['sub'] + '500', '4. A setting for every sub-watershed'), ('lab500', 'HAND 2.0, taught by the 1% sections'), ('zone100 as 500', 'FEMA\'s 1% zone alone')) if k in s], 8.4); return f


def lab(key):
    s = load(f'score-{key}.json'); h = load(f'hand2-{key}.json'); c = np.load(W / 'study' / f'hand2-{key}.npz')['check'] ; o = facts(key, s, h); near = h['score']['near the studied rivers']; f = page('HAND 2.0: from one river to every river', f'The Lab 12 corrections on {h["used"]:,} FEMA cross sections, {h["km"] / 1.609344:,.0f} miles of river', f'{PLACES[key]["code"]}.L'); w = 3.5
    y = block(f, L, 9.85, 'What Lab 12 found', LAB, w, 8.8)
    y = block(f, L, y, 'The three corrections', ['1. The real channel. The river line in the national data lies beside the river. River cells take the lowest ground within 150 ft.', '2. A water surface. The level is an elevation above the sea, carried along the river from one cross section to the next, not one height for a whole reach.', '3. The ground beside the river. Within 1,000 ft, a spot floods if it is lower than the closest water, wherever its own rain runs to.'], w, 8.8)
    names = (('noaa', 'NOAA today'), ('noaa channel', '+ real channel'), ('noaa near', '+ ground beside the river'), ('noaa chosen', '+ a level set by sub-watershed'), ('fema drain', 'FEMA\'s level, real channel'), ('fema', 'FEMA\'s level, all three')); v = [csi(near[k]) for k, _ in names]; a = axes(f, 6.35, 6.95, 1.5, 2.35, 'The same steps here', 'Overlap within 2 miles of the studied rivers'); a.title_.set_x((L + 3.88) / PW); f.texts[-1].set_x((L + 3.88) / PW); a.barh([-i for i in range(6)], v, .6, color=[GRAY, BLUE, BLUE, BLUE, ORANGE, ORANGE]); a.set(xlim=(0, max(v) * 1.2), yticks=[-i for i in range(6)], xticks=[]); a.set_yticklabels([n for _, n in names], size=8.4); a.grid(visible=False); a.spines['bottom'].set_visible(False); a.tick_params(length=0)
    for i, q in enumerate(v): a.text(q + .008, -i, f'{q:.2f}', va='center', size=9, weight='bold')
    k = np.isfinite(c[:, 2]) & (c[:, 2] > .05) & (c[:, 1] > .05); fe, no = c[k, 1] / .3048, c[k, 2] / .3048; b = axes(f, L + .45, 1.35, 3.5, 3.5, 'The first direct look at HAND\'s levels here', f'{k.sum():,} cross sections. 1% flood, height above the channel in feet'); b.scatter(no, fe, s=5, color=BLUE, alpha=.3 if k.sum() > 1500 else .5, lw=0); b.set(xscale='log', yscale='log', xlim=(.8, 80), ylim=(.8, 80), xlabel='NOAA\'s rating curve (ft)', ylabel='FEMA\'s cross section (ft)'); b.plot([.8, 80], [.8, 80], color=INK, lw=.9)
    for z in (b.xaxis, b.yaxis): z.set_major_formatter(lambda q, _: f'{q:g}')
    rank = lambda t: np.argsort(np.argsort(t)); o['link'] = f'{np.corrcoef(rank(no), rank(fe))[0, 1]:.2f}'; o['miss'] = f'{np.median(abs(no - fe)):.1f}'; o['within'] = f'{(abs(no - fe) <= 3).mean():.0%}'; y = 6.45; x = 5.35      # noqa: E731
    for head, body in TEXT[key]['lab']: y = block(f, x, y, head, [t.format(**o) for t in body], R - x, 8.7)
    return f


def pages_of_table(key): return -(-len(load(f'order-{key}.json')) // 44)


def tables(key):
    """The table that goes with the map of the sub-watersheds."""
    ids = load(f'order-{key}.json'); land = load(f'landscape-{key}.json'); q = load('watersheds.json')['final']; n = pages_of_table(key); each = -(-len(ids) // n); x_ = lambda m: '' if m is None else '>250' if m > 250 else f'{m:.1f}' if m < 9.95 else f'{m:.0f}'      # noqa: E731
    for i in range(n):
        f = page('The sub-watersheds and their numbers', f'{PLACES[key]["city"]}: land, multipliers and overlap. The numbers on the left are those of the map', f'{PLACES[key]["code"]}.12' + (f' {"abc"[i]}' if n > 1 else '')); rows = []
        for j, h in list(enumerate(ids, 1))[i * each:(i + 1) * each]: s = land[h]; r = q.get(f'{key} {h}') or dict(small=None, river=None, reaches=0, before=None, after=None); rows.append((str(j), s['name'] if len(s['name']) < 34 else s['name'][:32].rstrip(' -') + '…', f'{s["relief"] * 3.28084:,.0f}', f'{s["slope"]:.0f}', *(f'{100 * s[t]:.0f}' for t in ('flat', 'town', 'forest', 'wet')), f'{s["streams"] * 1.609344:.1f}', str(r['reaches'] or ''), (x_(r['small']),), (x_(r['river']),), '' if r['before'] is None else f'{r["before"]:.2f}', ('' if r['after'] is None else f'{r["after"]:.2f}',)))
        y = table(f, L, 9.83, [('', .28, 'l'), ('Sub-watershed', 1.9, 'l'), ('Relief\nft', .42, 'r'), ('Slope\n%', .4, 'r'), ('Flat\n%', .36, 'r'), ('Town\n%', .4, 'r'), ('Forest\n%', .42, 'r'), ('Wetland\n%', .5, 'r'), ('Streams\nmi/mi²', .48, 'r'), ('Reaches', .46, 'r'), ('Streams\n×', .47, 'r'), ('Rivers\n×', .42, 'r'), ('Overlap\nnow', .46, 'r'), ('new', R - L - .28 - 6.69, 'r')], rows, 6.6)
        if i == n - 1: words(f, L, y - .05, 'Multipliers: how much more water the rating curve should be read for, for streams (order 1 to 3) and rivers. Overlap: with FEMA\'s 1% zone, reach by reach; "new" only on reaches left out when the number was chosen. Empty: no FEMA study.', R - L, 7.4, color=SOFT)
        yield f'table{i + 1}', f


def history(key):
    c = json.loads((W / 'print' / f'claims-{key}.json').read_text()); st = [r for r in json.loads((W / 'print' / 'storms.json').read_text()) if r['place'] == key]; s = load(f'score-{key}.json'); o = facts(key, s, load(f'hand2-{key}.json')); f = page('Where it has flooded before', f'{PLACES[key]["city"]}: flood insurance claims since 1978 and flood reports since 1996', f'{PLACES[key]["code"]}.H')
    y = collections.Counter(int(r[1][:4]) for r in c); years = range(1978, 2027); a = axes(f, L + .5, 7.35, 6.75, 1.95, f'{len(c):,} insurance claims, ${o["paid"]}', 'Claims by the year of the flood'); v = [y.get(i, 0) for i in years]; a.bar(years, v, .75, color=BLUE); a.set(xlim=(1977.3, 2026.7)); a.grid(axis='x', visible=False); a.yaxis.set_major_formatter(lambda q, _: f'{q:,.0f}')
    for i in sorted(years, key=lambda i: -y.get(i, 0))[:6]: a.text(i, y[i] + max(v) * .02, f'{i}\n{y[i]:,}', ha='center', va='bottom', size=7, linespacing=1.1)
    a.set_ylim(0, max(v) * 1.22); q = load(f'watershed-{key}.json'); rows = []
    for k in sheets(key, 'D'): d = json.loads((W / 'print' / f'claims-{k}.json').read_text()); t = collections.Counter(r[1][:4] for r in d); top = t.most_common(1)[0] if t else ('', 0); pay = sum(r[3] for r in d); sc = load(f'score-{k}.json'); rows.append(((PLACES[k]['code'],), PLACES[k]['what'].split(': ')[1], f'{len(d):,}', f'${pay / 1e6:,.0f} M' if pay >= 1e7 else f'${pay / 1e3:,.0f} K', top[0], str(sum(r['place'] == k for r in json.loads((W / 'print' / 'storms.json').read_text()))), *(mark(sc[t]) for t in ('raw100', sc['sub'] + '100', 'lab100'))))
    y = table(f, L, 6.75, [('', .55, 'l'), ('District', 2.45, 'l'), ('Claims', .65, 'r'), ('Paid', .72, 'r'), ('Worst\nyear', .55, 'r'), ('Flood\nreports', .58, 'r'), ('HAND\ntoday', .6, 'r'), ('By sub-\nwatershed', .7, 'r'), ('HAND\n2.0', .58, 'r')], rows, 8) - .02; y = words(f, L, y, 'The last three columns: overlap of each map with FEMA\'s 1% zone in the district. HAND 2.0 uses FEMA\'s own water level and fills only the rivers that have cross sections, so it can also be lower. Districts overlap a little, and a block group on an edge counts in both. A dash: FEMA drew no 1% zone there. Dollars of the time of each flood.', R - L, 7.4, color=SOFT) - .08; t = TEXT[key]['history']
    for i, (head, body) in enumerate(t): block(f, L + i * 3.88, y, head, [b.format(**o) for b in body], 3.5, 8.6)
    return f


def steps(key):
    f = page('Next steps', f'{PLACES[key]["city"]}: in order. Each starts from an error measured here, and each has a test it can fail', f'{PLACES[key]["code"]}.N'); o = facts(key, load(f'score-{key}.json'), load(f'hand2-{key}.json')); y = table(f, L, 9.8, [('', .28, 'l'), ('Step', 1.65, 'l'), ('Why: what was found', 2.3, 'l'), ('How to test it', 1.85, 'l'), ('Data, all public', 1.3, 'l')], [((str(i),), (a.format(**o),), b.format(**o), c.format(**o), d) for i, (a, b, c, d) in enumerate(TEXT[key]['steps'], 1)], 8.5) - .1
    for head, body in TEXT[key]['after']: y = block(f, L, y, head, [b.format(**o) for b in body], R - L, 8.8)
    return f


def main():
    what, key, *only = sys.argv[1:]; out = W / 'white' / 'front'; out.mkdir(parents=True, exist_ok=True)
    if what == 'order': (W / 'white' / f'order-{key}.json').write_text(json.dumps(order(key))); print(key, numbers(key)); return
    for n in ('cover', 'summary', 'scores', 'lab', 'history', 'steps'):
        if not only or n in only: g = globals()[n](key); g.savefig(out / f'{key}-front-{n}.pdf'); plt.close(g); print(key, n, flush=True)
    if not only or 'tables' in only:
        for n, g in tables(key): g.savefig(out / f'{key}-front-{n}.pdf'); plt.close(g); print(key, n, flush=True)


if __name__ == '__main__': main()
