"""Step 2 of the HAND study: do the reaches HAND floods match the areas that flood statistically, and does correcting HAND with them predict better?

    correlate.py            (numpy, scipy and scikit-learn; reads study/reaches-*.json of the atlas folder ATLAS)
Every correction is judged on reaches it has not seen: whole cities are left out in turn, or another flood size is predicted.
"""
import json
import os
import sys
from pathlib import Path

import numpy as np
from scipy.stats import spearmanr
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

W = Path(os.environ['ATLAS']); STEP = 0.1; rng = np.random.default_rng(5)


def load(areas=None):
    rows = []
    for f in sorted((W / 'study').glob('reaches-*.json')):
        if (f.stem[8:] not in areas) if areas else f.stem == 'reaches-harris': continue                  # the larger Houston holds the smaller one
        r = json.loads(f.read_text()); own = {(x['huc'], x['feature']) for x in r if x['branch'] != '0'}
        rows += [x for x in r if x['branch'] != '0' or (x['huc'], x['feature']) not in own]             # branch 0 repeats the main rivers
    out = []
    for x in rows:
        for k in ('one', 'two', 'dry', 'seen'): x[k] = np.array(x[k], float)
        x['st'], x['qs'] = np.array(x['st']), np.array(x['qs']); wet = x['one'][:-1].sum(); x['share'] = wet / x['cells']
        if wet < 200 or x['fine'] < 0.5 * wet or x['stage'][1] <= 0 or not x['slope'] or x['dry'].sum() + x['two'].sum() < 200: continue      # detailed studies with a zone and dry ground beside it
        x['best'] = fit(x['one'], x['dry'] + x['two']); x['top'] = score(x, 'one', x['best']); out.append(x)
    return out


def split(x, kind):
    """Cells that flood statistically and cells that don't, by height."""
    return (x['one'], x['dry'] + x['two']) if kind == 'one' else (x['one'] + x['two'], x['dry'])


def fit(yes, no):
    """The stage whose flood overlaps best."""
    a, b = np.cumsum(yes), np.cumsum(no); csi = a / (a[-1] + b); return (int(csi[:-1].argmax()) + 1) * STEP


def counts(x, kind, stage):
    yes, no = split(x, kind); n = stage / STEP; i = min(int(n), len(yes) - 1); part = min(n - i, 1)
    a = lambda h: h[:i].sum() + part * h[i]                                            # noqa: E731
    return a(yes), a(no), yes.sum() - a(yes)                                            # hits, false alarms, misses


def score(x, kind, stage): h, f, m = counts(x, kind, stage); return h / (h + f + m)


def pooled(rows, kind, stages):
    c = np.array([np.array(counts(x, kind, s)) * x['cell'] for x, s in zip(rows, stages)]); h, f, m = c.sum(0); return dict(csi=h / (h + f + m), found=h / (h + m), false=f / (h + f), size=(h + f) / (h + m), each=float(np.median([score(x, kind, s) for x, s in zip(rows, stages)])), c=c)


def show(name, r): print(f"  {name:46} overlap {r['csi']:.2f}   found {r['found']:.0%}   false alarms {r['false']:.0%}   area {r['size']:.2f}x   typical reach {r['each']:.2f}")


def better(a, b, city):
    """How sure the gain in overlap is: cities drawn again and again."""
    names = np.unique(city); d = []
    for _ in range(4000):
        k = np.concatenate([np.flatnonzero(city == n) for n in rng.choice(names, len(names))]); s, t = a['c'][k].sum(0), b['c'][k].sum(0); d.append(t[0] / t.sum() - s[0] / s.sum())
    return np.percentile(d, [5, 50, 95])


