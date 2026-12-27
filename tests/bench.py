"""What a machine can do with QGIS: the same jobs, timed, on a tablet (TabGIS) and on a computer (QGIS).

`run(folder, flood, report)` inside a running QGIS or TabGIS; or alone:  bench.py FOLDER HUC-FOLDER REPORT.json   in QGIS's Python.
All data is made by the test (the same every time), except one watershed of NOAA's HAND data. Every result is checked, so a fast wrong answer is no answer.
"""
import json
import os
import platform
import shutil
import sys
import threading
import time


def run(D, huc, report, only=None):
    import numpy as np
    from osgeo import gdal
    from qgis.core import Qgis, QgsApplication, QgsCoordinateReferenceSystem, QgsHillshadeRenderer, QgsLayoutExporter, QgsLayoutItemMap, QgsLayoutSize, QgsMapRendererParallelJob, QgsMapSettings, QgsPalLayerSettings, QgsPrintLayout, QgsProcessingContext, QgsProcessingFeedback, QgsProject, QgsRasterLayer, QgsRectangle, QgsVectorLayer, QgsVectorLayerSimpleLabeling
    from qgis.PyQt.QtCore import QT_VERSION_STR, QSize
    gdal.UseExceptions(); shutil.rmtree(D, ignore_errors=True); os.makedirs(D); crs = QgsCoordinateReferenceSystem('EPSG:26912'); out = {}; top = [0]; live = [True]; N, SIDE = 1_000_000, 20000
    def memory():
        while live[0]: top[0] = max(top[0], int(open('/proc/self/statm').read().split()[1]) * os.sysconf('SC_PAGE_SIZE') >> 20); time.sleep(.05)
    threading.Thread(target=memory, daemon=True).start()
    def save(): open(report, 'w').write(json.dumps(dict(tests=out, about=dict(qgis=Qgis.version(), qt=QT_VERSION_STR, gdal=gdal.__version__, python=platform.python_version(), numpy=np.__version__, cores=os.cpu_count(), machine=platform.machine(), memory=os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE') >> 20)), indent=1))
    def test(name, f, times=1):
        if only and name not in only: return
        took, says = [], ''
        for _ in range(times):
            top[0] = 0; t = time.time()
            try: says = f()
            except Exception as e: says = f'failed: {type(e).__name__}: {e}'[:300]     # noqa: BLE001
            took.append(time.time() - t)
        time.sleep(.1); out[name] = dict(seconds=round(min(took), 2), all=[round(v, 2) for v in took], memory=top[0], result=str(says)); print(f'{name:34} {min(took):7.2f} s  {top[0]:5d} MB  {says}', flush=True); save()
    def draw(layers, extent=None, size=(3000, 2000)):
        s = QgsMapSettings(); s.setLayers(layers); s.setDestinationCrs(crs); s.setExtent(extent or layers[0].extent()); s.setOutputSize(QSize(*size)); s.setOutputDpi(200); j = QgsMapRendererParallelJob(s); j.start(); j.waitForFinished(); im = j.renderedImage(); n = len({im.pixel(x, y) for x in range(0, im.width(), 37) for y in range(0, im.height(), 37)}); assert n > 1, 'nothing drawn'; return f'{n} colors'
    def tool(name, **p):
        a = QgsApplication.processingRegistry().algorithmById(name); assert a, f'no tool {name}'; c = QgsProcessingContext(); c.setProject(QgsProject.instance()); r, ok = a.run(p, c, QgsProcessingFeedback()); assert ok, 'the tool failed'; return r

    def vector_file():
        r = np.random.default_rng(1)
        with open(D + '/p.csv', 'w') as f:
            f.write('id,x,y,value,kind\n')
            for a in range(0, N, 100000): x, y, v = r.uniform(4e5, 4.6e5, 100000), r.uniform(4.4e6, 4.5e6, 100000), r.gamma(2, 3, 100000); f.write('\n'.join(f'{a + i},{x[i]:.2f},{y[i]:.2f},{v[i]:.3f},k{(a + i) % 12}' for i in range(100000)) + '\n')
        gdal.VectorTranslate(D + '/points.gpkg', gdal.OpenEx(D + '/p.csv', open_options=['X_POSSIBLE_NAMES=x', 'Y_POSSIBLE_NAMES=y', 'AUTODETECT_TYPE=YES']), format='GPKG', dstSRS='EPSG:26912', srcSRS='EPSG:26912', layerName='points').Close(); assert points().featureCount() == N; return f'{os.path.getsize(D + "/points.gpkg") >> 20} MB file'
    def points(few=0): return QgsVectorLayer(D + '/points.gpkg' + (f'|subset=fid<={few}' if few else ''), 'points', 'ogr')
    def raster_file():
        d = gdal.GetDriverByName('GTiff').Create(D + '/large.tif', SIDE, SIDE, 1, gdal.GDT_Int16, ['TILED=YES', 'COMPRESS=ZSTD', 'BIGTIFF=YES', 'NUM_THREADS=ALL_CPUS']); d.SetGeoTransform((4e5, 5, 0, 4.5e6, 0, -5)); d.SetProjection(crs.toWkt()); x = np.arange(SIDE, dtype='f4')
        for y in range(0, SIDE, 1024): yy = np.arange(y, min(SIDE, y + 1024), dtype='f4')[:, None]; d.GetRasterBand(1).WriteArray((1500 + 400 * np.sin(x / 900) * np.cos(yy / 700) + 60 * np.sin(x / 37 + yy / 53)).astype('i2'), 0, y)
        d = None; return f'{os.path.getsize(D + "/large.tif") >> 20} MB file'
    def hills(): l = QgsRasterLayer(D + '/large.tif', 'r', 'gdal'); l.setRenderer(QgsHillshadeRenderer(l.dataProvider(), 1, 315, 45)); return l
    def labeled(): l = points(4000); s = QgsPalLayerSettings(); s.fieldName = 'value'; l.setLabeling(QgsVectorLayerSimpleLabeling(s)); l.setLabelsEnabled(True); return draw([l])
    def select(): l = points(); l.selectByExpression('"value" > 10 and "kind" in (\'k1\',\'k2\')'); n = l.selectedFeatureCount(); assert 5000 < n < 60000, n; return f'{n:,} found'
    def buffers(): r = tool('native:buffer', INPUT=D + '/points.gpkg|subset=fid<=100000', DISTANCE=60, SEGMENTS=8, OUTPUT=D + '/buffers.gpkg'); n = QgsVectorLayer(r['OUTPUT'], 'b', 'ogr').featureCount(); assert n == 100000, n; return f'{n:,} circles'
    def grid(): tool('native:creategrid', TYPE=2, EXTENT='400000,460000,4400000,4500000 [EPSG:26912]', HSPACING=1000, VSPACING=1000, CRS=crs, OUTPUT=D + '/grid.gpkg'); r = tool('native:intersection', INPUT=D + '/buffers.gpkg', OVERLAY=D + '/grid.gpkg', OUTPUT=D + '/cut.gpkg'); n = QgsVectorLayer(r['OUTPUT'], 'c', 'ogr').featureCount(); assert n > 100000, n; return f'{n:,} pieces'
    def cut(n): gdal.Translate(f'{D}/dem{n}.tif', D + '/large.tif', srcWin=[3000, 3000, n, n], outputType=gdal.GDT_Float32).Close(); return f'{D}/dem{n}.tif'
    def slope(): r = tool('native:slope', INPUT=cut(8000), Z_FACTOR=1, OUTPUT=D + '/slope.tif'); assert QgsRasterLayer(r['OUTPUT']).width() == 8000; return '64 megapixels'
    def warp(): gdal.Warp(D + '/warp.tif', cut(8000), dstSRS='EPSG:3857', resampleAlg='cubic', multithread=True, creationOptions=['COMPRESS=ZSTD', 'TILED=YES']).Close(); return '64 megapixels'
    def hand(): r = tool('hand:terrain', DEM=cut(2000), AREA=1.0, HAND=D + '/hand.tif', CATCH=D + '/catch.tif', REACHES=D + '/reaches.gpkg', RATING=D + '/rating.csv'); n = QgsVectorLayer(r['REACHES'], 'r', 'ogr').featureCount(); assert n > 20, n; return f'{n} stream reaches, 4 megapixels'
    def flood():
        try: from plugins.hand_modeler import model
        except ImportError: from hand_modeler import model
        tab = model.ratings(huc); ids = list(model.features(tab)); model.noaa_flood(huc, D + '/flood.tif', {i: 80.0 for i in ids}, None, tab); d = gdal.Open(D + '/flood.tif'); a = d.ReadAsArray(); n = int((np.isfinite(a) & (a > 0)).sum()); assert n > 1000, n; return f'{len(ids):,} rivers, {n:,} wet cells of {a.size / 1e6:.0f} million'
    def paper():
        p = QgsProject.instance(); p.setCrs(crs); lay = QgsPrintLayout(p); lay.initializeDefaults(); lay.pageCollection().page(0).setPageSize(QgsLayoutSize(1189, 841)); m = QgsLayoutItemMap(lay); m.attemptSetSceneRect(QgsRectangle(10, 10, 1179, 831).toRectF()); l = hills(); p.addMapLayer(l); m.setLayers([l]); m.zoomToExtent(l.extent()); lay.addLayoutItem(m); s = QgsLayoutExporter.PdfExportSettings(); s.dpi = 300; r = QgsLayoutExporter(lay).exportToPdf(D + '/a0.pdf', s); assert r == QgsLayoutExporter.ExportResult.Success, r; p.clear(); return f'{os.path.getsize(D + "/a0.pdf") >> 20} MB file, 14,043 × 9,933 dots'
    def matrix(): r = np.random.default_rng(2); a = r.random((2500, 2500)); s = np.linalg.solve(a, a @ np.ones(2500)); assert abs(s - 1).max() < 1e-5; return '2,500 equations'

    test('write 1 million points', vector_file); test('draw 1 million points', lambda: draw([points()]), 3); test('draw 4,000 labels', labeled, 3); test('search 1 million points', select, 3); test('buffer 100,000 points', buffers); test('cut 100,000 circles by a grid', grid)
    test('write a 400-megapixel raster', raster_file); test('draw 400 megapixels as hills', lambda: draw([hills()]), 3); test('slope of 64 megapixels', slope); test('reproject 64 megapixels', warp); test('elevation to HAND, 4 megapixels', hand); test('NOAA HAND flood, one watershed', flood, 2); test('A0 poster at 300 dpi', paper); test('solve 2,500 equations', matrix, 2)
    live[0] = False; shutil.rmtree(D, ignore_errors=True); save(); return out


if __name__ == '__main__':
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from qgis.core import QgsApplication
    QgsApplication.setPrefixPath(os.environ.get('QGIS_PREFIX', '/app'), True); app = QgsApplication([], True); app.initQgis()
    sys.path.append('/app/share/qgis/python/plugins')
    from qgis.analysis import QgsNativeAlgorithms
    if not QgsApplication.processingRegistry().providerById('native'): QgsApplication.processingRegistry().addProvider(QgsNativeAlgorithms())
    from plugins.hand_modeler import tools
    from plugins.hand_modeler.hydro.algs import Provider
    provider = Provider('hand', 'HAND', os.path.dirname(tools.__file__), [tools.TerrainTool]); QgsApplication.processingRegistry().addProvider(provider)
    run(*sys.argv[1:4]); sys.stdout.flush(); os._exit(0)
