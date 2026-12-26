"""Step 6 of the HAND study: is the gap backwater? A small stream that soon joins a much bigger river floods from the river, and HAND only knows the stream's own flow."""
import json

import numpy as np
from scipy.stats import mannwhitneyu

from correlate import W, load, pooled

R = load(); down = {int(k): v for k, v in json.loads((W / 'study' / 'topology.json').read_text()).items()}; flows = {}
for x in {x['place'] for x in R}: flows |= {int(k): v[6] for k, v in json.loads((W / 'data' / f'flows-{x}.json').read_text()).items()}


def bigger(f, reach=5000.0, times=5.0):
    """Length (m) down to a river with at least five times the 100-year flow, within 5 km. None: there is none."""
    own, at, far = flows.get(f), f, 0.0
    while own and at in down and far < reach:
        to, _, length, _ = down[at]; far += length if at != f else 0
        if flows.get(to, 0) >= times * own: return far
        at = to
    return None


near = np.array([bigger(x['feature']) is not None for x in R]); ratio = np.log2([x['best'] / x['stage'][1] for x in R]); city = np.array([x['place'] for x in R])
print(f'{near.sum()} reaches within 5 km of a river five times as large, {(~near).sum()} others')
for name, k in (('near a much bigger river', near), ('others', ~near)):
    q = [x for x, y in zip(R, k) if y]; r = pooled(q, 'one', [x['stage'][1] for x in q]); print(f"  {name:26} FEMA height / HAND height {2 ** np.median(ratio[k]):.2f}   finds {r['found']:.0%} of the 1% area   overlap {r['csi']:.2f}")
print('  difference by chance: p =', '%.0e' % mannwhitneyu(ratio[near], ratio[~near])[1])
missed = np.array([x['one'].sum() * x['cell'] - pooled([x], 'one', [x['stage'][1]])['found'] * x['one'].sum() * x['cell'] for x in R]); print(f'  share of all missed area that lies near a much bigger river: {missed[near].sum() / missed.sum():.0%}')
# The simplest cure: the big river's water level carried up the small one, level with its water surface at the mouth
(W / 'study' / 'backwater.json').write_text(json.dumps([bool(v) for v in near]))
