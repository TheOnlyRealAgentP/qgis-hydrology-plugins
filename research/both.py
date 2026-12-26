"""Step 9 of the HAND study: the sideways spread together with the corrected curves."""
import json
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from spread import CITIES, W, csi, load, rivers, score, spread, zone

RUNS = {'raw 1%': (100, 100), 'rule 1%': ('rule100', 100), 'raw 0.2%': (500, 500), 'own 0.2%': ('own500', 500)}


def one(key):
    out = {}
    for name, (run, year) in RUNS.items():
        d, ground, at = load(key, run); z = zone(key, ground.shape); line = rivers(key, at, ground.shape); out[name] = score(d > 0, z, year).tolist(); out[name + ' + spread'] = score(spread(d, ground, line, 150, 10000)[0], z, year).tolist()
    return out


if __name__ == '__main__':
    with ProcessPoolExecutor(4) as pool: res = dict(zip(CITIES, pool.map(one, CITIES)))
    (W / 'study' / 'both.json').write_text(json.dumps(res))
    for title, group in (('all', CITIES), ('Utah', CITIES[:5]), ('Texas', CITIES[5:10]), ('Alabama', CITIES[10:]), ('selma', ['selma']), ('huntsville', ['huntsville'])):
        print(title, *(f'{k} {csi(sum(np.array(res[c][k]) for c in group)):.2f} |' for k in res['selma']))
