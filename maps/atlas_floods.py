"""The water depths of the atlas: nine floods for every place, cut to its map, in meters.

    atlas_floods.py PLACES...        (JOBS: how many watersheds at the same time)
Takes the flows of atlas_flows.py and floods NOAA's HAND terrain with them, the same way the plugin does. What is newer than the flows is kept.
"""
import json
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); D = Path(os.environ['ATLAS']) / 'data'
from osgeo import gdal                                                                # noqa: E402

from maps.atlas import curves                                                         # noqa: E402
from maps.atlas_places import PLACES, YEARS, box                                      # noqa: E402
from plugins.hand_modeler import model, noaa                                          # noqa: E402

gdal.UseExceptions()


def one(job):
    """All floods of one watershed on the map of one place."""
    key, huc = job; p = PLACES[key]; since = (D / f'flows-{key}.json').stat().st_mtime; t = time.time(); todo = [y for y in YEARS if not (g := D / f'{key}-{huc}-{y}.tif').exists() or g.stat().st_mtime < since]
    if not todo: return
    flows = {int(k): v for k, v in json.loads((D / f'flows-{key}.json').read_text()).items()}; f = str(D / 'huc' / huc); noaa.download(huc, f); tab = curves(f); ids = [i for i in model.features(tab) if i in flows]
    for y in todo:
        tmp = str(D / f'tmp-{key}-{huc}.tif'); out = str(D / f'{key}-{huc}-{y}.tif'); k = YEARS.index(y); r = model.noaa_flood(f, tmp, {i: flows[i][k] for i in ids}, None, tab)
        gdal.Warp(out + '.part', tmp, format='GTiff', dstSRS=f'EPSG:{p.epsg}', outputBounds=box(p), xRes=5, yRes=5, resampleAlg='near', multithread=True, creationOptions=['COMPRESS=DEFLATE', 'TILED=YES']).Close()
        os.rename(out + '.part', out); os.remove(tmp); print(key, huc, y, 'years', round(r['area_km2'], 1), 'km2', round(time.time() - t), 's', flush=True)


def main():
    jobs = [(k, h) for k in sys.argv[1:] or PLACES for h in PLACES[k].hucs]; n = int(os.environ.get('JOBS', 1))
    if n == 1: list(map(one, jobs))
    else:
        with ProcessPoolExecutor(n) as pool: list(pool.map(one, jobs))
    print('FLOODS DONE')


if __name__ == '__main__':
    main()
