"""Step 8b of the HAND study: a custom HAND setting for every sub-watershed. Does it work?

    watersheds.py            (numpy, scipy, scikit-learn; after landscape.py)
The setting is one number m: the flow is multiplied by m before NOAA's rating curve is read, which is the same as a roughness (Manning's n) m times NOAA's.
Ways to choose it, each judged on reaches it has not seen:
  fitted        from FEMA's 1% zone on OTHER reaches of the same sub-watershed (five parts, each left out once)
  fitted, two   the same, with one number for streams (order 1 to 3) and one for rivers
  land kind     sub-watersheds sorted into kinds by their terrain and cover; one number a kind, learned in the other cities
  learned       from the terrain and cover of the sub-watershed and the size of the reach, learned in the other cities
Writes study/watersheds.json (numbers, for the sheets) and adds the kinds `ws`, `ws2` and `land` to study/factors.json (for finished maps).
"""
import json

import numpy as np
from scipy.stats import spearmanr
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import StandardScaler

import correlate
from correlate import W, counts, load

rng = np.random.default_rng(5); M = 2.0 ** np.arange(-6, 8.01, 0.25); LAND = ('slope', 'relief', 'flat', 'hollow', 'streams', 'town', 'forest', 'wet', 'crops', 'dry')
STATE = {c: s for s, v in {'Alabama': 'tuscaloosa montgomery selma elba huntsville', 'Texas': 'kerrville braunfels houston dallas austin', 'Utah': 'provo saltlake stgeorge ogden logan'}.items() for c in v.split()}


def look(x): return [np.log(x['stage'][1]), np.log(x['q'][1]), np.log(max(x['slope'], 1e-5)), x['order'] or 0, np.log(x.get('whole', x['cells']) * x['cell'])]


def table(R, kind='one', at=1):
    """Hits, false alarms and misses (m2) of every reach for every m."""
    return np.array([[np.array(counts(x, kind, float(np.interp(x['q'][at] * m, x['qs'], x['st'])))) * x['cell'] for m in M] for x in R])


def best(T, k, prior=None, weight=0.0):
    """The m that makes the flood of these reaches overlap FEMA's zone best. prior: what all others say, worth `weight` m2 of evidence."""
    s = T[k].sum(0) + (0 if prior is None else prior * weight); c = s[:, 0] / s.sum(1); return int(np.argmax(np.convolve(np.pad(c, 1, 'edge'), [0.25, 0.5, 0.25], 'valid')))


def overlap(T, pick, k=slice(None)): c = T[np.arange(len(T)), pick][k].sum(0); return float(c[0] / c.sum())


def sure(T, a, b, city):
    """The gain in overlap and its 90% range, cities drawn again and again."""
    names = np.unique(city); A, B = T[np.arange(len(T)), a], T[np.arange(len(T)), b]; d = []
    for _ in range(4000): k = np.concatenate([np.flatnonzero(city == n) for n in rng.choice(names, len(names))]); s, t = A[k].sum(0), B[k].sum(0); d.append(t[0] / t.sum() - s[0] / s.sum())
    return [float(v) for v in (overlap(T, b) - overlap(T, a), *np.percentile(d, [5, 95]))]


