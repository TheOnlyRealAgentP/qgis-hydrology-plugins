"""Shared pieces for the dock panels: a home in the Plugins menu, a toolbar button, and touch-sized controls."""
import os

from qgis.core import QgsApplication, QgsSettings
from qgis.gui import QgsDockWidget, QgsMapToolEmitPoint
from qgis.PyQt.QtCore import QStandardPaths, Qt, QTimer, pyqtSignal
from qgis.PyQt.QtGui import QAction, QIcon
from qgis.PyQt.QtWidgets import QButtonGroup, QComboBox, QDockWidget, QFormLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .algs import Provider
from .net import Trouble

MENU = 'Hydrology'
PRO = 'hydrology/pro'                                # one choice for all the hydrology panels


def words(text):
    q = QLabel(text); q.setWordWrap(True); return q


def big(text):
    b = QPushButton(text); b.setMinimumHeight(44); return b


def place(project, name='Hydrology'):
    """A folder the person can find: beside the project, or in Documents."""
    for top in (project, QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation), os.path.join(QgsApplication.qgisSettingsDirPath(), 'hydrology')):
        if top:
            try:
                folder = os.path.join(top, name); os.makedirs(folder, exist_ok=True); test = os.path.join(folder, '.try')
                with open(test, 'w'):
                    pass
                os.remove(test); return folder
            except OSError:
                pass
    raise Trouble('There is no folder to save in. Save the project first.')


def saved(path):
    """Where a result went, short enough for a panel."""
    folder, name = os.path.split(path); return f'<br>Saved as {name} in the folder {os.path.basename(folder)}.'


def fresh(folder, name, end):
    name = ''.join(c if c.isalnum() or c in ' -_,.' else '_' for c in name.replace(':', '')); path, k = os.path.join(folder, name + end), 2
    while os.path.exists(path):
        path = os.path.join(folder, f'{name} ({k}){end}'); k += 1
    return path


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
            w = self.iface.mainWindow(); self.phone = w.width() < 700 and w.height() > w.width()           # an upright phone has no room beside the map: go below it
            side = Qt.DockWidgetArea.BottomDockWidgetArea if self.phone else Qt.DockWidgetArea.RightDockWidgetArea
            there = [d for d in w.findChildren(QDockWidget) if d is not self.dock and d.isVisible() and not d.isFloating() and w.dockWidgetArea(d) == side]
            self.iface.addDockWidget(side, self.dock)
            if there:                                        # a tab beside the panel that is open there: both keep the full height
                w.tabifyDockWidget(there[-1], self.dock)
            if self.phone:
                QTimer.singleShot(0, lambda: self.dock and w.resizeDocks([self.dock], [w.height() * 45 // 100], Qt.Orientation.Vertical))
        self.dock.setUserVisible(on) if on else self.dock.hide()

    def unload(self):
        if self.dock:
            self.dock.widget().widget().close(); self.iface.removeDockWidget(self.dock); self.dock.deleteLater(); self.dock = None
        if self.action:
            self.iface.removePluginMenu(MENU, self.action); self.iface.removeToolBarIcon(self.action)
        if self.provider:
            QgsApplication.processingRegistry().removeProvider(self.provider)


class Panel(QWidget):
    def __init__(self, iface):
        super().__init__()
        self.iface = iface; self.box = QVBoxLayout(self); self.box.setSpacing(8); self.pro, self._only = None, {True: [], False: []}
        row = QHBoxLayout(); row.setSpacing(0); self._modes = QButtonGroup(self)
        for pro, text, tip in ((False, 'Easy', 'The few choices that matter, with good settings for the rest'), (True, 'Pro', 'Every setting')):
            b = QPushButton(text); b.setCheckable(True); b.setMinimumHeight(36); b.setToolTip(tip); b.setStyleSheet('QPushButton:checked { background: palette(highlight); color: palette(highlighted-text); font-weight: bold; }'); self._modes.addButton(b, int(pro)); row.addWidget(b)
        self._modes.idClicked.connect(lambda i: self.set_mode(bool(i))); self.box.addLayout(row)

    def only(self, pro, *widgets):
        """These are shown in one mode only. A widget in a form takes its label along."""
        for w in widgets:
            form = w.parentWidget().layout() if w.parentWidget() else None; self._only[pro].append(w)
            for f in [form] + (form.findChildren(QFormLayout) if form else []):
                label = f.labelForField(w) if isinstance(f, QFormLayout) else None
                if label:
                    self._only[pro].append(label)

    def set_mode(self, pro, keep=True):
        self.pro = pro; self._modes.button(int(pro)).setChecked(True)
        if keep:
            QgsSettings().setValue(PRO, pro)
        for mode, widgets in self._only.items():
            for w in widgets:
                w.setVisible(mode == pro)
        self.mode_changed()

    def mode_changed(self): pass

    def tell(self, text, trouble=False):
        """The line that says what happened. Needs self.said, a label."""
        self.said.setText(f'<b>{text}</b>' if trouble else text); self.said.setVisible(bool(text))
        if text:
            QTimer.singleShot(50, self._see)

    def _see(self):
        area = self.parentWidget() and self.parentWidget().parentWidget()
        if isinstance(area, QScrollArea) and self.said.isVisible():
            area.ensureWidgetVisible(self.said)

    def showEvent(self, e):
        pro = QgsSettings().value(PRO, False, type=bool)
        if pro != self.pro:
            self.set_mode(pro, keep=False)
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
