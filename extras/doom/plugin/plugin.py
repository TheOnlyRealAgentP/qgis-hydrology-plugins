# SPDX-License-Identifier: GPL-2.0-or-later
"""The Doom panel: the game on one side, the level it takes place in on the map."""
import time
from pathlib import Path

from qgis.core import Qgis, QgsApplication
from qgis.PyQt.QtCore import QElapsedTimer, Qt, QTimer
from qgis.PyQt.QtGui import QAction, QIcon
from qgis.PyQt.QtWidgets import QCheckBox, QComboBox, QDockWidget, QFileDialog, QHBoxLayout, QLabel, QMenu, QPushButton, QVBoxLayout, QWidget

from . import engine as E
from . import level as lv
from .level_map import LevelMap
from .screen import Screen

HERE = Path(__file__).resolve().parent
SKILLS = ['Very easy', 'Easy', 'Medium', 'Hard', 'Nightmare']
ABOUT = ('<p><b>qDoom</b>: the 1993 game engine inside QGIS, with the level as a map.</p><p>Levels, pictures and monsters: <a href="https://freedoom.github.io">Freedoom</a> 0.13.0, © its contributors, BSD license. Engine: Doom source code © 1993-1996 id Software, Chocolate Doom © Simon Howard and others, '
         '<a href="https://github.com/ozkl/doomgeneric">doomgeneric</a>, GNU GPL 2 or later.</p><p>Not made or approved by id Software, the Freedoom project or QGIS. Doom is a trademark of id Software LLC.</p><p>Move: left thumb. Turn: drag on the right half. Or arrow keys, Ctrl to fire, Space to open, Tab for the map, Esc for the menu.</p>')


def folder(): p = Path(QgsApplication.qgisSettingsDirPath()) / 'doom'; p.mkdir(parents=True, exist_ok=True); return p


