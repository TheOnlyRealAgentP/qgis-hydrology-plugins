"""Step 5 of the HAND study: flow to water height, checked at USGS gauges. No flood map is involved.

Every yearly peak has a measured flow and a measured gauge height. A gauge's zero is not HAND's zero, so heights are compared from the 2-year flood up:
how much does the river really rise from there to each larger peak, and how much does NOAA's curve say?
"""
import json
import sys
import types
from pathlib import Path

import numpy as np

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]; sys.modules.setdefault('osgeo', types.ModuleType('osgeo')); sys.modules['osgeo'].osr = None
from correlate import W, load, rng                                                    # noqa: E402

from maps import atlas_flows as flow                                                  # noqa: E402


def peaks(n):
    out = []
    for r in flow.rdb((W / 'data' / 'web' / f'peak-{n}.rdb').read_text()):
        code = set((r.get('peak_cd') or '').split(',')); gone = set((r.get('gage_ht_cd') or '').split(','))
        if r.get('peak_va') and r.get('gage_ht') and not code & {'1', '3', '4', '8'} and not gone & {'1', '3', '4', '5', '6'}: out.append((int(r['peak_dt'][:4]), float(r['peak_va']) * 0.0283168, float(r['gage_ht']) * 0.3048))      # not backed up, not from another place or zero
    return np.array(out)


def main():
    R = load(None) + load(('harris',)); by = {}
    for x in R: by.setdefault(x['feature'], []).append(x)
    rows = []
    for f in sorted((W / 'data' / 'web').glob('nldi-*.json')):
        n = f.stem[5:]
        if not f.read_text(): continue
        i = int(json.loads(f.read_text())['features'][0]['properties']['comid'] or 0)
        if i not in by: continue
        p = peaks(n); p = p[p[:, 0] >= 1990] if len(p) else p
        if len(p) < 12: continue
        q, h = p[:, 1], p[:, 2]; a = np.median(q); top = q > 1.5 * a
        if top.sum() < 4: continue
        zero = np.polyfit(np.log(q), h, 1); base = np.polyval(zero, np.log(a)); real = h[top] - np.median(h[(q > a / 1.5) & (q < a * 1.5)]) if ((q > a / 1.5) & (q < a * 1.5)).sum() >= 2 else h[top] - base
        said, fixed = [], []
        for x in by[i]:
            up = lambda v, m=1.0: np.interp(np.asarray(v) * m, x['qs'], x['st'])          # noqa: E731
            m = np.interp(x['best'], x['st'], x['qs']) / x['q'][1]; said.append(up(q[top]) - up(a)); fixed.append(up(q[top], m) - up(a, m))
        rows.append(dict(no=n, place=by[i][0]['place'], order=by[i][0]['order'], real=real.tolist(), hand=np.median(said, 0).tolist(), fixed=np.median(fixed, 0).tolist(), q=q.tolist(), h=h.tolist(), feature=i))
    real, hand, fixed = (np.concatenate([r[k] for r in rows]) for k in ('real', 'hand', 'fixed')); who = np.concatenate([[k] * len(r['real']) for k, r in enumerate(rows)]); print(len(rows), 'gauges,', len(real), 'large peaks since 1990')
    each = lambda k: np.array([np.median(np.array(r[k]) / np.maximum(r['real'], 0.05)) for r in rows])      # noqa: E731
    for name, k, v in (('HAND as it is', 'hand', hand), ('HAND corrected with the 1% area', 'fixed', fixed)):
        e = v - real; miss = [np.median(abs(e)[np.isin(who, d)]) for d in rng.integers(0, len(rows), (2000, len(rows)))]; print(f'  {name:34} typical miss {np.median(abs(e)):.2f} m (90%: {np.percentile(miss, 5):.2f} to {np.percentile(miss, 95):.2f})   rises {np.median(each(k)):.2f}x as much as the river really did; half the gauges {np.percentile(each(k), 25):.2f} to {np.percentile(each(k), 75):.2f}')
    print('  rank correlation of the rise', round(float(__import__('scipy.stats').stats.spearmanr(real, hand)[0]), 2)); (W / 'study' / 'gauges.json').write_text(json.dumps(rows))


if __name__ == '__main__':
    main()
