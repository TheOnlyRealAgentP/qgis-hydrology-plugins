"""Step 3a of the HAND study: the height above the stream at each high-water mark of Hurricane Harvey (USGS, 2017). Runs in QGIS's Python."""
import csv
import json
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]; W = Path(os.environ['ATLAS']); D = W / 'data'
from osgeo import gdal, osr                                                           # noqa: E402

from plugins.hand_modeler import model                                                # noqa: E402

gdal.UseExceptions(); root = D / 'huc' / '12040104'; tab = model.ratings(root); marks = []
with open(W / 'hwm' / 'harvey.csv', encoding='latin1', newline='') as f:
    for r in csv.DictReader(f):
        if r['hwm_environment'] == 'Riverine' and r['height_above_gnd'] and r['hwmQualityName'][:2] != 'VP': marks.append(dict(id=int(r['hwm_id']), x=float(r['longitude_dd'] or r['longitude']), y=float(r['latitude_dd'] or r['latitude']), up=float(r['height_above_gnd']) * 0.3048, elev=float(r['elev_ft'] or 'nan') * 0.3048, water=r['waterbody'], quality=r['hwmQualityName'], at=[]))
for name, rem, cat, _, whole in model._branches(model.find(root)):
    if not whole or name not in tab: continue
    h, c = gdal.Open(str(rem)), gdal.Open(str(cat)); t = h.GetGeoTransform(); a, b = osr.SpatialReference(), osr.SpatialReference(h.GetProjection()); a.ImportFromEPSG(4326); hb = h.GetRasterBand(1); scale = 0.001 if hb.DataType == gdal.GDT_Int16 else 1.0
    for s in (a, b): s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    to = osr.CoordinateTransformation(a, b); rating = tab[name]; rating.fit(c.GetRasterBand(1).ComputeRasterMinMax(False)[1]); back = {rating.code[i]: i for i in rating.curve}
    for m in marks:
        x, y, _ = to.TransformPoint(m['x'], m['y']); i, j = int((x - t[0]) / t[1]), int((y - t[3]) / t[5])
        if not (1 <= i < h.RasterXSize - 1 and 1 <= j < h.RasterYSize - 1): continue
        k = int(c.ReadAsArray(i, j, 1, 1)[0, 0]); z = h.ReadAsArray(i, j, 1, 1)[0, 0]
        if k > 0 and z != hb.GetNoDataValue() and k in back and back[k] not in rating.lake: n = back[k]; st, q = rating.curve[n]; m['at'].append(dict(branch=name, reach=n, feature=rating.feature[n], hand=float(z) * scale, st=st.tolist(), qs=[None if v != v else float(v) for v in q]))
marks = [m for m in marks if m['at']]; (W / 'study' / 'harvey.json').write_text(json.dumps(marks)); print(len(marks), 'marks on', len({a['feature'] for m in marks for a in m['at']}), 'rivers')
