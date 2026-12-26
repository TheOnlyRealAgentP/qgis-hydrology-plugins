"""The easy and pro panels, used the way a person would, with NOAA's live data. HYDRO_PART picks one part, so they can run side by side."""
import os
import time

from qgis.core import QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsPointXY, QgsProject, QgsRasterLayer
from qgis.PyQt.QtCore import QSettings
from qgis.PyQt.QtWidgets import QApplication


def until(panel, seconds=140):
    end = time.time() + seconds
    while panel.bar.job and time.time() < end:
        QApplication.processEvents(); time.sleep(0.02)
    assert not panel.bar.job, 'still running'
    for _ in range(40):
        QApplication.processEvents(); time.sleep(0.02)


def there(lon, lat):
    return QgsCoordinateTransform(QgsCoordinateReferenceSystem('EPSG:4326'), QgsProject.instance().crs(), QgsProject.instance()).transform(QgsPointXY(lon, lat))


def noaa(iface, processing, root, out, say, grab, hand, p):
    from plugins.hand_modeler import plugin
    from .steps import settle
    settle(iface, 500); grab('easy-start'); p.background(); assert 'Zoom in' in p.said.text(), p.said.text(); settle(iface, 2500); us = iface.mapCanvas().extent(); assert us.width() < 2.5e7 and us.xMaximum() < 0, us.toString(); p.look(plugin.QgsRectangle(-91.1, 43.3, -90.5, 43.9)); settle(iface, 2500); grab('easy-map')
    p.flood(); assert 'First choose where' in p.said.text()
    p.chosen(there(-40, 35)); until(p); say('sea:', p.said.text()); assert 'no US watershed' in p.said.text() and not p.spot
    p.chosen(there(-90.72, 43.57)); until(p); say(p.found.text()); assert p.spot[0] == '07070006'
    p.water.setCurrentIndex(plugin.FILE); p.flood(); assert 'Choose your file' in p.said.text()
    bad = out / 'bad.csv'; bad.write_text('feature_id,discharge\nabc,5\n'); p.csv.setFilePath(str(bad)); p.flood(); until(p); say('bad csv:', p.said.text()); assert 'not two numbers' in p.said.text()
    other = out / 'other.csv'; other.write_text('feature_id,discharge\n5,5\n'); p.csv.setFilePath(str(other)); p.flood(); until(p); say('other csv:', p.said.text()); assert 'None of the flows' in p.said.text()
    for kind in (plugin.PAST,) if os.environ.get('HYDRO_PART') == 'past' else (plugin.YEARS, plugin.NEXT, plugin.LEVEL):
        t = time.time(); p.water.setCurrentIndex(kind); p.flood(); until(p); say(kind, round(time.time() - t, 1), 's', p.said.text(), '|', p.found.text()); assert 'under water' in p.said.text()
        settle(iface, 1500); grab(f'easy-flood-{kind}')
    p.flood(); p.bar.stop(); until(p); say('cancel:', p.said.text()); assert 'Stopped' in p.said.text()
    p.set_mode(True); settle(iface, 800); grab('pro'); p.set_mode(False)


def shot(iface, processing, root, out, say, grab, hand, p):
    """The picture in the README."""
    from plugins.hand_modeler import plugin
    from .steps import settle
    hand.dock.widget().setMinimumWidth(330); p.background(); settle(iface, 800); town = plugin.QgsRectangle(-90.885, 43.295, -90.82, 43.335); p.look(town); p.chosen(there(-90.85, 43.32)); until(p); p.water.setCurrentIndex(plugin.YEARS); p.flood(); until(p); p.look(town); iface.messageBar().clearWidgets(); settle(iface, 5000); say(p.said.text()); grab('shot')


def own(iface, processing, root, out, say, grab, hand, p):
    from .steps import settle
    p.source.setCurrentIndex(1); p.streams(); assert 'First choose' in p.said.text()
    p.save(); say(p.said.text())
    dem = QgsRasterLayer(str(root / 'testdata/kickapoo_dem_10m.tif'), 'Elevation'); QgsProject.instance().addMapLayer(dem); QgsProject.instance().setCrs(dem.crs()); p.dem.setLayer(dem)
    settle(iface, 800); grab('own-start'); t = time.time(); p.streams(); until(p); say(round(time.time() - t, 1), 's', p.said.text()); assert 'Ready' in p.said.text()
    settle(iface, 1500); p.stage.setValue(4); settle(iface, 1500); p.choose(dem.extent().center()); settle(iface, 500); say(p.note.text()); grab('own-flood')


