"""The cross-section panel: tap two points on the map and see the bed, the water and the flow it carries."""
import csv
import math
import os

import numpy as np
from qgis.core import QgsCoordinateTransform, QgsDistanceArea, QgsGeometry, QgsMapLayerProxyModel, QgsPointXY, QgsProject, Qgis
from qgis.gui import QgsMapLayerComboBox, QgsRubberBand
from qgis.PyQt.QtCore import Qt
from qgis.PyQt.QtGui import QColor
from qgis.PyQt.QtWidgets import QComboBox, QDoubleSpinBox, QFileDialog, QFormLayout, QLabel, QPushButton, QSlider

from . import model, tools
from .hydro.chart import Axis, Chart, number
from .hydro.panel import BasePlugin, Panel, Tap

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
        self.add(form, self.pick, self.section, QLabel('Water level'), self.level, self.note, self.rating, save)
        self.section.clear('Cross section'); self.rating.clear('Rating curve')
        self.band = QgsRubberBand(iface.mapCanvas(), Qgis.GeometryType.Line); self.band.setColor(QColor('#e8590c')); self.band.setWidth(3)
        self.tap = Tap(iface, self.pick); self.tap.tapped.connect(self.end)
        self.level.valueChanged.connect(self.draw); save.clicked.connect(self.save)
        for signal in (self.slope.valueChanged, self.n.valueChanged):
            signal.connect(self.draw)
        for signal in (self.bed.layerChanged, self.before.layerChanged, self.unit.currentIndexChanged):
            signal.connect(self.read)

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
        self.rating.setVisible(slope > 0); size = f'<br>Area {number(A / u ** 2)} {name}², top width {number(T / u)} {name}, '
        if slope > 0:
            h = np.linspace(low, top, 40)[1:]; flows = []
            for v in h:
                a, per, _ = model.wetted(s, z, v); flows.append(model.manning(a, per, slope, n))
            f = CFS if u != 1 else 1.0; what = 'ft³/s' if u != 1 else 'm³/s'
            self.rating.show_lines(Axis(f'Flow ({what})', low=0), Axis(f'Water level ({name})'), [dict(x=[v / f for v in flows], y=h / u, name='Rating curve')], [('y', level / u, f'{level / u:.2f} {name}')])
            text = (f'<b>{number(q / f)} {what}</b> at {level / u:.2f} {name}, {(level - low) / u:.2f} {name} deep{size}'
                    f'hydraulic radius {number(A / P / u if P else 0)} {name}, speed {number(q / A / u if A else 0)} {name}/s')
            how = 'Uniform flow by Manning\'s equation. Every low spot below the level counts as wet.'
        else:                   # a lake or the sea: nothing flows, so no rating curve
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
        self.iface.mapCanvas().scene().removeItem(self.band); self.iface.mapCanvas().unsetMapTool(self.tap); super().closeEvent(e)


class Plugin(BasePlugin):
    key, title, folder, tools, panel = 'bathymetry', 'Bathymetry', os.path.dirname(__file__), tools.ALL, SectionPanel
