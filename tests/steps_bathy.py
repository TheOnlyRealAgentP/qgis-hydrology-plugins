"""Bathymetry and the map sheet, on real ground."""
import csv
import numpy as np
from qgis.core import Qgis, QgsGeometry, QgsFeature, QgsPointXY, QgsProject, QgsRasterLayer, QgsVectorLayer
from tests.steps import settle


def run(iface, processing, root, out, say, grab):
    prj = QgsProject.instance(); iface.mainWindow().resize(1600, 960)
    from plugins import bathymetry, map_sheet
    b, m = bathymetry.classFactory(iface), map_sheet.classFactory(iface); b.initGui(); m.initGui()
    # soundings taken from the real Monterey Canyon grid, so the answer is known
    src = QgsRasterLayer(str(root / 'maps/data/monterey_m.tif'), 'Monterey Canyon'); prj.setCrs(src.crs()); prj.addMapLayer(src)
    rng = np.random.default_rng(1); box = (584000, 4058000, 594000, 4068000)
    pts = QgsVectorLayer(f'Point?crs={src.crs().authid()}&field=z:double', 'Soundings', 'memory'); feats = []
    for x, y in zip(rng.uniform(box[0], box[2], 4000), rng.uniform(box[1], box[3], 4000)):
        z, ok = src.dataProvider().sample(QgsPointXY(x, y), 1)
        if ok:
            f = QgsFeature(pts.fields()); f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y))); f['z'] = z; feats.append(f)
    pts.dataProvider().addFeatures(feats); prj.addMapLayer(pts)
    water = QgsVectorLayer(f'Polygon?crs={src.crs().authid()}', 'Outline', 'memory'); f = QgsFeature(); from qgis.core import QgsRectangle
    f.setGeometry(QgsGeometry.fromRect(QgsRectangle(*box))); water.dataProvider().addFeatures([f])
    r = processing.runAndLoadResults('bathymetry:bed', dict(POINTS=pts, Z='z', KIND=0, WATER=water, CELL=30, STRETCH=1, BED=str(out / 'bed.tif'), MERGED=None)); say(r)
    bed = QgsRasterLayer(r['BED'], 'Bed'); d = []
    for x, y in zip(rng.uniform(box[0] + 100, box[2] - 100, 500), rng.uniform(box[1] + 100, box[3] - 100, 500)):
        d.append(bed.dataProvider().sample(QgsPointXY(x, y), 1)[0] - src.dataProvider().sample(QgsPointXY(x, y), 1)[0])
    say('bed error m', round(float(np.std(d)), 1), 'of', round(float(np.ptp([f['z'] for f in feats]))))
    say(processing.run('bathymetry:storage', dict(DEM=bed, UNIT=0, STEP=50, TABLE=str(out / 'storage.csv')))); say(list(csv.reader(open(out / 'storage.csv')))[-1])
    c = processing.run('bathymetry:change', dict(BEFORE=src, AFTER=bed, E1=5, E2=5, OUT=str(out / 'change.tif'))); say(c)
    line = QgsVectorLayer(f'LineString?crs={src.crs().authid()}', 'Line', 'memory'); f = QgsFeature(); f.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(586000, 4066000), QgsPointXY(588500, 4062000)])); line.dataProvider().addFeatures([f])
    x = processing.run('bathymetry:sections', dict(LINE=line, DEM=bed, UNIT=0, EVERY=500, WIDTH=3000, DEEP=100, SLOPE=0.001, N=0.035, OUT='memory:', TABLE=str(out / 'sections.csv')))
    say([[a for a in f.attributes()] for f in x['OUT'].getFeatures()][:2])
    dem = QgsRasterLayer(str(root / 'testdata/kickapoo_dem_10m.tif'), 'Elevation')
    say(processing.run('bathymetry:carve', dict(DEM=dem, UNIT=0, REGION=4, SHAPE=0, AREA=5, WIDER=1, DEEPER=1, OUT=str(out / 'carved.tif'), CUT=str(out / 'cut.tif'))))
    b.show(True); p = b.dock.widget().widget(); p.set_mode(True); p.bed.setLayer(src); iface.mapCanvas().setExtent(src.extent()); settle(iface)
    p.end(QgsPointXY(579500, 4076500)); p.end(QgsPointXY(590500, 4062000)); settle(iface); say(p.note.text()); p.slope.setValue(0); p.level.setValue(1000); assert p.rating.isHidden() and '³/s' not in p.note.text(), p.note.text(); say(p.note.text()); grab('bathy-panel')
    p.unit.setCurrentIndex(1); p.unit.setCurrentIndex(0); p.before.setLayer(bed); settle(iface); b.show(False)
    m.show(True); settle(iface); q = m.dock.widget().widget(); q.title.setText('Monterey Canyon'); q.subtitle.setText('California'); q.author.setText('Harrison Stewart'); q.feet.setCurrentIndex(1); q.notes.setPlainText('Not for navigation.\nTest sheet.')
    prj.layerTreeRoot().findLayer(pts.id()).setItemVisibilityChecked(False); s = q.make(show=False); say(s.layout.name(), s.map.scale(), s.spare, q.note.text()); s.export(out / 'sheet.png', 100); settle(iface); grab('sheet-panel')
    b.unload(); m.unload()
