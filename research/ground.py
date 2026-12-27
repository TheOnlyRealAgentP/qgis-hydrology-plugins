"""Step 0 of the HAND study: which stream each stream flows into (topology.json), and USGS elevation at 10 m (PLACE-dem.tif). Runs in QGIS's Python."""
import json
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent)]; W = Path(os.environ['ATLAS']); D = W / 'data'
from osgeo import gdal, ogr                                                           # noqa: E402

from maps.atlas_places import PLACES, box                                             # noqa: E402

gdal.UseExceptions(); ogr.UseExceptions(); DEM = '/vsicurl/https://prd-tnm.s3.amazonaws.com/StagedProducts/Elevation/13/TIFF/USGS_Seamless_DEM_13.vrt'


def main():
    down = {}
    for g in sorted(D.glob('huc/*/nwm_subset_streams.gpkg')):
        d = ogr.Open(str(g)); l = d.GetLayer(0)
        for f in l: down[int(f['ID'])] = int(f['to'] or 0), int(f['order_'] or 0), float(f['Length'] or 0), float(f['Slope'] or 0)
        f = l = d = None
    (W / 'study').mkdir(exist_ok=True); (W / 'study' / 'topology.json').write_text(json.dumps(down)); print(len(down), 'streams')
    if sys.argv[1:] == ['topology']: return
    for key, p in PLACES.items():
        out = D / f'{key}-dem.tif'
        if not out.exists(): gdal.Warp(f'{out}.part', DEM, format='GTiff', dstSRS=f'EPSG:{p.epsg}', outputBounds=box(p), xRes=10, yRes=10, resampleAlg='bilinear', creationOptions=['COMPRESS=DEFLATE', 'TILED=YES']).Close(); os.rename(f'{out}.part', out); print(key, 'elevation')


if __name__ == '__main__':
    main()
