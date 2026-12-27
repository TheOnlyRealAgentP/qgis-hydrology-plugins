"""Step 8d of the HAND study: finished maps with a setting for every sub-watershed, against FEMA's zones and against flood insurance claims.

    watershed_maps.py PLACES...        (QGIS's Python; after watersheds.py and watersheds_more.py)
    watershed_maps.py sum              the total of all places
  ws2    one number for streams and one for rivers a sub-watershed, from FEMA's zone on its other reaches
  mix    the rule learned in the other cities, moved by one amount a sub-watershed;   mixc: by one amount a city
Claims: for every census block group, claims per 100 homes since 1978 against the share of the land the map puts under water. No method has seen a claim.
Writes study/watershed-PLACE.json and data/PLACE-KIND100.tif.
"""
import json
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import numpy as np                                                                    # noqa: E402
from osgeo import gdal, ogr                                                           # noqa: E402

from maps import atlas                                                                # noqa: E402
from maps.atlas_places import PLACES                                                  # noqa: E402
from mosaic import D, W, flood                                                        # noqa: E402

RUNS = [('raw', 100), ('land', 100), ('ws2', 100), ('mix', 100), ('mixc', 100), ('raw', 500), ('ws2', 500), ('mix', 500), ('mixc', 500)]


def ranks(v): _, i, n = np.unique(v, return_inverse=True, return_counts=True); return (np.cumsum(n) - (n - 1) / 2)[i]


def rho(a, b): return float(np.corrcoef(ranks(a), ranks(b))[0, 1]) if len(a) > 4 and np.ptp(a) and np.ptp(b) else None


def main():
    if sys.argv[1:] == ['sum']: return total()
    for key in sys.argv[1:] or PLACES:
        d = gdal.Open(str(D / f'{key}-fema.tif')); zone = d.ReadAsArray(); at = d.GetGeoTransform(), d.GetProjection(); known = (zone > 0) & (zone < 4); out = dict(score={}, claims={})
        v = ogr.Open(str(W / 'print' / f'{key}.gpkg')); l = v.GetLayer('blocks'); m = gdal.GetDriverByName('MEM').Create('', zone.shape[1], zone.shape[0], 1, gdal.GDT_Int32); m.SetGeoTransform(at[0]); m.SetProjection(at[1])
        ids, homes, land = [], [], []; mem = ogr.GetDriverByName('MEM' if ogr.GetDriverByName('MEM') else 'Memory').CreateDataSource('x'); t = mem.CreateLayer('b', l.GetSpatialRef(), ogr.wkbMultiPolygon); t.CreateField(ogr.FieldDefn('n', ogr.OFTInteger))
        for i, f in enumerate(l, 1): ids.append(f['geoid']); homes.append(f['hu100'] or 0); land.append(f['arealand'] or 0); g = ogr.Feature(t.GetLayerDefn()); g.SetGeometry(f.GetGeometryRef()); g['n'] = i; t.CreateFeature(g)
        f = g = None; gdal.RasterizeLayer(m, [1], t, options=['ATTRIBUTE=n']); block = m.ReadAsArray(); cells = np.bincount(block.ravel(), minlength=len(ids) + 1)[1:]; count = dict.fromkeys(ids, 0)
        for b, *_ in json.loads((W / 'print' / f'claims-{key}.json').read_text()): count[b] += 1
        homes, land, n = np.array(homes, float), np.array(land, float), np.array([count[i] for i in ids], float); use = (homes >= 50) & (cells * PLACES[key].cell ** 2 > 0.8 * land); rate = 100 * n / np.maximum(homes, 1); out['blocks'] = int(use.sum()); out['with'] = int((n[use] > 0).sum())
        def claims(name, wet): share = np.bincount(block.ravel(), wet.ravel(), minlength=len(ids) + 1)[1:] / np.maximum(cells, 1); w = share > 0.01; out['claims'][name] = dict(rho=rho(share[use], rate[use]), inside=float(n[use & w].sum()), all=float(n[use].sum()), homes=float(homes[use & w].sum()), homes_all=float(homes[use].sum())); out.setdefault('share', {})[name] = [round(float(q), 4) for q in share[use]]
        out['rate'] = [round(float(q), 3) for q in rate[use]]; claims('FEMA', (zone == 1))
        for kind, year in RUNS:
            a = atlas.depth(key, year)[0] if kind == 'raw' else flood(key, kind, year)[0]; yes = (zone == 1) | ((zone == 2) & (year == 500)); wet = a > 0; hit, false, miss = (float((q & known).sum() * PLACES[key].cell ** 2 * 1e-6) for q in (wet & yes, wet & ~yes, ~wet & yes)); out['score'][f'{kind}{year}'] = dict(hit=hit, false=false, miss=miss)
            if year == 100: claims(kind, wet)
            print(f'{key:11} {kind}{year:<5} overlap {hit / (hit + false + miss):.2f}  found {hit / (hit + miss):.0%}' + (f'  claims link {out["claims"][kind]["rho"]}' if year == 100 else ''), flush=True)
        (W / 'study' / f'watershed-{key}.json').write_text(json.dumps(out))
    sys.stdout.flush(); os._exit(0)


def total():
    A = {k: json.loads((W / 'study' / f'watershed-{k}.json').read_text()) for k in PLACES}; group = {'All': list(PLACES), **{s: [k for k in PLACES if PLACES[k].state == s] for s in ('Alabama', 'Texas', 'Utah')}}; out = {}
    for kind, year in RUNS:
        r = f'{kind}{year}'; out[r] = {}
        for g, ks in group.items(): h, f, m = (sum(A[k]['score'][r][q] for k in ks) for q in ('hit', 'false', 'miss')); out[r][g] = dict(overlap=h / (h + f + m), found=h / (h + m), false=f / (h + f))
        print(f'{r:9}', '  '.join(f'{g} {v["overlap"]:.2f} found {v["found"]:.0%}' for g, v in out[r].items()))
    out['claims'] = {}
    for n in ('raw', 'land', 'ws2', 'mix', 'mixc', 'FEMA'):
        c = [A[k]['claims'][n] for k in PLACES]; r = [q['rho'] for q in c if q['rho'] is not None]; out['claims'][n] = dict(median=float(np.median(r)), up=int(sum((A[k]['claims'][n]['rho'] or 0) > (A[k]['claims']['raw']['rho'] or 0) for k in PLACES)), inside=sum(q['inside'] for q in c) / sum(q['all'] for q in c), homes=sum(q['homes'] for q in c) / sum(q['homes_all'] for q in c), rho={k: A[k]['claims'][n]['rho'] for k in PLACES}); v = out['claims'][n]
        print(f'claims {n:5} median link {v["median"]:.2f}, better than today in {v["up"]} cities; {v["inside"]:.0%} of claims and {v["homes"]:.0%} of homes in block groups with modeled water')
    print({k: (A[k]['blocks'], A[k]['with']) for k in PLACES}); (W / 'study' / 'watershed-total.json').write_text(json.dumps(out)); sys.stdout.flush(); os._exit(0)


if __name__ == '__main__': main()