def tools(iface, processing, root, out, say, grab, hand, p):
    """FIMserv's three steps, one by one."""
    from plugins.hand_modeler import noaa as source
    from qgis.PyQt.QtCore import QDateTime
    r = processing.run('hand:download', dict(HUC='07070006', RELEASE=0, FOLDER=str(out / 'w'))); say(r); f = r['FOLDER']
    for k, extra in enumerate((dict(SOURCE=2), dict(SOURCE=5, YEARS=1), dict(SOURCE=4, WHEN=QDateTime.fromString('2018-08-28T12:00:00', 'yyyy-MM-ddTHH:mm:ss')), dict(SOURCE=5, YEARS=5, ORDER=4), dict(SOURCE=5, YEARS=0), dict(SOURCE=5, YEARS=8))):
        q = processing.run('hand:flows', dict(FOLDER=f, HOW=0, FLOWS=str(out / f'q{k}.csv'), **extra)); d = processing.run('hand:noaa', dict(FOLDER=f, FLOWS=q['FLOWS'], DEPTH=str(out / f'd{k}.tif')))
        say(extra, len(open(q['FLOWS']).readlines()) - 1, 'rivers', os.path.getsize(d['DEPTH'])); assert QgsRasterLayer(d['DEPTH']).isValid()
    for name, bad in (('hand:download', dict(HUC='12', RELEASE=0, FOLDER=str(out))), ('hand:download', dict(RELEASE=0, FOLDER=str(out))), ('hand:flows', dict(FOLDER=str(out / 'profile'), SOURCE=2, FLOWS=str(out / 'x.csv'))),
                      ('hand:flows', dict(FOLDER=f, SOURCE=3, FLOWS=str(out / 'x.csv'))), ('hand:noaa', dict(FOLDER=f, DEPTH=str(out / 'x.tif'))), ('hand:noaa', dict(FOLDER=str(out / 'profile'), LEVEL=2, DEPTH=str(out / 'x.tif')))):
        try:
            processing.run(name, bad); raise AssertionError(f'{name} {bad} should have been refused')
        except Exception as e:
            assert not isinstance(e, AssertionError), e
            say(name, 'refused:', e)


def bathy(iface, processing, root, out, say, grab, hand, p):
    """The four easy jobs of Bathymetry, first with nothing chosen, then for real. The answer is known: a real canyon grid."""
    import numpy as np
    from plugins import bathymetry
    from qgis.core import QgsFeature, QgsGeometry, QgsRectangle, QgsVectorLayer

    from .steps import settle
    b = bathymetry.classFactory(iface); b.initGui(); b.show(True); prj = QgsProject.instance(); src = QgsRasterLayer(str(root / 'maps/data/monterey_m.tif'), 'Monterey Canyon'); q = b.dock.widget().widget(); assert q.pro is False
    for i, start in ((1, q.make_bed), (2, q.make_storage), (3, q.make_change)):
        q.job.setCurrentIndex(i); start(); say(i, q.said.text()); assert 'First choose' in q.said.text()
    prj.addMapLayer(src); prj.setCrs(src.crs()); rng = np.random.default_rng(1); box = (584000, 4058000, 594000, 4068000)
    pts = QgsVectorLayer(f'Point?crs={src.crs().authid()}&field=id:integer&field=Depth_m:double', 'Soundings', 'memory'); feats = []
    for x, y in zip(rng.uniform(box[0], box[2], 4000), rng.uniform(box[1], box[3], 4000)):
        z, ok = src.dataProvider().sample(QgsPointXY(x, y), 1)
        if ok:
            f = QgsFeature(pts.fields()); f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y))); f['Depth_m'] = -z; feats.append(f)
    pts.dataProvider().addFeatures(feats); water = QgsVectorLayer(f'Polygon?crs={src.crs().authid()}', 'Outline', 'memory'); f = QgsFeature(); f.setGeometry(QgsGeometry.fromRect(QgsRectangle(*box))); water.dataProvider().addFeatures([f]); prj.addMapLayers([pts, water])
    q.job.setCurrentIndex(1); q.points.setLayer(pts); q.water.setLayer(water); assert q.field.currentField() == 'Depth_m' and q.kind.currentIndex() == 1; settle(iface, 500); grab('bathy-bed'); q.make_bed(); until(q, 60); say(q.said.text()); assert 'typical error' in q.said.text()
    bed = next(m for m in prj.mapLayers().values() if m.name().startswith('Bed')); c = QgsPointXY(589000, 4063000); a, z = src.dataProvider().sample(c, 1)[0], bed.dataProvider().sample(c, 1)[0]; say('middle', a, z); assert abs(a - z) < 40
    q.job.setCurrentIndex(2); q.lake.setLayer(bed); q.make_storage(); until(q, 60); settle(iface, 500); say(q.said.text()); assert 'it holds' in q.said.text(); grab('bathy-volume')
    q.job.setCurrentIndex(3); q.was.setLayer(src); q.now.setLayer(src); q.make_change(); assert 'same layer' in q.said.text(); q.now.setLayer(bed); q.make_change(); until(q, 60); settle(iface, 500); say(q.said.text()); assert 'washed out' in q.said.text(); grab('bathy-change')
    q.job.setCurrentIndex(0); q.bed.setLayer(src); q.end(QgsPointXY(579500, 4076500)); q.end(QgsPointXY(590500, 4062000)); settle(iface, 500); say(q.note.text()); assert q.rating.isHidden() and q.slope.isHidden(); grab('bathy-section')
    q.set_mode(True); settle(iface, 500); assert not q.slope.isHidden() and q.jobs.isHidden(); say(q.note.text()); grab('bathy-pro'); q.set_mode(False); b.unload()


