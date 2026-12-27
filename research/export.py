"""Step 7a of the HAND study: the corrections as one factor per reach, for finished maps. A factor m means: the flow is multiplied by m before it is looked up in NOAA's curve.

own    from the reach's own 1% flood area            (then judged on the 0.2% flood)
rule   from a rule learned in all the other cities   (then judged on the 1% flood)
"""
import json

import numpy as np
from sklearn.ensemble import RandomForestRegressor

import correlate
from correlate import W


look = lambda x: [np.log(x['stage'][1]), np.log(x['q'][1]), np.log(max(x['slope'], 1e-5)), x['order'] or 0, np.log(x.get('whole', x['cells']) * x['cell'])]      # noqa: E731
R = correlate.load(); city = np.array([x['place'] for x in R]); result = {}
for f in sorted((W / 'study').glob('part-*.json')):
    place = f.stem[5:]
    t = [x for x in R if x['place'] != place]; rule = RandomForestRegressor(300, min_samples_leaf=5, random_state=1, n_jobs=4).fit([look(x) for x in t], np.log([x['best'] for x in t]), sample_weight=[x['one'].sum() ** 0.5 for x in t]); out = {}
    rows = [x for x in json.loads(f.read_text()) if x['stage'][1] > 0 and x['slope']]; says = np.exp(rule.predict([look(x) for x in rows])) if rows else []
    for x, level in zip(rows, says):
        one, rest = np.array(x['one'], float), np.array(x['dry'], float) + np.array(x['two'], float); carry = lambda h: float(np.interp(h, x['st'], x['qs']) / x['q'][1])      # noqa: E731
        d = dict(rule=carry(float(level)))
        if one[:-1].sum() >= 200 and x['fine'] >= 0.5 * one[:-1].sum() and rest.sum() >= 200: d['own'] = carry(correlate.fit(one, rest))
        out.setdefault(f"{x['huc']} {x['branch']}", {})[x['reach']] = {k: min(max(v, 1e-3), 1e3) for k, v in d.items()}
    result[place] = out; print(place, sum(len(v) for v in out.values()), 'reaches,', sum('own' in r for v in out.values() for r in v.values()), 'with their own')
(W / 'study' / 'factors.json').write_text(json.dumps(result))
