"""Step 7c of the HAND study: for every stream, the 1% flood's height in HAND and the height that fits FEMA's zone, in meters. For the map of the gap."""
import json

import numpy as np

from correlate import W, fit

out = {}
for f in sorted((W / 'study').glob('part-*.json')):
    best = {}
    for x in json.loads(f.read_text()):
        one, rest = np.array(x['one'], float), np.array(x['dry'], float) + np.array(x['two'], float)
        if x['stage'][1] <= 0 or one[:-1].sum() < 200 or x['fine'] < 0.5 * one[:-1].sum() or rest.sum() < 200: continue
        if x['feature'] not in best or (x['branch'] != '0', one.sum()) > best[x['feature']][0]: best[x['feature']] = ((x['branch'] != '0', one.sum()), x['stage'][1], fit(one, rest))      # a river's own branch before branch 0
    out[f.stem[5:]] = {k: [round(v[1], 2), round(v[2], 2)] for k, v in best.items()}; print(f.stem[5:], len(best))
(W / 'study' / 'heights.json').write_text(json.dumps(out))
