"""Step 3b of the HAND study: did correcting each reach with its 1% flood area predict Hurricane Harvey better?

Water levels: USGS high-water marks. Flows: the peaks USGS gauges measured, moved along each bayou with NOAA's model. Neither knows FEMA's maps.
"""
import json
import os
import sys
import types
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]; sys.modules.setdefault('osgeo', types.ModuleType('osgeo')); sys.modules['osgeo'].osr = None
from correlate import W, fit, load, rng                                               # noqa: E402
from share import shared                                                             # noqa: E402

from maps import atlas_flows as flow                                                  # noqa: E402

marks = json.loads((W / 'study' / 'harvey.json').read_text()); river = flow.rivers('120401'); gauges = {}
for f in (W / 'data' / 'web').glob('peak-08*.rdb'):
    n = f.stem[5:]; where = W / 'data' / 'web' / f'nldi-{n}.json'
    if not where.exists() or not where.read_text(): continue
    i = int(json.loads(where.read_text())['features'][0]['properties']['comid'] or 0); q = [float(r['peak_va']) for r in flow.rdb(f.read_text()) if '2017-08-25' <= r['peak_dt'] <= '2017-09-05' and r.get('peak_va')]
    if q and i in river and flow.plain(river[i][0]) and river[i][1][4]: gauges.setdefault(flow.plain(river[i][0]), []).append((max(q) * 0.0283168, river[i][1][4]))
choice = json.loads((W / 'study' / 'choice.json').read_text()); H = load(('harris',)); steady = shared(H, choice['own'], choice['limit']); base = {(r['branch'], r['reach']): r for r in json.loads((W / 'study' / 'reaches-harris.json').read_text())}
reaches = {(x['branch'], x['reach']): dict(best=x['best'], q100=x['q'][1], steady=2 ** m) for x, m in zip(H, steady)}
# A rule learned in the other cities only: water height in the 100-year flood from HAND's height, flow, slope, order and area
from sklearn.ensemble import RandomForestRegressor                                    # noqa: E402

look = lambda x: [np.log(x['stage'][1]), np.log(x['q'][1]), np.log(max(x['slope'], 1e-5)), x['order'] or 0, np.log(x['cells'] * x['cell'])]      # noqa: E731
L = [x for x in load() if x['place'] != 'houston']; rule = RandomForestRegressor(300, min_samples_leaf=5, random_state=1, n_jobs=4).fit([look(x) for x in L], np.log([x['best'] for x in L]), sample_weight=[x['one'].sum() ** 0.5 for x in L])
for x, y in zip(H, rule.predict([look(x) for x in H])): reaches[x['branch'], x['reach']]['rule'] = float(np.exp(y))
rows = []
for m in marks:
    raw, new, mild, far = [], [], [], []
    for a in m['at']:
        name, known = river.get(a['feature'], ('', [None] * 5)); near = gauges.get(flow.plain(name)); r = reaches.get((a['branch'], a['reach']))
        if not near or not known[4] or r is None: continue
        q, mine = min(near, key=lambda g: abs(np.log(g[1] / known[4])))
        if abs(np.log(mine / known[4])) > np.log(3): continue
        q = q * known[4] / mine; st, qs = np.array(a['st']), np.array([np.nan if v is None else v for v in a['qs']]); g = np.isfinite(qs); st, qs = st[g], qs[g]
        have = np.interp(r['best'], st, qs); raw.append(np.interp(q, qs, st) - a['hand']); new.append(np.interp(q * have / r['q100'], qs, st) - a['hand']); mild.append(np.interp(q * r['steady'], qs, st) - a['hand']); far.append(np.interp(q * np.interp(r['rule'], st, qs) / r['q100'], qs, st) - a['hand'])
    if raw: rows.append((max(raw), max(new), max(mild), max(far), m['up'], flow.plain(river[m['at'][0]['feature']][0]) or 'x', m['id']))
raw, new, mild, far, up = (np.array([r[i] for r in rows]) for i in range(5)); who = np.array([r[5] for r in rows]); print(len(rows), 'marks with a measured flow on', len(set(who)), 'rivers')
names = np.unique(who); draws = [np.concatenate([np.flatnonzero(who == n) for n in rng.choice(names, len(names))]) for _ in range(4000)]
for name, p in (('HAND as it is', raw), ('each reach corrected by itself', new), ('correction shared along the river', mild), ('rule learned in the other cities', far)):
    e = p - up; g = [np.median(abs(raw - up)[k]) - np.median(abs(e)[k]) for k in draws]
    print(f'  {name:34} typical miss {np.median(abs(e)):.2f} m   bias {np.median(e):+.2f} m   within 1 m {np.mean(abs(e) < 1):.0%}   shown wet {np.mean(p > 0):.0%}   smaller miss by {np.median(g):+.2f} m (90%: {np.percentile(g, 5):+.2f} to {np.percentile(g, 95):+.2f})')
np.savez(W / 'study' / 'harvey-result.npz', raw=raw, new=new, mild=mild, far=far, up=up, who=who)