def main():
    R = load(); city = np.array([x['place'] for x in R]); print(len(R), 'reaches studied in detail by FEMA, in', len(set(city)), 'cities:', {c: int((city == c).sum()) for c in dict.fromkeys(city)})
    now = np.array([x['stage'][1] for x in R]); best = np.array([x['best'] for x in R]); share = np.array([x['share'] for x in R]); mine = np.array([(sum(counts(x, 'one', s)[:2])) / x['cells'] for x, s in zip(R, now)])
    print('\n1. Is there a correlation? (Spearman: 0 none, 1 perfect)')
    for name, a, b in (('water height: HAND against the height that fits FEMA', now, best), ('part of the reach under water: HAND against FEMA', mine, share)):
        r = spearmanr(a, b); inside = [spearmanr(a[city == c], b[city == c])[0] for c in np.unique(city) if (city == c).sum() >= 8]; print(f'  {name:56} {r[0]:.2f}   (p {r[1]:.0e}; inside the cities, median {np.nanmedian(inside):.2f})')
    s2 = np.array([x['stage'][0] for x in R]); see = np.array([x['seen'].sum() * x['cell'] for x in R]); two = np.array([x['seen'][:].sum() and sum(np.cumsum(x['one'] + x['two'] + x['dry'])[[max(min(int(s / STEP), 299), 0)]]) * x['cell'] for x, s in zip(R, s2)]); k = see > 0
    print(f"  {'water satellites see most years against the 2-year flood':56} {spearmanr(see[k], two[k])[0]:.2f}   ({k.sum()} reaches with such water)")
    ratio = np.log2(best / now); print(f'  FEMA height / HAND height: median {2 ** np.median(ratio):.2f}, middle half {2 ** np.percentile(ratio, 25):.2f} to {2 ** np.percentile(ratio, 75):.2f}')
    X = np.c_[np.log(now), np.log([x['q'][1] for x in R]), np.log(np.maximum([x['slope'] for x in R], 1e-5)), [x['order'] or 0 for x in R], np.log([x['cells'] * x['cell'] for x in R])]; names = ('HAND height', '100-year flow', 'slope', 'stream order', 'reach area')
    print('  what goes with the gap:', ', '.join(f'{n} {spearmanr(X[:, i], ratio)[0]:+.2f}' for i, n in enumerate(names)))
    print('\n2. Does the correction work in cities it has not seen? (1% flood)')
    raw = pooled(R, 'one', now); show('HAND as it is', raw); y = np.log(best); res = {'raw': raw}
    def left_out(make, cols):
        p = np.zeros(len(R))
        for c in np.unique(city): t = city != c; w = np.array([x['one'].sum() for x in R])[t] ** 0.5; m = make(); p[~t] = (m.fit(X[t][:, cols], y[t], **({m.steps[-1][0] + '__sample_weight': w} if hasattr(m, 'steps') else {'sample_weight': w}))).predict(X[~t][:, cols])
        return np.exp(np.clip(p, np.log(0.1), np.log(25)))
    ridge = lambda: make_pipeline(StandardScaler(), RidgeCV(np.logspace(-2, 3, 12)))      # noqa: E731
    for name, make, cols in (('one rule for all: height corrected by itself', ridge, [0]), ('rule with flow, slope and size', ridge, [0, 1, 2, 3]), ('machine learning (random forest)', lambda: RandomForestRegressor(300, min_samples_leaf=5, random_state=1, n_jobs=4), [0, 1, 2, 3, 4])):
        res[name] = pooled(R, 'one', left_out(make, cols)); show(name, res[name]); print('      gain', '%+.3f, 90%% sure between %+.3f and %+.3f' % ((lambda g: (g[1], g[0], g[2]))(better(raw, res[name], city))))
    show('best any height per reach can do (the ceiling)', pooled(R, 'one', best))
    print('\n3. Does a reach corrected with its 1% area predict another flood, the 0.2% one?')
    T = [i for i, x in enumerate(R) if x['two'].sum() > 100 and x['stage'][2] > 0]; Q = [R[i] for i in T]; tc = city[T]
    def carried(x):
        have = np.interp(x['best'], x['st'], x['qs']); return float(np.interp(x['q'][2] * have / x['q'][1], x['qs'], x['st']))      # the rating curve is moved to pass through the 1% flood
    a, b, c = pooled(Q, 'two', [x['stage'][2] for x in Q]), pooled(Q, 'two', [carried(x) for x in Q]), pooled(Q, 'two', [x['best'] for x in Q]); print(f'  {len(Q)} reaches'); show('HAND as it is', a); show('HAND corrected with the 1% area', b); g = better(a, b, tc); print(f'      gain {g[1]:+.3f}, 90% sure between {g[0]:+.3f} and {g[2]:+.3f}'); show('for comparison: just the 1% area again', c); show('ceiling', pooled(Q, 'two', [fit(*split(x, 'two')) for x in Q]))
    print('\nBy city: overlap as it is, corrected by the rule with flow and slope, ceiling'); rule = left_out(ridge, [0, 1, 2, 3])
    for c in dict.fromkeys(city): i = np.flatnonzero(city == c); q = [R[j] for j in i]; print(f"  {c:12} {len(q):4}   {pooled(q, 'one', now[i])['csi']:.2f}  {pooled(q, 'one', rule[i])['csi']:.2f}  {pooled(q, 'one', best[i])['csi']:.2f}")
    np.savez(W / 'study' / 'result.npz', now=now, best=best, rule=rule, share=share, mine=mine, city=city, order=[x['order'] or 0 for x in R], q=[x['q'][1] for x in R], area=[x['one'].sum() * x['cell'] for x in R], slope=[x['slope'] for x in R])


if __name__ == '__main__':
    main()
