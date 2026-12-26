"""The HAND panel. Easy: where, how much water, map it. Pro: every layer and setting, and the tools one by one."""
import os
import time

import numpy as np
from qgis.core import (QgsApplication, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsCsException, QgsMapLayerProxyModel, QgsPointXY, QgsProcessingContext, QgsProcessingFeedback, QgsProject,
                       QgsRasterLayer, QgsRectangle, QgsVectorLayer)
from qgis.gui import QgsFileWidget, QgsMapLayerComboBox
from qgis.PyQt.QtCore import QDate, Qt, QTimer
from qgis.PyQt.QtWidgets import QComboBox, QDateEdit, QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from . import model, noaa, tools
from .hydro import net, raster, style
from .hydro.algs import read_flows
from .hydro.chart import Axis, Chart, number
from .hydro.job import JobBar
from .hydro.net import Trouble
from .hydro.panel import BasePlugin, Panel, Tap, big, fresh, place, saved, words

NEXT, PAST, YEARS, LEVEL, FILE = range(5)
MOST = 25_000_000                                   # cells: a larger elevation raster is made coarser in easy mode, so no device runs out of memory


class HandPanel(Panel):
    def __init__(self, iface):
        super().__init__(iface)
        self.rating = self.catch = self.reach = None; self.kept = None; self.spot = None
        self.easy(); self.expert(); self.shared()
        self.timer = QTimer(self); self.timer.setInterval(120); self.timer.timeout.connect(self.rise)
        self.wait = QTimer(self); self.wait.setSingleShot(True); self.wait.setInterval(40); self.wait.timeout.connect(self.paint)
        self.slider.valueChanged.connect(lambda v: self.stage.setValue(self._stage(v)))
        self.stage.valueChanged.connect(self.moved); self.play.toggled.connect(self.run)
        self.hand.layerChanged.connect(self.changed); self.catches.layerChanged.connect(lambda _: setattr(self, 'catch', None))
        self.table.fileChanged.connect(self.load)
        self.only(False, self.simple); self.only(True, self.full)
        self.guess(); self.source_changed()

    # Easy mode

    def easy(self):
        self.simple = QWidget(); box = QVBoxLayout(self.simple); box.setContentsMargins(0, 0, 0, 0)
        self.source = QComboBox(); self.source.addItems(['NOAA\'s flood data (USA)', 'My own elevation raster']); self.source.setMinimumHeight(36)
        box.addWidget(words('<b>Make the flood map from</b>')); box.addWidget(self.source)
        self.online = QWidget(); one = QVBoxLayout(self.online); one.setContentsMargins(0, 0, 0, 0)
        self.street = big('Add a street map to find your river'); self.street.clicked.connect(self.background)
        self.where = big('Tap your river on the map'); self.middle = QPushButton('Or use the middle of the map'); self.middle.setMinimumHeight(36)
        self.found = words('Nothing chosen yet.')
        self.water = QComboBox(); self.water.setMinimumHeight(36); self.water.setToolTip('Forecasts and past days use the highest flow of each river')
        self.water.addItems(['Forecast, next 18 hours', 'A day in the past', 'A flood that comes once in…', 'Same depth in every river', 'My own file of flows'])
        self.day = QDateEdit(QDate(2018, 8, 28)); self.day.setCalendarPopup(True); self.day.setDateRange(QDate(noaa.FIRST_DAY), QDate(noaa.LAST_DAY)); self.day.setDisplayFormat('d MMMM yyyy')
        self.years = QComboBox(); self.years.addItems([f'{y} year{"s" * (y > 1)}' for y in noaa.YEARS]); self.years.setCurrentIndex(noaa.YEARS.index(50))
        self.deep = QDoubleSpinBox(); self.deep.setRange(0.1, 25); self.deep.setValue(3); self.deep.setSingleStep(0.5)
        self.deep.setSuffix(' m'); self.csv = QgsFileWidget(); self.csv.setFilter('Flows with feature_id and discharge (*.csv)')
        for w in (self.day, self.years, self.deep):
            w.setMinimumHeight(36)
        self.go = big('Map the flood'); f = self.go.font(); f.setBold(True); self.go.setFont(f)
        for w in (words('<b>1. Where</b>'), self.street, self.where, self.middle, self.found, words('<b>2. How much water</b>'), self.water, self.day, self.years, self.deep, self.csv, words('<b>3. Ready</b>'), self.go):
            one.addWidget(w)
        self.own = QWidget(); two = QVBoxLayout(self.own); two.setContentsMargins(0, 0, 0, 0)
        self.dem, self.unit = QgsMapLayerComboBox(), QComboBox(); self.dem.setFilters(QgsMapLayerProxyModel.Filter.RasterLayer); self.dem.setAllowEmptyLayer(True, 'Choose a raster'); self.dem.setLayer(None); self.unit.addItems(['Meters', 'Feet'])
        self.prepare = big('Find the streams'); f = self.prepare.font(); f.setBold(True); self.prepare.setFont(f)
        for w in (words('<b>1. Elevation raster</b>'), self.dem, words('Its elevations are in'), self.unit, self.prepare, words('<b>2. Raise the water</b><br>Move the slider and watch the map.')):
            two.addWidget(w)
        self.bar = JobBar(); self.said = words('')
        for w in (self.online, self.own):
            box.addWidget(w)
        self.add(self.simple); self.tap_where = Tap(self.iface, self.where); self.tap_where.tapped.connect(self.chosen)
        self.middle.clicked.connect(lambda: self.chosen(self.iface.mapCanvas().extent().center())); self.source.currentIndexChanged.connect(self.source_changed); self.water.currentIndexChanged.connect(self.water_changed)
        self.go.clicked.connect(lambda: self.flood()); self.prepare.clicked.connect(lambda: self.streams()); self.dem.layerChanged.connect(self.guess_unit)
        self.bar.busy.connect(lambda on: [b.setEnabled(not on) for b in (self.go, self.prepare, self.where, self.middle, self.source, *self.steps)])
        self.water_changed()

    def source_changed(self, *_):
        own = self.source.currentIndex() == 1; self.online.setVisible(not own); self.own.setVisible(own); self.mode_changed()

    def water_changed(self, *_):
        for k, w in ((PAST, self.day), (YEARS, self.years), (LEVEL, self.deep), (FILE, self.csv)):
            w.setVisible(self.water.currentIndex() == k)

    def mode_changed(self):
        own = self.pro or self.source.currentIndex() == 1
        for w in (self.level_box, self.save_button):
            w.setVisible(bool(own))
        self.street.setVisible(not QgsProject.instance().mapLayers())

    def background(self):
        prj = QgsProject.instance(); layer = QgsRasterLayer('type=xyz&url=https://tile.openstreetmap.org/%7Bz%7D/%7Bx%7D/%7By%7D.png&zmax=19&zmin=0', 'OpenStreetMap', 'wms')
        layer.setAttribution('© OpenStreetMap contributors'); prj.addMapLayer(layer); crs = QgsCoordinateReferenceSystem('EPSG:3857'); prj.setCrs(crs)
        QTimer.singleShot(300, lambda: self.isVisible() and self.look(QgsRectangle(-125, 24, -66, 50)))         # QGIS itself zooms to a first layer a moment later
        self.street.hide(); self.tell('Zoom in to your river, then press “Tap your river on the map”.')

    def look(self, box, crs='EPSG:4326'):
        c = self.iface.mapCanvas(); to = QgsCoordinateTransform(QgsCoordinateReferenceSystem(crs) if isinstance(crs, str) else crs, c.mapSettings().destinationCrs(), QgsProject.instance())
        c.setExtent(to.transformBoundingBox(box)); c.refresh()

    def chosen(self, point):
        self.where.setChecked(False); crs = self.iface.mapCanvas().mapSettings().destinationCrs()
        try:
            if not crs.isValid():
                raise Trouble('The project has no coordinate system, so this spot cannot be placed on Earth. Set one at the bottom right of the window.')
            p = QgsCoordinateTransform(crs, QgsCoordinateReferenceSystem('EPSG:4326'), QgsProject.instance()).transform(QgsPointXY(point))
        except (Trouble, QgsCsException) as e:
            self.tell(str(e) if isinstance(e, Trouble) else 'That spot is not on Earth. Choose another.', True); return
        self.spot = None; self.tell('')

        def work(job):
            huc, name = noaa.watershed(p.x(), p.y(), job.isCanceled); job.setProgress(50); files = noaa.listing(huc, stop=job.isCanceled); return huc, name, files, noaa.missing(files, self.folder(huc))

        def done(job):
            if job.result:
                huc, name, files, left = job.result; self.spot = huc, name, files
                self.found.setText(f'<b>{name}</b> watershed ({huc})<br>' + (f'{net.size(left)} to download, once.' if left else 'Already on this device.'))
            else:
                self.found.setText('Nothing chosen yet.'); self.tell(job.error, True)
        self.bar.start('Finding the watershed', work, done)

    def folder(self, huc, release='hand_fim_4_9_9_0'):
        return os.path.join(tools.home(), release, huc)

    def flood(self):
        """Download what is missing, get the flows, map the flood."""
        if not self.spot:
            self.tell('First choose where: tap your river on the map.', True); return
        huc, name, files = self.spot; kind = self.water.currentIndex(); folder = self.folder(huc); day, years, deep, file = self.day.date().toPyDate(), noaa.YEARS[self.years.currentIndex()], self.deep.value(), self.csv.filePath()
        what = {NEXT: 'forecast', PAST: f'{day:%Y-%m-%d}', YEARS: f'{years}-year flood', LEVEL: f'{deep:g} m of water', FILE: os.path.splitext(os.path.basename(file))[0]}[kind]
        if kind == FILE and not os.path.isfile(file):
            self.tell('Choose your file of flows first.', True); return
        self.tell(''); home = QgsProject.instance().homePath()

        def work(job):
            if kind not in (LEVEL, FILE):
                noaa.lower48(huc)                                              # say so before a long download, not after
            path = fresh(place(home, 'Flood maps'), f'{name} {what}' + (f' {time.strftime("%Y-%m-%d %H%M")}' if kind == NEXT else ''), '.tif'); stop = job.isCanceled; q = level = None; note = []
            noaa.download(huc, folder, files=files, say=job.say, progress=job.part(0, 0.6), stop=stop); job.say('Reading the rating curves'); tables = model.ratings(folder, job.say)
            if kind == LEVEL:
                level = deep
            elif kind == FILE:
                q = read_flows(file)
            else:
                q = tools.get_flows(huc, model.features(tables), {NEXT: 0, PAST: 3, YEARS: 5}[kind], day, 0, years, 'highest', job.say, job.part(0.6, 0.85), stop, note.append)
            job.say('Mapping the flood')
            try:
                r = model.noaa_flood(folder, path, q, level, tables, progress=job.part(0.85, 1), stop=stop)
            except BaseException:
                if os.path.exists(path):
                    os.remove(path)
                raise
            if not r['reaches']:
                os.remove(path); raise Trouble('None of the flows in that file belong to rivers in this watershed.' if kind == FILE else 'Every river here is dry at that time.')
            r['note'] = note; return r

        def done(job):
            r = job.result
            if not r:
                self.tell('Stopped. What was downloaded is kept.' if job.stopped else job.error, not job.stopped); return
            self.show_depth(r['path'], f'Flood depth: {name}, {what}', r['cells'])
            self.found.setText(f'<b>{name}</b> watershed ({huc})<br>Already on this device.')
            self.tell(self.sum(r['area_km2'], r['deepest_m']) + ''.join(f'<br>{n}' for n in r['note']) + saved(r['path']))
        self.bar.start(f'Flood map: {name}', work, done)

    @staticmethod
    def sum(area, deepest):
        return f'<b>{number(area)} km² ({number(area * 0.386102)} mi²) under water</b>, at most {deepest:.1f} m ({deepest / 0.3048:.0f} ft) deep.'

    def show_depth(self, path, name, wet=1):
        layer = QgsRasterLayer(path, name); alone = not QgsProject.instance().mapLayers()
        if not layer.isValid():
            self.tell(f'The flood map was made but could not be opened: {path}', True); return
        if wet:
            style.depth(layer)
        QgsProject.instance().addMapLayer(layer); c = self.iface.mapCanvas()
        try:
            box = QgsCoordinateTransform(layer.crs(), c.mapSettings().destinationCrs(), QgsProject.instance()).transformBoundingBox(layer.extent())
            seen = box.intersects(c.extent()) and c.extent().width() < 8 * box.width()          # from too far away a flood is a dot
        except QgsCsException:
            seen = False
        if alone or not seen:
            self.look(layer.extent(), layer.crs())

    def guess_unit(self, layer):
        """Many rasters say so themselves: in the band's unit, or by a coordinate system in feet with a height part."""
        self.unit.setCurrentIndex(0)
        if layer and layer.isValid() and layer.providerType() == 'gdal':
            try:
                from osgeo import gdal
                ds = gdal.Open(layer.source()); unit = ds.GetRasterBand(1).GetUnitType().lower(); self.unit.setCurrentIndex(int('ft' in unit or 'foot' in unit or 'feet' in unit))
            except (RuntimeError, AttributeError):
                pass

    def streams(self):
        """Terrain to HAND with settings that suit the raster, in the background."""
        dem = self.dem.currentLayer()
        if not dem:
            self.tell('First choose an elevation raster. Add one with Layer → Add Layer if the list is empty.', True); return
        if dem.providerType() != 'gdal':
            self.tell('That layer comes from a web service. Save it as a file first: right click (or long press) the layer, Export, Save As.', True); return
        if not dem.crs().isValid():
            self.tell('That raster has no coordinate system. Set it in the layer\'s properties first.', True); return
        name, source, unit = dem.name(), dem.source(), self.unit.currentIndex(); self.tell(''); home = QgsProject.instance().homePath(); feedback = QgsProcessingFeedback(); context = QgsProcessingContext(); context.setTransformContext(QgsProject.instance().transformContext())

        def work(job):
            folder = place(home, 'Flood maps'); base = fresh(folder, f'{name} streams', ''); os.makedirs(base); g = raster.gdal.Open(source); cells, note = g.RasterXSize * g.RasterYSize, ''; use = source
            if not cells or g.GetRasterBand(1).GetColorInterpretation() in (raster.gdal.GCI_PaletteIndex, raster.gdal.GCI_RedBand):
                raise Trouble('That raster is a picture, not elevations.')
            if cells > MOST:
                by = (cells / MOST) ** 0.5; use = os.path.join(base, 'elevation.tif'); job.say('Making a coarser copy, so this device can handle it')
                raster.gdal.Translate(use, g, width=int(g.RasterXSize / by), height=int(g.RasterYSize / by), resampleAlg='average', creationOptions=['TILED=YES', 'COMPRESS=DEFLATE']); note = f'The raster is large, so every {by:.1f} cells were made one. Pro mode uses it whole.'
            grid = raster.Grid(np.empty((g.RasterYSize, g.RasterXSize), bool), g.GetGeoTransform(), g.GetProjection()); size = grid.cell; land = size[0] * size[1] * cells / 1e6
            area = min(1.0, max(land / 200, 200 * size[0] * size[1] / 1e6))    # a square kilometer, or less when the raster is small
            feedback.progressChanged.connect(lambda p: job.setProgress(p)); job.say('Finding the streams and how high the land is above them')
            alg = QgsApplication.processingRegistry().algorithmById('hand:terrain').create(); out = {k: os.path.join(base, f) for k, f in dict(HAND='hand.tif', CATCH='catchments.tif', REACHES='streams.gpkg', RATING='rating.csv').items()}
            job.isCanceled() or alg.run(dict(DEM=use, UNIT=unit, AREA=area, N=0.06, LONGEST=1500, LEAST=1e-4, **out), context, feedback, catchExceptions=False)
            if job.isCanceled():
                raise net.Stopped()
            return out, note

        def done(job):
            if not job.result:
                self.tell('Stopped.' if job.stopped else job.error, not job.stopped); return
            out, note = job.result; prj = QgsProject.instance(); made = {}
            for key, title in (('CATCH', 'Reach catchments'), ('REACHES', 'Streams'), ('HAND', 'Height above nearest drainage')):
                layer = (QgsVectorLayer if key == 'REACHES' else QgsRasterLayer)(out[key], f'{title}: {name}'); made[key] = layer
                if key == 'REACHES':
                    layer.renderer().symbol().setColor(style.QColor(style.DEPTH[2]))
                elif key == 'HAND':
                    style.height(layer)
                prj.addMapLayer(layer)
            node = prj.layerTreeRoot().findLayer(made['CATCH'].id()); node and node.setItemVisibilityChecked(False)
            self.hand.setLayer(made['HAND']); self.catches.setLayer(made['CATCH']); self.table.setFilePath(out['RATING']); self.look(made['HAND'].extent(), made['HAND'].crs())
            self.tell('Ready. Move the slider to raise the water, or tap a reach for its flow.' + (f'<br>{note}' if note else '')); self.stage.setValue(2)
        job = self.bar.start('Finding the streams', work, done); job and self.bar.job.taskTerminated.connect(feedback.cancel)

    # Pro mode

    def expert(self):
        self.full = QWidget(); box = QVBoxLayout(self.full); box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(words('<b>From NOAA\'s data (USA)</b>')); self.steps = []
        for text, tool in (('1. Download a watershed…', 'download'), ('2. Get river flows…', 'flows'), ('3. Map the flood…', 'noaa')):
            b = QPushButton(text); b.setMinimumHeight(36); b.clicked.connect(lambda _, t=tool: self.open(t, self.last(t))); box.addWidget(b)
        box.addWidget(words('<b>From elevations</b>')); start = QPushButton('Terrain to HAND…'); start.setMinimumHeight(36); start.clicked.connect(lambda: self.open('terrain', {})); box.addWidget(start)
        form = QFormLayout(); form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.hand, self.catches = QgsMapLayerComboBox(), QgsMapLayerComboBox()
        for b in (self.hand, self.catches):
            b.setFilters(QgsMapLayerProxyModel.Filter.RasterLayer); b.setAllowEmptyLayer(True)
        self.table = QgsFileWidget(); self.table.setFilter('Rating curves (*.csv)')
        form.addRow('HAND layer', self.hand); form.addRow('Catchments', self.catches); form.addRow('Rating curves', self.table); box.addLayout(form); self.add(self.full)

    def last(self, tool):
        """The watershed chosen in easy mode carries over."""
        if not self.spot or tool == 'download':
            return {'HUC': self.spot[0]} if self.spot else {}
        folder = self.folder(self.spot[0]); return {'FOLDER': folder} if os.path.isdir(folder) else {}

    # Both

    def shared(self):
        self.level_box = QWidget(); box = QVBoxLayout(self.level_box); box.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout(); self.slider = QSlider(Qt.Orientation.Horizontal); self.slider.setRange(0, 1000); self.slider.setMinimumHeight(36)
        self.stage = QDoubleSpinBox(); self.stage.setRange(0, 25); self.stage.setDecimals(2); self.stage.setSingleStep(0.1); self.stage.setSuffix(' m')
        self.play = QPushButton('Play'); self.play.setCheckable(True)
        for w in (self.stage, self.play):
            w.setMinimumHeight(36); row.addWidget(w)
        self.pick = QPushButton('Tap a reach for its rating curve'); self.pick.setMinimumHeight(36); self.note = words('Run "Terrain to HAND", then choose its layers here.'); self.chart = Chart()
        for w in (words('Water level above the stream'), self.slider, row, self.pick, self.note, self.chart):
            box.addLayout(w) if w is row else box.addWidget(w)
        self.save_button = QPushButton('Save this flood as a depth raster…'); self.save_button.setMinimumHeight(36); self.save_button.clicked.connect(self.save)
        self.add(self.bar, self.said, self.level_box, self.save_button); self.box.addStretch(1); self.said.hide()
        self.chart.clear('Rating curve'); self.tap = Tap(self.iface, self.pick); self.tap.tapped.connect(self.choose)

    # the slider is finer near zero, where most of a flood happens
    def _stage(self, v): return round(25 * (v / 1000) ** 2, 2)
    def _slide(self, h): return round(1000 * (h / 25) ** 0.5)

    def guess(self):
        for layer in QgsProject.instance().mapLayers().values():
            name = layer.name().lower()
            if 'height above nearest' in name or name.startswith('hand'):
                self.hand.setLayer(layer)
            elif 'reach catchments' in name:
                self.catches.setLayer(layer)

    def open(self, tool, values):
        import processing
        processing.execAlgorithmDialog('hand:' + tool, values)
        self.guess()

    def changed(self, layer):
        if self.kept and self.kept[0] in QgsProject.instance().mapLayers().values():
            self.kept[0].setRenderer(self.kept[1]); self.kept[0].triggerRepaint()
        self.kept = (layer, layer.renderer().clone()) if layer else None

    def moved(self, h):
        self.slider.blockSignals(True); self.slider.setValue(self._slide(h)); self.slider.blockSignals(False)
        self.wait.start()

    def paint(self):
        """No raster is made: the HAND layer itself is redrawn, blue below the water level and clear above."""
        layer, h = self.hand.currentLayer(), self.stage.value()
        if not layer:
            return
        if h <= 0:
            if self.kept:
                layer.setRenderer(self.kept[1].clone()); layer.triggerRepaint()
        else:
            c = style.DEPTH
            stops = [(0, c[4]), (h * 0.3, c[3]), (h * 0.6, c[2]), (h * 0.85, c[1]), (h, c[0])]
            style.ramp(layer, stops, 0.85)
            shader = layer.renderer().shader().rasterShaderFunction(); shader.setClip(True)          # clear above the water
            layer.triggerRepaint()
        self.draw()

    def run(self, on):
        self.play.setText('Stop' if on else 'Play')
        if on:
            if self.stage.value() >= 10:
                self.stage.setValue(0)
            self.timer.start()
        else:
            self.timer.stop()

    def rise(self):
        h = self.stage.value() + 0.1
        self.stage.setValue(h)
        if h >= 10:
            self.play.setChecked(False)

    def load(self, path):
        try:
            self.rating = model.Rating(path) if path and os.path.exists(path) else None
        except (ValueError, KeyError) as e:
            self.rating = None; self.note.setText(f'That file is not a table of rating curves: {e}')
        self.draw()

    def choose(self, point):
        layer = self.catches.currentLayer()
        if not layer or not self.rating:
            self.note.setText('Choose the catchments layer and the rating curves first.'); return
        p = QgsCoordinateTransform(self.iface.mapCanvas().mapSettings().destinationCrs(), layer.crs(), QgsProject.instance()).transform(point)
        value, ok = layer.dataProvider().sample(p, 1)
        code = {c: i for i, c in self.rating.code.items()}
        self.reach = code.get(int(value)) if ok and np.isfinite(value) else None
        if self.reach is None:
            self.note.setText('No reach drains that spot.')
        self.draw()

    def draw(self):
        if not self.rating or self.reach not in self.rating.curve:
            return
        s, q = self.rating.curve[self.reach]; h = self.stage.value()
        flow = float(np.interp(h, s, q)); top = max(2, min(len(s) - 1, int(np.searchsorted(s, max(h * 1.6, 5)))))
        name = self.rating.feature.get(self.reach)
        self.note.setText(f'<b>Reach {self.reach}</b>' + (f' (feature {name})' if name else '') + (f'<br>{h:.2f} m of water carries about {number(flow)} m³/s ({number(flow / 0.0283168)} ft³/s).' if h else ''))
        self.chart.show_lines(Axis('Flow (m³/s)', low=0), Axis('Stage (m)', low=0), [dict(x=q[:top + 1], y=s[:top + 1], name='Stage')],
                              [('y', h, f'{h:.2f} m')] if h else [])

    def save(self):
        h, c = self.hand.currentLayer(), self.catches.currentLayer()
        if not h or not c:
            (self.note.setText if self.pro else lambda t: self.tell(t, True))('Find the streams first, so there is a flood to save.' if not self.pro else 'Choose the HAND layer and the catchments first.'); return
        self.open('flood', {k: v for k, v in dict(HAND=h, CATCH=c, FROM=0, VALUE=self.stage.value(), RATING=self.table.filePath() or None).items() if v is not None})

    def closeEvent(self, e):
        self.timer.stop(); self.bar.drop(); self.iface.mapCanvas().unsetMapTool(self.tap); self.iface.mapCanvas().unsetMapTool(self.tap_where); super().closeEvent(e)


class Plugin(BasePlugin):
    key, title, folder, tools, panel = 'hand', 'HAND Flood Modeler', os.path.dirname(__file__), tools.ALL, HandPanel