class DoomPanel(QWidget):
    def __init__(self, iface):
        super().__init__(); self.iface, self.engine, self.wad, self.map, self.owed, self.shown = iface, None, None, None, 0.0, 0; self.maps = {}
        self.levels, self.skill, self.play, self.more = QComboBox(), QComboBox(), QPushButton('Play'), QPushButton('More'); self.skill.addItems(SKILLS); self.skill.setCurrentIndex(2)
        self.levels.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon); self.levels.setMinimumContentsLength(5); self.skill.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon); self.skill.setMinimumContentsLength(4)     # room for the map on a small screen
        menu = QMenu(self); self.more.setMenu(menu)
        for n in range(1, 5): menu.addAction(f'Watch recorded game {n}', lambda n=n: self.demo(f'demo{n}'))
        menu.addSeparator(); menu.addAction('Open another WAD file…', self.other); menu.addAction('Back to Freedoom', lambda: self.open(E.WAD)); menu.addSeparator(); menu.addAction('About', self.about)
        self.on_map, self.follow = QCheckBox('Show on the map'), QCheckBox('Follow the player'); self.on_map.setChecked(True); self.screen, self.note = Screen(), QLabel(); self.note.setWordWrap(True)
        top, low, box = QHBoxLayout(), QHBoxLayout(), QVBoxLayout(self); top.addWidget(self.levels, 3)
        top.addWidget(self.skill, 2); top.addWidget(self.play); top.addWidget(self.more)
        low.addWidget(self.on_map); low.addWidget(self.follow); low.addStretch(1); box.addLayout(top); box.addWidget(self.screen, 1); box.addWidget(self.note); box.addLayout(low); box.setContentsMargins(4, 4, 4, 4)
        self.clock, self.timer = QElapsedTimer(), QTimer(self); self.timer.setTimerType(Qt.TimerType.PreciseTimer); self.timer.setInterval(1000 // E.STEPS); self.timer.timeout.connect(self.tick)
        self.play.clicked.connect(self.toggle); self.screen.pressed.connect(self.toggle); self.on_map.toggled.connect(self.map_wanted); self.open(E.WAD)

    # --- the game file ----------------------------------------------------------------------------------------
    def open(self, path):
        self.stop(); self.levels.clear()
        try: self.wad = lv.Wad(path)
        except (OSError, ValueError) as e: self.wad = None; self.screen.text = f'{Path(path).name}: {e}'; self.screen.update(); return
        self.path = Path(path); self.map, self.maps = None, {}
        for name in self.wad.levels: self.levels.addItem(f'{name}  {self.wad.titles.get(name, "")}'.strip(), name)
        self.screen.text = 'Choose a level and press Play'; self.screen.update()

    def other(self):
        self.pause(); path, _ = QFileDialog.getOpenFileName(self, 'Open a WAD file', '', 'Doom game files (*.wad *.WAD)')
        if path: self.open(path)

    def about(self):
        from qgis.PyQt.QtWidgets import QMessageBox
        self.pause(); box = QMessageBox(QMessageBox.Icon.NoIcon, 'qDoom', ABOUT, QMessageBox.StandardButton.Ok, self); box.setTextFormat(Qt.TextFormat.RichText); box.open()

    # --- playing ----------------------------------------------------------------------------------------------
    def ready(self):
        if self.engine and self.engine.running: return True
        if not self.wad: return False
        try: self.engine = E.Engine(folder(), self.path)
        except OSError as e: self.engine = None; self.screen.text = str(e); self.screen.update(); return False
        self.screen.engine = self.engine; return True

    def start(self, name=None):
        """Start a level from the beginning."""
        name = name or self.levels.currentData()
        if name is None or not self.ready(): return
        episode, number = (int(name[1]), int(name[3])) if name[0] == 'E' else (1, int(name[3:]))
        self.engine.play(episode, number, self.skill.currentIndex()); self.playing = None; self.resume()

    def demo(self, name):
        if self.ready(): self.engine.demo(name); self.playing = None; self.resume()

    def toggle(self):
        if self.timer.isActive(): self.pause()
        elif self.engine and self.engine.running and self.playing == self.levels.currentData(): self.resume()
        else: self.start()

    playing = None

    def resume(self): self.screen.text = ''; self.play.setText('Pause'); self.owed = 0.0; self.clock.start(); self.timer.start(); self.screen.setFocus(); self.screen.update()

    def pause(self, text='Paused. Tap to go on.'):
        if self.timer.isActive(): self.timer.stop(); self.screen.release(); self.screen.text = text; self.play.setText('Play'); self.screen.update()

    def stop(self):
        self.pause('')
        if self.engine: self.engine.close()
        self.engine = self.screen.engine = self.playing = None

    def tick(self):
        self.owed = min(4.0, self.owed + self.clock.restart() * E.STEPS / 1000)              # a slow moment slows the game down, it doesn't jump
        while self.owed >= 1:
            self.owed -= 1
            if not self.engine.step(self.screen.take_turn()): return self.ended()
            info = self.engine.player(); self.screen.menu = bool(info.menu)
            if info.in_level:
                name = self.name(info)
                if name != self.playing: self.enter(name)
                if self.map: self.map.step(info)
        info = self.engine.info; self.screen.update()
        if info.in_level and time.monotonic() - self.shown > 0.3: self.report(info)

    def name(self, info): return next((n for n in (f'E{info.episode}M{info.map}', f'MAP{info.map:02d}') if n in self.wad.levels), None)

    def enter(self, name):
        """The game went to another level: by itself, from its menu, or because of us."""
        self.playing = name; i = self.levels.findData(name)
        if i >= 0: self.levels.setCurrentIndex(i)
        self.map_wanted(self.on_map.isChecked())

    def map_wanted(self, on):
        self.maps = {n: m for n, m in self.maps.items() if m.alive()}      # the user may have closed the project
        if not on or not self.playing or not self.wad: self.map = None; return
        for name, m in self.maps.items():                                  # one level at a time
            if m.alive(): m.group.setItemVisibilityChecked(name == self.playing)
        old = self.maps.get(self.playing)
        if old and old.alive():
            if self.map is not old: old.zoom()
            self.map = old; old.restart(); return
        try: self.map = self.maps[self.playing] = LevelMap(self.iface, self.wad, self.playing, folder() / f'{self.path.stem}-{len(self.wad.data)}')
        except Exception as e: self.map = None; self.iface.messageBar().pushMessage('qDoom', f'The level could not be put on the map: {e}', Qgis.MessageLevel.Warning)

    def report(self, info):
        self.shown = time.monotonic(); s = info.tics // E.STEPS; gun = E.WEAPONS[info.weapon] if 0 <= info.weapon < len(E.WEAPONS) else ''
        self.note.setText(f'<b>{"Recorded game. " if info.demo else ""}{self.playing or ""}</b> {s // 60}:{s % 60:02d} · health {info.health}% · {gun}{"" if info.ammo < 0 else f" {info.ammo}"} · defeated {info.kills} of {info.total_kills} · E {info.x / lv.M:.1f} m, N {info.y / lv.M:.1f} m, floor {info.z / lv.M:.1f} m')
        if self.map and not self.map.show(info, self.engine.things(), self.follow.isChecked()): self.map = None; self.on_map.setChecked(False)

    def ended(self):
        text = self.engine.message; self.stop(); self.screen.text = 'The game ended. Tap to play again.' if not text or text.startswith('the game ended') else text; self.screen.update()

    def hideEvent(self, e): self.pause(); super().hideEvent(e)


class Plugin:
    def __init__(self, iface): self.iface, self.dock = iface, None

    def initGui(self):
        self.action = QAction(QIcon(str(HERE / 'icon.svg')), 'qDoom', self.iface.mainWindow()); self.action.setCheckable(True); self.action.toggled.connect(self.show); self.iface.addToolBarIcon(self.action); self.iface.addPluginToMenu('qDoom', self.action)
        QgsApplication.instance().applicationStateChanged.connect(self.state)

    def show(self, on):
        if on and not self.dock:
            self.panel = DoomPanel(self.iface); self.dock = QDockWidget('qDoom', self.iface.mainWindow()); self.dock.setObjectName('qDoomPanel'); self.dock.setWidget(self.panel); self.iface.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.dock)
            self.dock.visibilityChanged.connect(lambda _: self.action.setChecked(not self.dock.isHidden()))
        if self.dock: self.dock.setVisible(on)

    def state(self, state):
        if self.dock and state != Qt.ApplicationState.ApplicationActive: self.panel.pause()

    def unload(self):
        QgsApplication.instance().applicationStateChanged.disconnect(self.state)
        if self.dock: self.panel.stop(); self.iface.removeDockWidget(self.dock); self.dock.deleteLater()
        self.iface.removePluginMenu('qDoom', self.action); self.iface.removeToolBarIcon(self.action); self.action.deleteLater()
