"""What the in-QGIS test does, plugin by plugin."""
import numpy as np
from qgis.core import QgsApplication, QgsCoordinateReferenceSystem, QgsProject, QgsRasterLayer
from qgis.PyQt.QtWidgets import QApplication


def settle(iface, ms=1500):
    from qgis.PyQt.QtCore import QEventLoop, QTimer
    iface.mapCanvas().refresh(); loop = QEventLoop(); QTimer.singleShot(ms, loop.quit); loop.exec()


def run(iface, processing, root, out, say, grab):
    data, prj = root / 'testdata', QgsProject.instance()
    from plugins import hand_modeler
    hand = hand_modeler.classFactory(iface); hand.initGui()
    dem = QgsRasterLayer(str(data / 'kickapoo_dem_10m.tif'), 'Elevation'); prj.addMapLayer(dem); prj.setCrs(dem.crs())
    r = processing.runAndLoadResults('hand:terrain', dict(DEM=dem, UNIT=0, AREA=1.0, N=0.06, LONGEST=1500, LEAST=1e-4, HAND=str(out / 'hand.tif'), CATCH=str(out / 'catch.tif'),
                                                          REACHES=str(out / 'reaches.gpkg'), RATING=str(out / 'rating.csv')))
    say(r); hand.show(True); panel = hand.dock.widget().widget()
    panel.table.setFilePath(str(out / 'rating.csv')); panel.stage.setValue(3)
    iface.mapCanvas().setExtent(dem.extent()); settle(iface)
    from qgis.core import QgsPointXY
    c = dem.extent().center(); panel.choose(c); settle(iface); say(panel.note.text()); grab('hand-panel')
    (out / 'flows.csv').write_text('reach_id,discharge\n' + ''.join(f'{i},150\n' for i in range(1, 334)))
    d = processing.runAndLoadResults('hand:flood', dict(HAND=str(out / 'hand.tif'), CATCH=str(out / 'catch.tif'), FROM=2, RATING=str(out / 'rating.csv'),
                                                        FLOWS=str(out / 'flows.csv'), DEPTH=str(out / 'depth.tif'), VALUE=0)); say(d)
    settle(iface); grab('hand-depth'); hand.unload()
