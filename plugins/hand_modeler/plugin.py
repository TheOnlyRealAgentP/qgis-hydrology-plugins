"""The HAND panel: watch a flood rise on the map, and read the rating curve of any reach."""
import os

import numpy as np
from qgis.core import QgsCoordinateTransform, QgsMapLayerProxyModel, QgsProject
from qgis.gui import QgsFileWidget, QgsMapLayerComboBox
from qgis.PyQt.QtCore import Qt, QTimer
from qgis.PyQt.QtWidgets import QDoubleSpinBox, QFormLayout, QHBoxLayout, QLabel, QPushButton, QSlider

from . import model, tools
from .hydro import raster, style
from .hydro.chart import Axis, Chart, number
from .hydro.panel import BasePlugin, Panel, Tap


class HandPanel(Panel):
    def __init__(self, iface):
        super().__init__(iface)
        self.rating = self.catch = self.reach = None; self.kept = None
        form = QFormLayout(); form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        self.hand, self.catches = QgsMapLayerComboBox(), QgsMapLayerComboBox()
        for box in (self.hand, self.catches):
            box.setFilters(QgsMapLayerProxyModel.Filter.RasterLayer); box.setAllowEmptyLayer(True)
        self.table = QgsFileWidget(); self.table.setFilter('Rating curves (*.csv)')
        form.addRow('HAND layer', self.hand); form.addRow('Catchments', self.catches); form.addRow('Rating curves', self.table)
        row = QHBoxLayout(); self.slider = QSlider(Qt.Orientation.Horizontal); self.slider.setRange(0, 1000); self.slider.setMinimumHeight(36)
        self.stage = QDoubleSpinBox(); self.stage.setRange(0, 25); self.stage.setDecimals(2); self.stage.setSingleStep(0.1); self.stage.setSuffix(' m')
        self.play = QPushButton('Play'); self.play.setCheckable(True)
        for w in (self.stage, self.play):
            row.addWidget(w)
        self.pick = QPushButton('Tap a reach for its rating curve')
        self.note = QLabel('Run "Terrain to HAND" in the Processing toolbox, then choose its layers here.'); self.note.setWordWrap(True)
        self.chart = Chart()
        start = QPushButton('Terrain to HAND…'); flood = QPushButton('Save this flood as a depth raster…')
        self.add(start, form, QLabel('Water level above the stream'), self.slider, row, self.pick, self.note, self.chart, flood)
        self.chart.clear('Rating curve')
        self.tap = Tap(iface, self.pick); self.tap.tapped.connect(self.choose)
        self.timer = QTimer(self); self.timer.setInterval(120); self.timer.timeout.connect(self.rise)
        self.wait = QTimer(self); self.wait.setSingleShot(True); self.wait.setInterval(40); self.wait.timeout.connect(self.paint)
        self.slider.valueChanged.connect(lambda v: self.stage.setValue(self._stage(v)))
        self.stage.valueChanged.connect(self.moved); self.play.toggled.connect(self.run)
        self.hand.layerChanged.connect(self.changed); self.catches.layerChanged.connect(lambda _: setattr(self, 'catch', None))
        self.table.fileChanged.connect(self.load)
        start.clicked.connect(lambda: self.open('terrain', {})); flood.clicked.connect(self.save)
        self.guess()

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
        self.open('flood', {k: v for k, v in dict(HAND=h, CATCH=c, FROM=0, VALUE=self.stage.value(), RATING=self.table.filePath() or None).items() if v is not None})

    def closeEvent(self, e):
        self.timer.stop(); self.iface.mapCanvas().unsetMapTool(self.tap); super().closeEvent(e)


class Plugin(BasePlugin):
    key, title, folder, tools, panel = 'hand', 'HAND Flood Modeler', os.path.dirname(__file__), tools.ALL, HandPanel
