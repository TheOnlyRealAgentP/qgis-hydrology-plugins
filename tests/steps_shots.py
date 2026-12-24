"""The pictures in the README: the plugins at work, on real data."""
from qgis.core import QgsPointXY, QgsProject, QgsRectangle
from tests.steps import settle


def run(iface, processing, root, out, say, grab):
    w = iface.mainWindow(); w.resize(1600, 960); show = root / 'build/showcase'; prj = QgsProject.instance()
    from plugins import bathymetry, hand_modeler, map_sheet
    every = [m.classFactory(iface) for m in (hand_modeler, bathymetry, map_sheet)]
    for p in every:
        p.initGui()
    hand, bathy, sheet = every
    prj.read(str(show / 'HAND Kickapoo River.qgz')); hand.show(True); panel = hand.dock.widget().widget(); panel.guess(); panel.table.setFilePath(str(show / 'kickapoo_rating.csv'))
    settle(iface); iface.mapCanvas().setExtent(QgsRectangle(669500, 4793000, 680500, 4803000)); panel.stage.setValue(3.5); panel.choose(QgsPointXY(674900, 4798000)); iface.messageBar().clearWidgets(); settle(iface, 3000)
    area = hand.dock.widget(); area.verticalScrollBar().setValue(0); grab('hand-flood-modeler'); area.verticalScrollBar().setValue(9999); settle(iface); grab('hand-rating-curve'); hand.show(False)
    prj.read(str(show / 'BA-1 bathymetry.qgz')); bathy.show(True); p = bathy.dock.widget().widget(); settle(iface)
    p.bed.setLayer(next(l for l in prj.mapLayers().values() if l.name() == 'Depth')); iface.mapCanvas().setExtent(QgsRectangle(577000, 4056000, 600000, 4079000))
    p.end(QgsPointXY(584200, 4070500)); p.end(QgsPointXY(590800, 4070000)); p.slope.setValue(0); p.level.setValue(1000); settle(iface, 3000); iface.messageBar().clearWidgets(); settle(iface); grab('bathymetry-section'); bathy.show(False)
    for p in every:
        p.unload()
