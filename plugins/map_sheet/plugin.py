"""The panel that fills in a sheet and opens it in the layout designer."""
import os

from qgis.core import QgsProject, QgsSettings
from qgis.PyQt.QtCore import QDate
from qgis.PyQt.QtWidgets import QCheckBox, QComboBox, QFormLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton

from .hydro.panel import BasePlugin, Panel
from .sheet import FEET_SCALES, PAPER, SCALES, STYLES, Builder, Sheet

KEPT = 'map_sheet/'                                     # remembered between sheets: who made it and on what paper


class SheetPanel(Panel):
    def __init__(self, iface):
        super().__init__(iface)
        form = QFormLayout(); form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows); s = QgsSettings()
        self.title, self.subtitle, self.project = QLineEdit(), QLineEdit(), QLineEdit(QgsProject.instance().title())
        self.author, self.number, self.status = QLineEdit(s.value(KEPT + 'author', '')), QLineEdit('1'), QComboBox()
        self.status.setEditable(True); self.status.addItems(['Draft', 'For information only', 'For review', 'Preliminary'])
        self.paper = QComboBox(); self.paper.addItems(PAPER); self.paper.setCurrentText(s.value(KEPT + 'paper', 'ANSI B (17 × 11 in)'))
        self.style = QComboBox(); self.style.addItems(STYLES); self.style.setCurrentText(s.value(KEPT + 'style', 'Classic')); self.about = QLabel(); self.about.setWordWrap(True)
        self.style.currentTextChanged.connect(lambda n: self.about.setText(STYLES[n].about)); self.about.setText(STYLES[self.style.currentText()].about)
        self.feet = QComboBox(); self.feet.addItems(['Feet and miles', 'Meters and kilometers']); self.feet.setCurrentIndex(int(s.value(KEPT + 'metric', 0)))
        self.scale, self.vertical = QComboBox(), QLineEdit(); self.vertical.setPlaceholderText('for example NAVD 88, in feet')
        self.notes, self.sources = QPlainTextEdit(), QPlainTextEdit()
        for box, hint in ((self.notes, 'One note on each line'), (self.sources, 'Where the data came from')):
            box.setPlaceholderText(hint); box.setMaximumHeight(84)
        self.seal = QCheckBox('Leave a space for a seal and signature'); self.seal.setChecked(True)
        for text, w in (('Title', self.title), ('Place', self.subtitle), ('Project', self.project), ('Prepared by', self.author), ('Sheet', self.number), ('Status', self.status), ('Style', self.style), ('', self.about), ('Paper', self.paper),
                        ('Units', self.feet), ('Scale', self.scale), ('Vertical datum', self.vertical), ('Notes', self.notes), ('Sources', self.sources)):
            form.addRow(text, w)
        make = QPushButton('Make the sheet'); make.setMinimumHeight(40); make.clicked.connect(lambda: self.make())
        self.note = QLabel('The sheet shows what is on the map now. Zoom to the area first.'); self.note.setWordWrap(True)
        self.add(form, self.seal, self.note, make); self.box.addStretch(1); self.only(True, self.subtitle, self.project, self.number, self.status, self.scale, self.vertical, self.notes, self.sources, self.seal); self.feet.currentIndexChanged.connect(self.scales); self.scales()

    def scales(self):
        self.scale.clear(); self.scale.addItem('Fit the view', 0)
        for v in SCALES if self.feet.currentIndex() else FEET_SCALES:
            if 100 <= v <= 5e6:
                self.scale.addItem(f'1:{v:,.0f}' + ('' if self.feet.currentIndex() else f'  (1 in = {v / 12:,.0f} ft)'), v)

    def make(self, show=True):
        prj = QgsProject.instance(); layers = prj.layerTreeRoot().checkedLayers()
        if not layers:
            self.note.setText('Turn on at least one layer first.'); return None
        s = QgsSettings(); s.setValue(KEPT + 'author', self.author.text()); s.setValue(KEPT + 'paper', self.paper.currentText()); s.setValue(KEPT + 'metric', self.feet.currentIndex()); s.setValue(KEPT + 'style', self.style.currentText())
        lines = lambda box: [t.strip() for t in box.toPlainText().splitlines() if t.strip()]                     # noqa: E731
        title = self.title.text().strip() or prj.title() or 'Map'; day = QDate.currentDate(); sources = lines(self.sources)
        for layer in layers:                                                                                    # credit the data even when nobody typed it
            for right in layer.metadata().rights() or ([layer.serverProperties().attribution()] if layer.serverProperties().attribution() else []):
                if right and not any(right in t for t in sources):
                    sources.append(f'{layer.name()}: {right}')
        name, k = f'{self.number.text()} {title}', 2; manager = prj.layoutManager()
        while manager.layoutByName(name):
            name = f'{self.number.text()} {title} ({k})'; k += 1
        sheet = Sheet(title=title, subtitle=self.subtitle.text(), project=self.project.text(), author=self.author.text(), date=day.toString('d MMMM yyyy'), number=self.number.text(), status=self.status.currentText(),
                      notes=lines(self.notes), sources=sources, revisions=[('0', day.toString('d MMM yyyy'), 'First issue')], vertical=self.vertical.text(), seal=self.seal.isChecked())
        b = Builder(prj, sheet, self.iface.mapCanvas().extent(), name, self.paper.currentText(), self.scale.currentData() or None, feet=self.feet.currentIndex() == 0, style=self.style.currentText())
        manager.addLayout(b.layout)
        self.note.setText('Made “' + name + '”. ' + ('The side panel is too full: use fewer notes or layers, or larger paper.' if b.spare < 0 else 'Change anything you like, then export it as a PDF.'))
        if show:
            self.iface.openLayoutDesigner(b.layout)
        return b


class Plugin(BasePlugin):
    key, title, folder, panel = 'mapsheet', 'Engineering Map Sheet', os.path.dirname(__file__), SheetPanel
