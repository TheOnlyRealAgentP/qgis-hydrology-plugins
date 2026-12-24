"""A project ready for the HAND panel: open it, choose Hydrology > HAND Flood Modeler, and move the slider."""
from maps.common import *
from qgis.core import QgsRectangle

VIEW = QgsRectangle(668500, 4791500, 681500, 4804500)


def make(say, out):
    import processing
    from qgis.core import QgsApplication
    from plugins import hand_modeler
    from plugins.hand_modeler.hydro import style
    p = hand_modeler.classFactory(None); p.initProcessing()
    prj = start('Kickapoo River HAND', 26915); src = QgsRasterLayer(str(HERE.parent / 'testdata/kickapoo_dem_10m.tif'), 'dem')
    names = {k: DATA / f'kickapoo_{v}' for k, v in dict(HAND='hand.tif', CATCH='catchments.tif', REACHES='reaches.gpkg', RATING='rating.csv').items()}
    for f in names.values():
        f.unlink(missing_ok=True)
    processing.run('hand:terrain', dict(DEM=src, UNIT=0, AREA=1.0, N=0.06, LONGEST=1500, LEAST=1e-4, **{k: str(v) for k, v in names.items()}))
    shade = DATA / 'kickapoo_shade.tif'; gdal.DEMProcessing(str(shade), src.source(), 'hillshade', multiDirectional=True, zFactor=1.6, creationOptions=['COMPRESS=DEFLATE', 'TILED=YES'])
    hand = QgsRasterLayer(str(names['HAND']), 'Height above nearest drainage'); style.height(hand); catch = QgsRasterLayer(str(names['CATCH']), 'Reach catchments')
    reach = QgsVectorLayer(str(names['REACHES']), 'Stream reaches', 'ogr'); reach.setRenderer(QgsSingleSymbolRenderer(line('#0e3d7e', 0.35)))
    ground = hillshade(shade, opacity=0.8); hand.setBlendMode(QPainter.CompositionMode.CompositionMode_Multiply)
    load(prj, [reach, hand, ground], [catch]); view(prj, VIEW); save(prj, DATA / 'HAND Kickapoo River.qgz')
    QgsApplication.processingRegistry().removeProvider(p.provider)
