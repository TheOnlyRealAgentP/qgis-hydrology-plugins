"""The HAND model on a real DEM, and the flood tool against NOAA's own numbers."""
import sys, time
import tempfile
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from plugins.hand_modeler import model      # noqa: E402
from plugins.hand_modeler.hydro import raster      # noqa: E402

DATA = ROOT / 'testdata'


def test_real_terrain():
    t0 = time.time(); t = model.Terrain(raster.read(DATA / 'kickapoo_dem_10m.tif'), 1.0)
    c = t.rating(); print(f'  {t.dem.array.size / 1e6:.1f} million cells, {t.n} reaches, {time.time() - t0:.1f} s')
    assert (np.diff(c['flow'], axis=1) >= 0).all() and (np.diff(c['volume'], axis=1) >= 0).all()
    on = t.reach > 0; np.testing.assert_allclose(t.hand[on], t.dem.array[on] - t.base[on], atol=1e-3)     # zero but for bridges and bumps
    assert np.median(t.hand[on]) < 0.05
    assert (t.next[t.next > 0] <= t.n).all() and sorted(r for r, _ in t.lines()) == list(range(1, t.n + 1))
    out = Path('/tmp') / 'r.csv'; t.write_rating(out, c); r = model.Rating(out)
    k = int(t.drains.argmax()); q = c['flow'][k, 10]; assert abs(r.stage(k + 1, q) - model.STAGES[10]) < 0.01
    d = model.depth(t.hand, t.catch, r.stages(flow=100.0)); assert np.nanmin(d) > 0


def test_noaa_numbers():
    """Flood one reach to a stage in NOAA's table: the wet cells must be the number NOAA counted."""
    b = DATA / '07070006/branches/0'; r = model.Rating(b / 'hydroTable_0.csv')
    i = 17360001; s, q = r.curve[i]; k = 10
    with tempfile.TemporaryDirectory() as one:                         # only this branch: reach numbers repeat in the others
        (Path(one) / 'branches').mkdir(); (Path(one) / 'branches/0').symlink_to(b)
        n = model.noaa_flood(one, Path(one) / 'd.tif', {i: q[k]}, by='reach', least=0); d = raster.read(Path(one) / 'd.tif')
    assert n['branches'] == 1 and n['cells'] == int(np.isfinite(d.array).sum()) == 3115 and abs(r.stage(i, q[k]) - 3.048) < 1e-6


def test_ids_are_never_mixed():
    r = model.Rating(DATA / '07070006/branches/0/hydroTable_0.csv'); a, b = [i for i in r.curve if r.feature[i] and i not in r.lake][:2]
    assert set(r.stages({r.feature[a]: 50.0, b: 50.0})) == {r.code[i] for i in r.curve if r.feature[i] == r.feature[a] and i not in r.lake}      # b is not a feature_id
    assert set(r.stages({b: 50.0})) == {r.code[b]}


if __name__ == '__main__':
    for name, f in list(globals().items()):
        if name.startswith('test_'):
            f(); print('ok', name)
