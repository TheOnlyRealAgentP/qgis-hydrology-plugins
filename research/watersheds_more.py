"""Step 8c of the HAND study: how solid is the answer of watersheds.py, and does the sub-watershed help on top of the learned rule?

    watersheds_more.py
Writes study/watersheds-more.json: the result for other weights of the prior, the sub-watershed as a shift of the learned rule, a check with made-up sub-watersheds, and the links with the land inside each state.
"""
import json

import numpy as np
from scipy.stats import spearmanr
from sklearn.ensemble import RandomForestRegressor

from correlate import W, load
from watersheds import LAND, M, STATE, best, look, overlap, sure, table


def main():
    land = {f.stem[10:]: json.loads(f.read_text()) for f in sorted((W / 'study').glob('landscape-*.json'))}; where = {(p, i): h for p, v in land.items() for h, s in v.items() for i in s['reaches']}
    R = [x for x in load() if (x['place'], x['feature']) in where]; city = np.array([x['place'] for x in R]); sub = np.array([where[x['place'], x['feature']] for x in R]); T = table(R); one = int(np.flatnonzero(M == 1)[0]); n = len(R); raw = np.full(n, one)
    fold = np.array([(int(x['feature']) * 2654435761 >> 7) % 5 for x in R]); state = np.array([STATE[c] for c in city]); S = {s: land[p][s] for p in land for s in land[p]}; L = np.array([[S[s][q] for q in LAND] for s in sub]); L[:, 1] = np.log(np.maximum(L[:, 1], 1)); X = np.c_[np.array([look(x) for x in R]), L]
    y = np.log2(M[[best(T, np.array([i])) for i in range(n)]]); weight = np.array([x['one'].sum() for x in R]) ** 0.5; say = np.zeros(n); lg = np.log2(M)
    for c in np.unique(city): t = city != c; say[~t] = RandomForestRegressor(300, min_samples_leaf=5, max_features=0.5, random_state=1, n_jobs=4).fit(X[t], y[t], sample_weight=weight[t]).predict(X[~t])
    near = lambda v: np.argmin(abs(lg[None] - np.asarray(v)[:, None]), 1)               # noqa: E731
    norm = lambda k: T[k].sum(0) / T[k][:, one].sum()                                    # noqa: E731
    shifts = np.arange(-12, 13)                                                          # quarter steps
    def shifted(groups, w):
        """The learned rule, moved up or down by one amount a group, found on the group's other reaches. w: the pull toward no shift, in m2."""
        base = near(say); out = base.copy()
        for g in np.unique(groups):
            for f in range(5):
                t, e = (groups == g) & (fold != f), (groups == g) & (fold == f)
                if not e.any() or not t.any(): continue
                i = np.flatnonzero(t); score = []
                for d in shifts:
                    a = T[i, np.clip(base[i] + d, 0, len(M) - 1)].sum(0); b = T[i, base[i]].sum(0); score.append(((a[0] + w * b[0] / b.sum()) / (a.sum() + w)) - 0.0015 * abs(d))
                out[e] = np.clip(base[e] + shifts[int(np.argmax(score))], 0, len(M) - 1)
        return out
    def fitted(groups, w):
        out = raw.copy()
        for c in np.unique(city):
            prior = norm(city != c)
            for g in np.unique(groups[city == c]):
                for f in range(5):
                    t, e = (groups == g) & (fold != f), (groups == g) & (fold == f)
                    if e.any(): out[e] = best(T, t, prior, w) if t.any() else best(T, city != c)
        return out
    out = dict(weights={}, shift={}); by = lambda p: {s: round(overlap(T, p, state == s), 3) for s in ('Alabama', 'Texas', 'Utah')}      # noqa: E731
    for w in (2e5, 1e6, 2e6, 5e6, 2e7): p = fitted(sub, w); out['weights'][w] = overlap(T, p); print(f'weight {w:.0e}: {overlap(T, p):.3f}', by(p))
    base = near(say); print('learned rule', round(overlap(T, base), 3), by(base)); keep = {}
    for name, g in (('sub-watershed', sub), ('city', city)):
        for w in (0, 1e6): p = shifted(g, w); keep[name, w] = p; r = sure(T, base, p, city); r2 = sure(T, raw, p, city); out['shift'][f'{name} {w:g}'] = dict(all=overlap(T, p), over_rule=r, over_raw=r2, **by(p)); print(f'learned rule + shift per {name}, w {w:g}: {overlap(T, p):.3f}', by(p), 'over the rule %+.3f (%+.3f to %+.3f)' % tuple(r), 'over today %+.3f (%+.3f to %+.3f)' % tuple(r2))
    r = sure(T, keep['city', 1e6], keep['sub-watershed', 1e6], city); out['sub_over_city'] = r; print('sub-watershed shift against city shift %+.3f (%+.3f to %+.3f)' % tuple(r))
    rng = np.random.default_rng(3); fake = []                                            # sub-watersheds with the same sizes but reaches of the city drawn at random
    for _ in range(20):
        z = sub.copy()
        for c in np.unique(city): k = np.flatnonzero(city == c); z[k] = z[rng.permutation(k)]
        fake.append(overlap(T, fitted(z, 2e6)))
    out['fake'] = [float(np.mean(fake)), float(np.min(fake)), float(np.max(fake))]; print('made-up sub-watersheds inside each city: %.3f (%.3f to %.3f), real %.3f' % (*out['fake'], overlap(T, fitted(sub, 2e6))))
    better = [c for c in np.unique(city) if overlap(T, keep['sub-watershed', 1e6], city == c) > overlap(T, raw, city == c)]; out['cities'] = {c: [overlap(T, raw, city == c), overlap(T, fitted(sub, 2e6), city == c), overlap(T, keep['sub-watershed', 1e6], city == c)] for c in np.unique(city)}; print('better in', len(better), 'cities of', len(np.unique(city))); print({c: [round(v, 2) for v in a] for c, a in out['cities'].items()})
    small = np.array([(x['order'] or 1) <= 3 for x in R]); rows = [(STATE[next(iter(city[sub == s]))], np.average(y[(sub == s) & small], weights=weight[(sub == s) & small]), *[S[s][q] for q in LAND]) for s in np.unique(sub) if ((sub == s) & small).sum() >= 4]; out['inside'] = {}
    for s in ('Alabama', 'Texas', 'Utah'):
        a = np.array([r[1:] for r in rows if r[0] == s], float); out['inside'][s] = dict(n=len(a), **{q: [float(v) for v in spearmanr(a[:, 0], a[:, i + 1])] for i, q in enumerate(LAND)}); print(s, len(a), {q: f'{v[0]:+.2f} p {v[1]:.2f}' for q, v in out['inside'][s].items() if q != 'n'})
    (W / 'study' / 'watersheds-more.json').write_text(json.dumps(out))
    # for finished maps: `mix` is the rule learned in the other cities (kind `land`), moved by one amount a sub-watershed; `mixc` by one amount a city. A reach never helps to choose its own.
    F = json.loads((W / 'study' / 'factors.json').read_text()); feature = np.array([x['feature'] for x in R])
    def move(k, own):
        i = np.flatnonzero(k & (feature != own))
        if not len(i): return 0.0
        key = i.tobytes()
        if key not in memo:
            b = T[i, base[i]].sum(0); score = []
            for d in shifts: a = T[i, np.clip(base[i] + d, 0, len(M) - 1)].sum(0); score.append((a[0] + 1e6 * b[0] / b.sum()) / (a.sum() + 1e6) - 0.0015 * abs(d))
            memo[key] = float(shifts[int(np.argmax(score))]) / 4
        return memo[key]
    for place in F:
        memo = {}; n = 0
        for x in json.loads((W / 'study' / f'part-{place}.json').read_text()):
            f = F[place].get(f"{x['huc']} {x['branch']}", {}).get(str(x['reach']))
            if f is None or not f.get('land'): continue
            for kind, k in (('mix', (sub == where.get((place, x['feature']))) & (city == place)), ('mixc', city == place)): f[kind] = float(2 ** np.clip(np.log2(f['land']) + move(k, x['feature']), -6, 8))
            n += 1
        print(place, n, 'reaches with the mixed setting', flush=True)
    (W / 'study' / 'factors.json').write_text(json.dumps(F))


if __name__ == '__main__': main()
