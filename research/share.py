"""Step 4 of the HAND study: a steadier correction. Reaches of one river share it, and wild values are held back.

The settings are chosen on cities outside Houston by predicting the 0.2% flood, then Hurricane Harvey is tried once with them.
"""
import itertools
import json

import numpy as np

from correlate import W, better, load, pooled, show


def multiplier(x):
    """How much more water than NOAA's curve says the reach carries at the height that fits its 1% area (log2)."""
    return float(np.log2(max(np.interp(x['best'], x['st'], x['qs']), 1e-6) / x['q'][1]))


def shared(rows, own, limit):
    """own: the weight of the reach itself against the rest of its river (1: alone). limit: the largest change, in doublings."""
    m = np.clip([multiplier(x) for x in rows], -limit, limit); w = np.array([x['top'] ** 2 * np.sqrt(x['one'].sum()) for x in rows]); key = np.array([f"{x['place']} {x['branch']}" for x in rows]); out = np.zeros(len(rows))
    for k in np.unique(key):
        i = np.flatnonzero(key == k); total = w[i].sum(); sum_ = (m[i] * w[i]).sum()
        for j in i: rest = (sum_ - m[j] * w[j]) / (total - w[j]) if len(i) > 1 else 0.0; out[j] = own * m[j] + (1 - own) * rest
    return out


def stage(x, k, m): return float(np.interp(x['q'][k] * 2 ** m, x['qs'], x['st']))


if __name__ == '__main__':
    R = load(); H = [x for x in R if x['place'] in ('houston', 'harris')]; R = [x for x in R if x['place'] not in ('houston', 'harris')]
    for x in R: x['three'] = x['two'].sum() > 100 and x['stage'][2] > 0
    T = [i for i, x in enumerate(R) if x['three']]; Q = [R[i] for i in T]; city = np.array([x['place'] for x in Q]); raw = pooled(Q, 'two', [x['stage'][2] for x in Q]); print(len(Q), 'reaches outside Houston, 0.2% flood'); show('HAND as it is', raw); best = None
    for own, limit in itertools.product((1.0, 0.75, 0.5, 0.25, 0.0), (1, 2, 3, 99)):
        m = shared(R, own, limit); r = pooled(Q, 'two', [stage(R[i], 2, m[i]) for i in T]); print(f'    own {own:.2f} limit {limit:2}  overlap {r["csi"]:.3f}  typical {r["each"]:.3f}')
        if best is None or r['csi'] > best[0] + 0.002: best = (r['csi'], own, limit, r)
    show(f'chosen: own {best[1]}, limit {best[2]}', best[3]); g = better(raw, best[3], city); print(f'      gain {g[1]:+.3f}, 90% sure between {g[0]:+.3f} and {g[2]:+.3f}')
    m = shared(R, 0.0, best[2]); one = [i for i, x in enumerate(R) if sum(y['branch'] == x['branch'] and y['place'] == x['place'] for y in R) > 1]; P = [R[i] for i in one]; c = np.array([x['place'] for x in P]); a, b = pooled(P, 'one', [x['stage'][1] for x in P]), pooled(P, 'one', [stage(R[i], 1, m[i]) for i in one])
    print(f'\n{len(P)} reaches corrected only by their neighbors on the same river, never by themselves (1% flood)'); show('HAND as it is', a); show('HAND corrected by the neighbors', b); g = better(a, b, c); print(f'      gain {g[1]:+.3f}, 90% sure between {g[0]:+.3f} and {g[2]:+.3f}')
    (W / 'study' / 'choice.json').write_text(json.dumps(dict(own=best[1], limit=best[2])))
