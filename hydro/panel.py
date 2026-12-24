"""Shared pieces for the dock panels: a home in the Plugins menu, a toolbar button, and touch-sized controls."""
import os

from qgis.core import QgsApplication
from qgis.gui import QgsDockWidget, QgsMapToolEmitPoint
from qgis.PyQt.QtCore import Qt, pyqtSignal
from qgis.PyQt.QtGui import QAction, QIcon
from qgis.PyQt.QtWidgets import QComboBox, QScrollArea, QVBoxLayout, QWidget

from .algs import Provider

MENU = 'Hydrology'


class BasePlugin:
    """key, title and folder name the plugin; tools are its Processing tools; panel builds its dock panel."""
    key = title = folder = ''
    tools = ()
    panel = None

    def __init__(self, iface):
        self.iface, self.dock, self.provider, self.action = iface, None, None, None

    def initProcessing(self):
        if self.tools:
            self.provider = Provider(self.key, self.title, self.folder, self.tools)
            QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()
        if self.panel:
            self.action = QAction(QIcon(os.path.join(self.folder, 'icon.svg')), self.title, self.iface.mainWindow())
            self.action.setCheckable(True); self.action.triggered.connect(self.show)
            self.iface.addPluginToMenu(MENU, self.action); self.iface.addToolBarIcon(self.action)

    def show(self, on=True):
        if not self.dock:
            inside = self.panel(self.iface)
            self.dock = QgsDockWidget(self.title, self.iface.mainWindow()); self.dock.setObjectName(self.key + 'Dock')
            area = QScrollArea(); area.setWidgetResizable(True); area.setWidget(inside); inside.fit(); area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff); self.dock.setWidget(area)
            self.dock.visibilityChanged.connect(self.action.setChecked)
            self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
        self.dock.setUserVisible(on) if on else self.dock.hide()

    def unload(self):
        if self.dock:
            self.dock.widget().widget().close(); self.iface.removeDockWidget(self.dock); self.dock.deleteLater()
        if self.action:
            self.iface.removePluginMenu(MENU, self.action); self.iface.removeToolBarIcon(self.action)
        if self.provider:
            QgsApplication.processingRegistry().removeProvider(self.provider)


class Panel(QWidget):
    def __init__(self, iface):
        super().__init__()
        self.iface = iface; self.box = QVBoxLayout(self); self.box.setSpacing(8)

    def showEvent(self, e):
        super().showEvent(e); area = self.parentWidget().parentWidget()              # sizes are only right once it is on screen
        area.setMinimumWidth(self.minimumSizeHint().width() + area.verticalScrollBar().sizeHint().width() + 2 * area.frameWidth())

    def add(self, *widgets):
        for w in widgets:
            self.box.addLayout(w) if not isinstance(w, QWidget) else self.box.addWidget(w)
        return widgets[-1]

    def fit(self):
        """Long layer names must not push the panel wider than its dock."""
        for box in self.findChildren(QComboBox):
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon); box.setMinimumContentsLength(8)


class Tap(QgsMapToolEmitPoint):
    """Tap the map once and get the point; the tool the person had before comes back when it's switched off."""
    tapped = pyqtSignal(object)

    def __init__(self, iface, button):
        super().__init__(iface.mapCanvas())
        self.iface, self.button = iface, button
        button.setCheckable(True)
        button.toggled.connect(lambda on: iface.mapCanvas().setMapTool(self) if on else iface.mapCanvas().unsetMapTool(self))
        self.deactivated.connect(lambda: button.setChecked(False)); self.canvasClicked.connect(lambda p, _: self.tapped.emit(p))