def main():
    land = {f.stem[10:]: json.loads(f.read_text()) for f in sorted((W / 'study').glob('landscape-*.json'))}; where = {(p, i): h for p, v in land.items() for h, s in v.items() for i in s['reaches']}
    R = [x for x in load() if (x['place'], x['feature']) in where]; city = np.array([x['place'] for x in R]); sub = np.array([where[x['place'], x['feature']] for x in R]); small = np.array([(x['order'] or 1) <= 3 for x in R]); state = np.array([STATE[c] for c in city]); T = table(R); one = int(np.flatnonzero(M == 1)[0]); raw = np.full(len(R), one)
    features = np.array([x['feature'] for x in R]); fold = np.array([(int(f) * 2654435761 >> 7) % 5 for f in features]); subs = np.unique(sub); print(len(R), 'reaches in', len(subs), 'sub-watersheds of', len(np.unique(city)), 'cities; reaches in each: median', int(np.median([(sub == s).sum() for s in subs])))
    norm = lambda k: T[k].sum(0) / T[k][:, one].sum()                                  # noqa: E731  the evidence of many reaches, as if it were one square meter
    def fitted(groups, weight, skip=True):
        out = raw.copy()
        for c in np.unique(city):
            prior = norm(city != c)
            for g in np.unique(groups[city == c]):
                k = groups == g
                for f in range(5) if skip else (None,):
                    t = k & (fold != f) if skip else k; e = k & (fold == f) if skip else k
                    if e.any(): out[e] = best(T, t, prior, weight) if t.any() else best(T, city != c)
        return out
    two = np.array([f'{s}{"s" if b else "r"}' for s, b in zip(sub, small)]); res = dict(raw=raw)
    res['one number for all'] = np.zeros(len(R), int)
    for c in np.unique(city): res['one number for all'][city == c] = best(T, city != c)
    w = 2e6; res['fitted'], res['fitted, two'] = fitted(sub, w), fitted(two, w); city2 = np.array([f'{c}{"s" if b else "r"}' for c, b in zip(city, small)]); res['one a city'] = fitted(city, w); res['two a city'] = fitted(city2, w)
    # what the land says
    S = {s: land[p][s] for p in land for s in land[p]}; L = np.array([[S[s][n] for n in LAND] for s in sub]); L[:, 1] = np.log(np.maximum(L[:, 1], 1)); X = np.array([look(x) for x in R]); own = np.array([best(T, np.array([i])) for i in range(len(R))]); y = np.log2(M[own]); weight = np.array([x['one'].sum() for x in R]) ** 0.5
    def learned(X):
        out = np.zeros(len(R), int); say = np.zeros(len(R))
        for c in np.unique(city): t = city != c; say[~t] = RandomForestRegressor(300, min_samples_leaf=5, max_features=0.5, random_state=1, n_jobs=4).fit(X[t], y[t], sample_weight=weight[t]).predict(X[~t])
        for i, v in enumerate(say): out[i] = int(np.argmin(abs(np.log2(M) - v)))
        return out
    res['learned from the reach only'] = learned(X); res['learned from the land only'] = learned(L); res['learned from both'] = learned(np.c_[X, L])
    every = sorted({(p, s) for p in land for s in land[p]}); E = np.array([[land[p][s][n] for n in LAND] for p, s in every]); E[:, 1] = np.log(np.maximum(E[:, 1], 1)); scale = StandardScaler().fit(E); kinds = {}
    for n in (3, 4, 5):
        km = KMeans(n, n_init=20, random_state=2).fit(scale.transform(E)); kinds[n] = km; mine = km.predict(scale.transform(L)); out = np.zeros(len(R), int)
        for c in np.unique(city):
            for k in range(n):
                for b in (True, False): e = (city == c) & (mine == k) & (small == b); t = (city != c) & (mine == k) & (small == b); out[e] = best(T, t if t.sum() >= 5 else (city != c) & (small == b))
        res[f'{n} kinds of land'] = out
    res['ceiling: every reach by itself'] = own; T5 = table(R, 'two', 2); has = np.array([x['two'].sum() > 100 and x['stage'][2] > 0 for x in R]); report = {}
    print(f'\n{"1% zone, reaches not seen":34} all    ' + '  '.join(f'{s:7}' for s in ('Alabama', 'Texas', 'Utah')) + '   gain (90% range)                 0.2% zone')
    for name, p in res.items():
        g = sure(T, raw, p, city); report[name] = dict(all=overlap(T, p), **{s: overlap(T, p, state == s) for s in ('Alabama', 'Texas', 'Utah')}, gain=g, rare=overlap(T5, p, has), cities={c: overlap(T, p, city == c) for c in np.unique(city)}); r = report[name]
        print(f'{name:34} {r["all"]:.2f}   ' + '  '.join(f'{r[s]:7.2f}' for s in ('Alabama', 'Texas', 'Utah')) + f'   {g[0]:+.3f} ({g[1]:+.3f} to {g[2]:+.3f})' + f'   {r["rare"]:.2f}')
    g = sure(T, res['two a city'], res['fitted, two'], city); print('sub-watersheds against whole cities, two numbers each: %+.3f (%+.3f to %+.3f)' % tuple(g)); g2 = sure(T, res['learned from the reach only'], res['learned from both'], city); print('what the land adds to the reach: %+.3f (%+.3f to %+.3f)' % tuple(g2))
    # which part of the spread of m lies between sub-watersheds, and what goes with it
    m = np.log2(M); final = {}
    for p, s in every:
        k = sub == s; k &= city == p
        final[f'{p} {s}'] = dict(small=float(M[best(T, k & small, norm(small & (city != p)), w)]) if (k & small).any() else None, river=float(M[best(T, k & ~small, norm(~small & (city != p)), w)]) if (k & ~small).any() else None, reaches=int(k.sum()), kind=int(kinds[4].predict(scale.transform([E[every.index((p, s))]]))[0]), before=overlap(T, raw, k) if k.any() else None, after=overlap(T, res['fitted, two'], k) if k.any() else None)
    grand = np.average(y, weights=weight); between = sum(weight[sub == s].sum() * (np.average(y[sub == s], weights=weight[sub == s]) - grand) ** 2 for s in subs) / (weight * (y - grand) ** 2).sum(); shuffled = []
    for _ in range(200): z = rng.permutation(sub); shuffled.append(sum(weight[z == s].sum() * (np.average(y[z == s], weights=weight[z == s]) - grand) ** 2 for s in subs) / (weight * (y - grand) ** 2).sum())
    print(f'\nshare of the spread of m that lies between sub-watersheds: {between:.0%}; by chance {np.mean(shuffled):.0%}'); med = np.array([[np.average(y[(sub == s) & small], weights=weight[(sub == s) & small])] + [S[s][n] for n in LAND] for s in subs if ((sub == s) & small).sum() >= 4]); link = {n: [float(v) for v in spearmanr(med[:, 0], med[:, i + 1])] for i, n in enumerate(LAND)}
    print(len(med), 'sub-watersheds with 4 small streams or more; what goes with their m:', {n: f'{v[0]:+.2f} (p {v[1]:.2f})' for n, v in sorted(link.items(), key=lambda z: -abs(z[1][0]))})
    centers = scale.inverse_transform(kinds[4].cluster_centers_); print('kinds of land:'); info = []
    for k in range(4):
        who = [e for e, v in zip(every, kinds[4].labels_) if v == k]; r = kinds[4].predict(scale.transform(L)) == k; b = [float(M[best(T, r & (small == q))]) if (r & (small == q)).any() else None for q in (True, False)]; info.append(dict(n=len(who), cities=sorted({c for c, _ in who}), center={n: float(v) for n, v in zip(LAND, centers[k])}, small=b[0], river=b[1], reaches=int(r.sum()))); print(' ', k, len(who), 'sub-watersheds', {n: round(float(v), 2) for n, v in zip(LAND, centers[k])}, 'm streams, rivers', b, sorted({c for c, _ in who}))
    (W / 'study' / 'watersheds.json').write_text(json.dumps(dict(report=report, final=final, kinds=info, link=link, between=float(between), chance=float(np.mean(shuffled)), n=len(R), subs=len(subs), against_city=g, land_adds=g2)))
    # factors for finished maps. Reaches without a study of their own get the number of their sub-watershed, never their own zone.
    F = json.loads((W / 'study' / 'factors.json').read_text()); at = {(x['place'], x['huc'], x['branch'], x['reach']): i for i, x in enumerate(R)}; model = {}
    for place in F:
        t = city != place; model = RandomForestRegressor(300, min_samples_leaf=5, max_features=0.5, random_state=1, n_jobs=4).fit(np.c_[X, L][t], y[t], sample_weight=weight[t]); prior = {b: norm((small == b) & t) for b in (True, False)}; n = [0, 0]
        rows = json.loads((W / 'study' / f'part-{place}.json').read_text()); known = [j for j, x in enumerate(rows) if where.get((place, x['feature'])) and x['stage'][1] > 0 and x['slope']]; ask = []
        for j in known: l = [land[place][where[place, rows[j]['feature']]][q] for q in LAND]; l[1] = np.log(max(l[1], 1)); ask.append([*look(rows[j]), *l])
        says = dict(zip(known, model.predict(ask))) if ask else {}
        for j, x in enumerate(rows):
            s = where.get((place, x['feature'])); f = F[place].get(f"{x['huc']} {x['branch']}", {}).get(str(x['reach']))
            if f is None: continue
            i = at.get((place, x['huc'], x['branch'], x['reach'])); b = (x['order'] or 1) <= 3; k = (sub == s) & (small == b) & (city == place)
            k &= features != x['feature']                                              # never its own zone
            f['ws2'] = float(M[best(T, k, prior[b], w)]); n[0] += int(k.any())
            if j in says: f['land'] = float(2 ** np.clip(says[j], -6, 8)); n[1] += 1
        print(place, 'reaches with a neighbor in their sub-watershed:', n[0], 'with land:', n[1], flush=True)
    (W / 'study' / 'factors.json').write_text(json.dumps(F))


if __name__ == '__main__':
    main()