def phone(iface, processing, root, out, say, grab, hand, p):
    """An upright phone: every panel must fit the width, below the map, and a flood must be in view."""
    from plugins import bathymetry, map_sheet
    from plugins.hand_modeler import plugin

    from .steps import settle
    hand.unload(); w = iface.mainWindow(); docks = [d for d in w.findChildren(plugin.QWidget) if d.inherits('QDockWidget') and d.isVisible()]
    if w.width() > 700:                                      # not a phone: make the window as small as one
        [d.hide() for d in docks]; w.setMinimumSize(0, 0); w.resize(412, 860); settle(iface, 500)
    say('window', w.width(), w.height())
    for m in (bathymetry, map_sheet):
        q = m.classFactory(iface); q.initGui(); q.show(True); settle(iface, 600); inside(w, q.dock, say); grab('phone-' + q.key); q.unload()
    hand.initGui(); hand.show(True); settle(iface, 600); q = hand.dock.widget().widget(); inside(w, hand.dock, say); q.background(); settle(iface, 1500)
    import time
    hand.dock.widget().verticalScrollBar().setValue(0); q.bar.start('One second', lambda job: time.sleep(1), lambda job: None); settle(iface, 400); seen = q.bar.visibleRegion().boundingRect().height(); say('bar', seen, 'of', q.bar.height()); grab('phone-bar')
    assert q.bar.job and seen >= q.bar.height() - 2, 'the progress bar is out of sight'
    until(q); q.chosen(there(-90.72, 43.57)); until(q); q.water.setCurrentIndex(plugin.LEVEL); q.flood(); until(q); settle(iface, 2500)
    say(q.said.text(), iface.mapCanvas().extent().width()); assert iface.mapCanvas().extent().width() < 1.5e6; grab('phone-flood')


