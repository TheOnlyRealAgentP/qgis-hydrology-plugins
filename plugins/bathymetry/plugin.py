"""The bathymetry panel. Easy: four common jobs, a few questions each. Pro: the cross section with every setting, and all the tools."""
import csv
import math
import os

import numpy as np
from qgis.core import QgsCoordinateTransform, QgsDistanceArea, QgsFieldProxyModel, QgsGeometry, QgsMapLayerProxyModel, QgsPointXY, QgsProject, QgsRasterLayer, Qgis
from qgis.gui import QgsFieldComboBox, QgsMapLayerComboBox, QgsRubberBand
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from . import model, tools
from .hydro import style
from .hydro.chart import Axis, Chart, number
from .hydro.job import JobBar
from .hydro.net import Trouble
from .hydro.panel import BasePlugin, Panel, Tap, big, fresh, place, saved, words

FEET, CFS = 0.3048, 0.028316846592


class SectionPanel(Panel):
    def __init__(self, iface):
        super().__init__(iface)
        self.ends, self.station, self.z, self.old = [], None, None, None
        form = QFormLayout(); form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.bed, self.before, self.unit = QgsMapLayerComboBox(), QgsMapLayerComboBox(), QComboBox(); self.unit.addItems(['Meters', 'Feet'])
        for box in (self.bed, self.before):
            box.setFilters(QgsMapLayerProxyModel.Filter.RasterLayer); box.setAllowEmptyLayer(True)
        self.before.setLayer(None)
        self.slope, self.n = QDoubleSpinBox(), QDoubleSpinBox(); self.slope.setDecimals(6); self.slope.setRange(0, 1); self.slope.setSpecialValueText('Still water'); self.slope.setValue(0.001); self.slope.setSingleStep(0.0005)
        self.n.setDecimals(3); self.n.setRange(0.005, 0.5); self.n.setValue(0.035); self.n.setSingleStep(0.005)
        for text, w in (('Bed or terrain', self.bed), ('Elevations are in', self.unit), ('Earlier survey', self.before), ('River slope', self.slope), ("Manning's n", self.n)):
            form.addRow(text, w)
        self.pick = QPushButton('Tap both ends of a section'); self.pick.setMinimumHeight(40)
        self.section, self.rating = Chart(), Chart(height=200)
        self.level = QSlider(Qt.Orientation.Horizontal); self.level.setRange(0, 1000); self.level.setValue(400); self.level.setMinimumHeight(36)
        self.note = QLabel('Choose a raster, then tap the left bank and the right bank.'); self.note.setWordWrap(True)
        save = QPushButton('Save this section as CSV…')
        self.easy(); self.profile_box = QWidget(); box = QVBoxLayout(self.profile_box); box.setContentsMargins(0, 0, 0, 0); box.addLayout(form)
        for w in (self.pick, self.section, QLabel('Water level'), self.level, self.note, self.rating, save):
            box.addWidget(w)
        self.pages.insert(0, self.profile_box); self.box.addWidget(self.profile_box)
        for w in self.pages[1:]:
            self.box.addWidget(w)
        self.bar, self.said = JobBar(), words(''); self.said.hide(); self.add(self.bar, self.said); self.expert(); self.box.addStretch(1)
        self.bar.busy.connect(lambda on: [b.setEnabled(not on) for b in self.starts]); self.job.currentIndexChanged.connect(self.mode_changed)
        self.only(False, self.jobs); self.only(True, self.more, self.before, self.slope, self.n)
        self.section.clear('Cross section'); self.rating.clear('Rating curve')
        self.band = QgsRubberBand(iface.mapCanvas(), Qgis.GeometryType.Line); self.band.setColor(QColor('#e8590c')); self.band.setWidth(3)
        self.tap = Tap(iface, self.pick); self.tap.tapped.connect(self.end)
        self.level.valueChanged.connect(self.draw); save.clicked.connect(self.save)
        for signal in (self.slope.valueChanged, self.n.valueChanged):
            signal.connect(self.draw)
        for signal in (self.bed.layerChanged, self.before.layerChanged, self.unit.currentIndexChanged):
            signal.connect(self.read)

    # Easy mode: one question at a time

    def easy(self):
        self.jobs = QWidget(); box = QVBoxLayout(self.jobs); box.setContentsMargins(0, 0, 0, 0); self.job = QComboBox(); self.job.setMinimumHeight(36)
        self.job.addItems(['See a cross section', 'Make a bed from depth points', 'See what a lake holds', 'Compare two surveys']); box.addWidget(words('<b>What do you want to do?</b>')); box.addWidget(self.job); self.add(self.jobs)
        kind = QgsMapLayerProxyModel.Filter; self.pages, self.starts = [], []

        def layer(what, may=False):
            b = QgsMapLayerComboBox(); b.setFilters(what); b.setAllowEmptyLayer(True, 'None' if may else 'Choose a layer'); b.setLayer(None); b.setMinimumHeight(36); return b

        def page(rows, text, start):
            w = QWidget(); f = QFormLayout(w); f.setContentsMargins(0, 0, 0, 0); f.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
            for name, field in rows:
                f.addRow(name, field)
            b = big(text); b.clicked.connect(lambda: start()); f.addRow(b); self.pages.append(w); self.starts.append(b)
        self.points, self.field, self.water, self.line, self.ground = layer(kind.PointLayer), QgsFieldComboBox(), layer(kind.PolygonLayer), layer(kind.LineLayer, True), layer(kind.RasterLayer, True)
        self.kind = QComboBox(); self.kind.addItems(['Heights of the bed', 'Depths below the water']); self.top = QDoubleSpinBox(); self.top.setRange(-12000, 9000); self.top.setDecimals(2)
        self.field.setFilters(QgsFieldProxyModel.Filter.Numeric); self.points.layerChanged.connect(self.choose_field); self.field.fieldChanged.connect(self.guess_kind); self.top.setEnabled(False); self.kind.currentIndexChanged.connect(lambda i: self.top.setEnabled(i == 1))
        page((('Depth points', self.points), ('The number to use', self.field), ('Those numbers are', self.kind), ('Height of the water surface', self.top), ('Outline of the water', self.water), ('River center line (none for a lake)', self.line), ('Terrain around it, if you have it', self.ground)), 'Make the bed', self.make_bed)
        self.lake, self.lake_unit, self.inside = layer(kind.RasterLayer), QComboBox(), layer(kind.PolygonLayer, True); self.lake_unit.addItems(['Meters', 'Feet'])
        page((('Lake bed or terrain', self.lake), ('Its heights are in', self.lake_unit), ('Only inside this outline', self.inside)), 'Work out the volume', self.make_storage); self.table = Chart(height=200); self.table.clear('Volume at each level'); self.pages[-1].layout().addRow(self.table)
        self.was, self.now = layer(kind.RasterLayer), layer(kind.RasterLayer); page((('Earlier survey', self.was), ('Later survey', self.now)), 'Show what changed', self.make_change)

    def expert(self):
        self.more = QWidget(); box = QVBoxLayout(self.more); box.setContentsMargins(0, 0, 0, 0); box.addWidget(words('<b>All the tools</b>'))
        for t in tools.ALL:
            b = QPushButton(t.title + '…'); b.setMinimumHeight(36); b.clicked.connect(lambda _, k=t.key: self.open(k)); box.addWidget(b)
        self.add(self.more)

    def open(self, tool):
        import processing
        processing.execAlgorithmDialog('bathymetry:' + tool, {})

    def mode_changed(self, *_):
        for i, w in enumerate(self.pages):
            w.setVisible(i == 0 if self.pro else i == self.job.currentIndex())
        self.draw() if self.z is not None else self.rating.setVisible(bool(self.pro)); self.tell('')

    def choose_field(self, layer):
        self.field.setLayer(layer); names = [f.name() for f in layer.fields() if f.isNumeric()] if layer else []
        for want in ('depth', 'elev', 'bed', 'height', 'z'):
            hit = next((n for n in names if want in n.lower()), None)
            if hit:
                self.field.setField(hit); break

    def guess_kind(self, name): self.kind.setCurrentIndex(int('dep' in (name or '').lower()))

    def need(self, *pairs):
        for box, what in pairs:
            if not box.currentLayer():
                raise Trouble(f'First choose {what}.')

    def begin(self, title, tool, values, done):
        """Say what is wrong in the panel, never in an error window."""
        def finish(job):
            if job.result:
                try:
                    done(job.result)
                except (OSError, ValueError) as e:
                    self.tell(f'The result could not be opened: {e}', True)
            else:
                self.tell('Stopped.' if job.stopped else job.error, not job.stopped)
        self.tell(''); self.bar.tool(title, 'bathymetry:' + tool, values, finish)

    def show_raster(self, path, name, paint):
        layer = QgsRasterLayer(path, name)
        if not layer.isValid():
            raise ValueError(path)
        paint(layer); QgsProject.instance().addMapLayer(layer); c = self.iface.mapCanvas(); to = QgsCoordinateTransform(layer.crs(), c.mapSettings().destinationCrs(), QgsProject.instance())
        box = to.transformBoundingBox(layer.extent())
        if not box.intersects(c.extent()) or box.width() < c.extent().width() / 20:
            c.setExtent(box); c.refresh()

    def make_bed(self):
        try:
            self.need((self.points, 'the layer with the depth points'), (self.water, 'the outline of the water'))
            if not self.field.currentField():
                raise Trouble('That layer has no numbers to use. Choose another layer of points.')
            box = self.water.currentLayer().extent(); size = max(box.width(), box.height()) / 1000; ten = 10 ** math.floor(math.log10(size)) if size > 0 else 1; cell = next((k * ten for k in (1, 2, 5) if k * ten >= size), 10 * ten)       # about 1000 cells across, a round number
            name = self.points.currentLayer().name(); path = fresh(place(QgsProject.instance().homePath()), f'{name} bed', '.tif')
            self.begin('Making the bed', 'bed', {k: v for k, v in dict(POINTS=self.points.currentLayer(), Z=self.field.currentField(), KIND=self.kind.currentIndex(), SURFACE=self.top.value(), WATER=self.water.currentLayer(), LINE=self.line.currentLayer(), DEM=self.ground.currentLayer(),
                                                                          CELL=cell, STRETCH=5, BED=path).items() if v is not None}, lambda r: (self.show_raster(path, f'Bed: {name}', tools.bed_look), self.tell('<br>'.join(t for t in r['told'] if 'soundings' in t) + saved(path))))
        except Trouble as e:
            self.tell(str(e), True)

    def make_storage(self):
        try:
            self.need((self.lake, 'the lake bed or terrain')); lake = self.lake.currentLayer(); feet = self.lake_unit.currentIndex() == 1; path = fresh(place(QgsProject.instance().homePath()), f'{lake.name()} volume', '.csv')
            s = lake.dataProvider().bandStatistics(1); step = (s.maximumValue - s.minimumValue) / 60
            if not step > 0:
                raise Trouble('That raster is flat or empty, so it holds nothing.')

            def done(r):
                with open(path, encoding='utf-8') as f:
                    rows = [[float(v) for v in row] for row in list(csv.reader(f))[1:]]
                unit = 'ft' if feet else 'm'; col = 4 if feet else 2; self.table.show_lines(Axis('Volume (acre-feet)' if feet else 'Volume (m³)', low=0), Axis(f'Water level ({unit})'), [dict(x=[v[col] for v in rows], y=[v[0] for v in rows], name='Volume')]); full = rows[-1]
                self.tell(f'<b>Full to {full[0]:.1f} {unit} it holds {number(full[2])} m³ ({number(full[4])} acre-feet)</b> under {number(full[1] / 1e4)} ha of water.' + saved(path))
            self.begin('Adding up the volume', 'storage', {k: v for k, v in dict(DEM=lake, UNIT=int(feet), INSIDE=self.inside.currentLayer(), STEP=step, TABLE=path).items() if v is not None}, done)
        except Trouble as e:
            self.tell(str(e), True)

    def make_change(self):
        try:
            self.need((self.was, 'the earlier survey'), (self.now, 'the later survey')); a, b = self.was.currentLayer(), self.now.currentLayer()
            if a == b:
                raise Trouble('Those are the same layer. Choose two different surveys.')
            path = fresh(place(QgsProject.instance().homePath()), f'{b.name()} change', '.tif')
            self.begin('Comparing the surveys', 'change', dict(BEFORE=a, AFTER=b, E1=0, E2=0, OUT=path), lambda r: (self.show_raster(path, f'Change: {a.name()} to {b.name()}', style.change), self.tell(
                f'<b>Filled {number(r["FILLED"])}, washed out {number(r["WASHED_OUT"])}</b> (m³ when the heights are in meters). Blue rose, red fell.' + saved(path))))
        except Trouble as e:
            self.tell(str(e), True)

    # The cross section

    def end(self, point):
        self.ends = [point] if len(self.ends) != 1 else [self.ends[0], point]
        self.band.setToGeometry(QgsGeometry.fromPolylineXY(self.ends * (2 if len(self.ends) == 1 else 1)), None)
        self.note.setText('Now tap the other bank.') if len(self.ends) == 1 else self.read()

    def profile(self, layer, x, y):
        crs = self.iface.mapCanvas().mapSettings().destinationCrs(); to = QgsCoordinateTransform(crs, layer.crs(), QgsProject.instance()); data = layer.dataProvider()
        v = [data.sample(to.transform(QgsPointXY(a, b)), 1) for a, b in zip(x, y)]
        return np.array([z if ok else np.nan for z, ok in v]) * self.high()

    def high(self): return FEET if self.unit.currentIndex() else 1.0

    def read(self, *_):
        layer = self.bed.currentLayer()
        if len(self.ends) != 2 or not layer:
            return
        a, b = self.ends; f = np.linspace(0, 1, 400); x, y = a.x() + f * (b.x() - a.x()), a.y() + f * (b.y() - a.y())
        crs = self.iface.mapCanvas().mapSettings().destinationCrs(); d = QgsDistanceArea(); d.setSourceCrs(crs, QgsProject.instance().transformContext()); d.setEllipsoid(QgsProject.instance().ellipsoid())
        self.station = f * d.convertLengthMeasurement(d.measureLine(a, b), Qgis.DistanceUnit.Meters); self.z = self.profile(layer, x, y)
        other = self.before.currentLayer(); self.old = self.profile(other, x, y) if other else None
        self.draw()

    def draw(self, *_):
        z = self.z
        if z is None or np.isfinite(z).sum() < 3:
            if len(self.ends) == 2:
                self.note.setText('That line does not cross the raster.')
            return
        u = self.high(); low, top = float(np.nanmin(z)), float(np.nanmax(z)); top = 0.0 if top < 0 else top; level = low + (top - low) * self.level.value() / 1000; s = self.station; slope, n = self.slope.value(), self.n.value()
        A, P, T = model.wetted(s, z, level); q = model.manning(A, P, slope, n); name = 'ft' if u != 1 else 'm'
        keep = np.isfinite(z); water = np.where(z < level, level, z)
        lines = [dict(x=s[keep] / u, y=water[keep] / u, y2=z[keep] / u, name='Water', kind='water', slot=0), dict(x=s[keep] / u, y=z[keep] / u, name='Bed', kind='ground')]
        if self.old is not None and np.isfinite(self.old).any():
            k = np.isfinite(self.old); lines.append(dict(x=s[k] / u, y=self.old[k] / u, name='Earlier', slot=1))
        self.section.show_lines(Axis(f'Station ({name})', low=0, high=s[-1] / u), Axis(f'Elevation ({name})'), lines)
        self.rating.setVisible(slope > 0 and bool(self.pro)); size = f'<br>Area {number(A / u ** 2)} {name}², top width {number(T / u)} {name}, '
        if slope > 0 and self.pro:
            h = np.linspace(low, top, 40)[1:]; flows = []
            for v in h:
                a, per, _ = model.wetted(s, z, v); flows.append(model.manning(a, per, slope, n))
            f = CFS if u != 1 else 1.0; what = 'ft³/s' if u != 1 else 'm³/s'
            self.rating.show_lines(Axis(f'Flow ({what})', low=0), Axis(f'Water level ({name})'), [dict(x=[v / f for v in flows], y=h / u, name='Rating curve')], [('y', level / u, f'{level / u:.2f} {name}')])
            text = (f'<b>{number(q / f)} {what}</b> at {level / u:.2f} {name}, {(level - low) / u:.2f} {name} deep{size}'
                    f'hydraulic radius {number(A / P / u if P else 0)} {name}, speed {number(q / A / u if A else 0)} {name}/s')
            how = 'Uniform flow by Manning\'s equation. Every low spot below the level counts as wet.'
        else:                   # a lake or the sea, or easy mode: no flow, so no rating curve
            text = f'<b>{number((level - low) / u)} {name} deep</b> at {level / u:.2f} {name}{size}mean depth {number(A / T / u if T else 0)} {name}'
            how = 'Every low spot below the level counts as wet.'
        if self.old is not None:
            both = np.isfinite(z) & np.isfinite(self.old); step = s[1] - s[0]; text += f'<br>Change since the earlier survey: {number(float((z - self.old)[both].sum() * step) / u ** 2)} {name}² of section'
        self.note.setText(f'{text}<br><small>{how}</small>')

    def save(self):
        if self.z is None:
            self.note.setText('Draw a section first.'); return
        path, _ = QFileDialog.getSaveFileName(self, 'Save the section', 'cross_section.csv', 'CSV files (*.csv)')
        if path:
            u = self.high()
            with open(path, 'w', newline='', encoding='utf-8') as f:
                w = csv.writer(f); w.writerow(['station', 'elevation']); w.writerows((f'{a / u:.3f}', f'{b / u:.3f}') for a, b in zip(self.station, self.z) if math.isfinite(b))

    def closeEvent(self, e):
        self.bar.drop()
        self.iface.mapCanvas().scene().removeItem(self.band); self.iface.mapCanvas().unsetMapTool(self.tap); super().closeEvent(e)


class Plugin(BasePlugin):
    key, title, folder, tools, panel = 'bathymetry', 'Bathymetry', os.path.dirname(__file__), tools.ALL, SectionPanel