def tabs(iface, processing, root, out, say, grab, hand, p):
    """With another panel open on the right, each new one is a tab in front of it, with the full height."""
    from qgis.PyQt.QtCore import Qt
    from qgis.PyQt.QtWidgets import QDockWidget, QLabel

    from plugins import bathymetry

    from .steps import settle
    hand.unload(); w = iface.mainWindow(); other = QDockWidget('Another panel', w); other.setObjectName('other'); other.setWidget(QLabel('here before'))
    side = Qt.DockWidgetArea.BottomDockWidgetArea if w.width() < 700 and w.height() > w.width() else Qt.DockWidgetArea.RightDockWidgetArea
    w.addDockWidget(side, other); other.show(); settle(iface, 500); hand.initGui(); hand.show(True); settle(iface, 500); second = bathymetry.classFactory(iface); second.initGui(); second.show(True); settle(iface, 500)
    say(len(w.tabifiedDockWidgets(other)), 'tabs beside it, height', second.dock.height()); assert set(w.tabifiedDockWidgets(other)) >= {hand.dock, second.dock}; grab('tabs')
    assert not second.dock.visibleRegion().isEmpty() and hand.dock.visibleRegion().isEmpty() and second.action.isChecked() and not hand.action.isChecked()
    hand.action.trigger(); settle(iface, 500); assert not hand.dock.visibleRegion().isEmpty() and hand.action.isChecked() and not second.action.isChecked(), 'the button must bring its tab to the front'
    hand.action.trigger(); settle(iface, 500); assert hand.dock.isHidden() and not hand.action.isChecked()
    second.unload(); w.removeDockWidget(other); other.deleteLater(); settle(iface, 300)


def inside(w, dock, say):
    from qgis.PyQt.QtCore import QPoint
    a = dock.mapTo(w, QPoint(0, 0)); say(dock.windowTitle(), a.x(), a.y(), dock.width(), dock.height()); assert a.x() >= 0 and a.x() + dock.width() <= w.width() + 1, 'the panel does not fit'
    assert dock.height() > 200, 'too low to use'


def sheet(iface, processing, root, out, say, grab, hand, p):
    from plugins import map_sheet

    from .steps import settle
    m = map_sheet.classFactory(iface); m.initGui(); m.show(True); q = m.dock.widget().widget(); settle(iface, 300); assert q.notes.isHidden() and not q.title.isHidden(); assert q.make(show=False) is None; say(q.note.text())
    dem = QgsRasterLayer(str(root / 'testdata/kickapoo_dem_10m.tif'), 'Elevation'); QgsProject.instance().addMapLayer(dem); QgsProject.instance().setCrs(dem.crs()); iface.mapCanvas().setExtent(dem.extent()); q.title.setText('Kickapoo'); b = q.make(show=False); say(q.note.text(), b.spare); grab('sheet-easy')
    from plugins.map_sheet.sheet import STYLES
    assert len(STYLES) == 8
    for name in STYLES:                                                                # every style draws, fits its panel and stays chosen
        q.style.setCurrentText(name); b = q.make(show=False); r = b.export(out / f"style-{name.replace(' ', '-')}.png", 60); size = (out / f"style-{name.replace(' ', '-')}.png").stat().st_size; say(name, r, size, round(b.spare)); assert b.spare >= 0 and size > 20000 and q.about.text() == STYLES[name].about
    assert q.style.currentText() == name
    from qgis.core import QgsLayoutItemLabel
    for title in ('Seen from space against modeled', 'How often against how deep, all rivers of the county', 'Kickapoo River at Gays Mills'):      # a long title gets the lines it needs
        for name in STYLES:
            q.style.setCurrentText(name); q.title.setText(title); b = q.make(show=False)
            big = max((i for i in b.layout.items() if isinstance(i, QgsLayoutItemLabel)), key=lambda i: i.textFormat().size()); r = big.rect(); wide = big.sizeForText().width() / r.width(); there = int(r.height() / 6.9 + 0.1); assert wide <= there, (name, title, wide, there); assert b.spare >= 0 or name == 'Topographic', (name, b.spare)
    say('long titles fit'); q.title.setText('Kickapoo')
    q.style.setCurrentIndex(0)
    q.set_mode(True); assert not q.notes.isHidden(); grab('sheet-pro'); assert p.pro is False; hand.show(False); hand.show(True); settle(iface, 300); assert p.pro is True; say('the choice carries over'); q.set_mode(False); m.unload()


def run(iface, processing, root, out, say, grab):
    from plugins import hand_modeler
    hand = hand_modeler.classFactory(iface); hand.initGui(); hand.show(True); iface.mainWindow().resize(1600, 1000); p = hand.dock.widget().widget(); p.set_mode(False); part = os.environ.get('HYDRO_PART', 'own')
    part = {'noaa': noaa, 'past': noaa, 'shot': shot, 'own': own, 'tools': tools, 'bathy': bathy, 'sheet': sheet, 'phone': phone, 'tabs': tabs}[part]
    try:
        part(iface, processing, root, out, say, grab, hand, p)
    finally:
        hand.unload(); say('unloaded')
