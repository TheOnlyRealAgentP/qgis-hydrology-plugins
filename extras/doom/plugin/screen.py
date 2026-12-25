# SPDX-License-Identifier: GPL-2.0-or-later
"""The game's picture as a widget, with its keyboard, and controls for thumbs drawn over it."""
import math

from qgis.PyQt import sip
from qgis.PyQt.QtCore import QEvent, QPointF, QRectF, Qt, pyqtSignal
from qgis.PyQt.QtGui import QColor, QFont, QImage, QPainter, QPen
from qgis.PyQt.QtWidgets import QSizePolicy, QWidget

from . import engine as E

K = Qt.Key
KEYS = {K.Key_Up: E.UP, K.Key_Down: E.DOWN, K.Key_Left: E.LEFT, K.Key_Right: E.RIGHT, K.Key_W: E.UP, K.Key_S: E.DOWN, K.Key_A: E.STRAFE_L, K.Key_D: E.STRAFE_R, K.Key_Comma: E.STRAFE_L, K.Key_Period: E.STRAFE_R,
        K.Key_Control: E.FIRE, K.Key_Space: E.USE, K.Key_E: E.USE, K.Key_Shift: E.RUN, K.Key_Escape: E.ESC, K.Key_Return: E.ENTER, K.Key_Enter: E.ENTER, K.Key_Tab: E.TAB, K.Key_Backspace: E.BACKSPACE,
        K.Key_BracketLeft: E.PREVIOUS, K.Key_BracketRight: E.NEXT, K.Key_Q: E.PREVIOUS}
TOUCHES = (QEvent.Type.TouchBegin, QEvent.Type.TouchUpdate, QEvent.Type.TouchEnd, QEvent.Type.TouchCancel)


class Screen(QWidget):
    pressed = pyqtSignal()                                                 # somebody wants to play

    def __init__(self, parent=None):
        super().__init__(parent)
        self.engine, self.text, self.turn, self.menu = None, 'Choose a level and press Play', 0.0, False
        self.held, self.fingers, self.touch, self.mouse = {}, {}, False, None
        self.setMinimumSize(200, 125); self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus); self.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents); self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent)

    # --- picture ----------------------------------------------------------------------------------------------
    def frame(self):
        """The picture in the widget, 4:3 as on the screens the game was made for."""
        w, h = self.width(), self.height(); k = min(w / 4, h / 3); return QRectF((w - 4 * k) / 2, (h - 3 * k) / 2, 4 * k, 3 * k)

    def image(self):
        """A copy of what the game shows now."""
        at = self.engine.picture() if self.engine and self.engine.lib else None
        if not at: return QImage()
        w, h = self.engine.size; return QImage(sip.voidptr(at, w * h * 4), w, h, w * 4, QImage.Format.Format_RGB32).copy()

    def paintEvent(self, _):
        p = QPainter(self); p.fillRect(self.rect(), QColor('black')); at = self.engine.picture() if self.engine and self.engine.lib else None
        if at:
            w, h = self.engine.size; p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform); p.drawImage(self.frame(), QImage(sip.voidptr(at, w * h * 4), w, h, w * 4, QImage.Format.Format_RGB32))
        if self.text:
            if at: p.fillRect(self.rect(), QColor(0, 0, 0, 150))
            p.setPen(QColor('white')); f = QFont(self.font()); f.setPointSizeF(f.pointSizeF() * 1.3); p.setFont(f); p.drawText(self.rect().adjusted(20, 0, -20, 0), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self.text)
        elif self.touch:
            self._controls(p)

    # --- thumbs -----------------------------------------------------------------------------------------------
    def buttons(self):
        """name: (center, radius, key). In the game's menus the same places are for choosing."""
        r, floor = self._room(); right, low = self.width() - r * 1.5, floor - r * 1.5
        b = {'fire': (QPointF(right - r * 0.2, low - r * 0.2), r * 1.3, E.ENTER if self.menu else E.FIRE), 'use': (QPointF(right - r * 2.9, low), r, E.ESC if self.menu else E.USE)}
        if not self.menu: b |= {'next': (QPointF(right, low - r * 2.7), r * 0.85, E.NEXT), 'map': (QPointF(right - r * 2.0, r * 1.2), r * 0.75, E.TAB)}
        return b | {'menu': (QPointF(right, r * 1.2), r * 0.75, E.ESC)}

    NAMES = {'fire': ('FIRE', 'OK'), 'use': ('OPEN', 'BACK'), 'next': ('GUN', ''), 'map': ('MAP', ''), 'menu': ('MENU', 'CLOSE')}

    def _room(self):
        """Radius of a button, and the lowest place for one: under the picture if there is room, else above the game's status bar."""
        r = max(24.0, min(self.width(), self.height()) * 0.085); f = self.frame(); under = self.height() - f.bottom(); return r, self.height() if under > r * 5 else f.bottom() - f.height() * 0.16

    def stick(self): r, floor = self._room(); return QPointF(r * 2.4, floor - r * 2.3), r * 1.9

    def _controls(self, p):
        p.setRenderHint(QPainter.RenderHint.Antialiasing); white, glass = QColor(255, 255, 255, 170), QColor(255, 255, 255, 45); c, r = self.stick()
        p.setPen(QPen(white, 2)); p.setBrush(glass); p.drawEllipse(c, r, r); knob = next((f['at'] - f['from'] for f in self.fingers.values() if f['role'] == 'stick'), QPointF()); n = math.hypot(knob.x(), knob.y())
        knob = knob * min(1.0, r * 0.7 / n) if n else knob; p.setBrush(QColor(255, 255, 255, 120)); p.drawEllipse(c + knob, r * 0.4, r * 0.4); f = QFont(self.font()); f.setBold(True)
        for name, (c, r, _) in self.buttons().items():
            down = any(g['role'] == name for g in self.fingers.values()); p.setPen(QPen(white, 2)); p.setBrush(QColor(224, 49, 49, 150 if down else 80) if name == 'fire' else QColor(255, 255, 255, 130) if down else glass); p.drawEllipse(c, r, r)
            f.setPixelSize(max(9, int(r * 0.46))); p.setFont(f); p.setPen(QColor('white')); p.drawText(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), Qt.AlignmentFlag.AlignCenter, self.NAMES[name][self.menu])

    def event(self, e):
        if e.type() == QEvent.Type.ShortcutOverride: e.accept(); return True         # letters are for the game while it has the focus, not for QGIS
        if e.type() not in TOUCHES: return super().event(e)
        e.accept()
        if not self.touch: self.touch = True; self.update()
        if e.type() == QEvent.Type.TouchBegin and (self.text or not self.engine): self.setFocus(); self.pressed.emit(); return True
        if e.type() == QEvent.Type.TouchCancel: self.release(); return True
        for q in e.points():
            n, at, state = q.id(), q.position(), q.state()
            if state == state.Pressed: self._down(n, at)
            elif state == state.Released: self._up(n)
            elif n in self.fingers: self._move(self.fingers[n], at)
        if e.type() == QEvent.Type.TouchEnd: self.release()
        self.update(); return True

    def _down(self, n, at):
        role = min(((math.hypot(at.x() - c.x(), at.y() - c.y()) / r, name) for name, (c, r, _) in self.buttons().items()))
        role = role[1] if role[0] < 1.15 else 'stick' if at.x() < self.width() * 0.42 else 'look'; f = self.fingers[n] = {'role': role, 'from': at, 'at': at, 'key': None}; self.setFocus()
        if role not in ('stick', 'look'): f['key'] = self.buttons()[role][2]; self.key(True, f['key'])

    def _move(self, f, at):
        if f['role'] == 'look' and not self.menu: self.turn += (at.x() - f['at'].x()) * 900 / max(300, self.width())
        f['at'] = at
        if f['role'] == 'stick': self._steer(f)

    def _steer(self, f):
        d, r = f['at'] - f['from'], self.stick()[1]; x, y = d.x() / r, d.y() / r; far = math.hypot(x, y) > 0.75; sides = (E.LEFT, E.RIGHT) if self.menu else (E.STRAFE_L, E.STRAFE_R)
        want = {k for k, on in ((E.UP, y < -0.25), (E.DOWN, y > 0.25), (sides[0], x < -0.35), (sides[1], x > 0.35), (E.RUN, far and not self.menu)) if on}; had = f['key'] or set()
        for k in had - want: self.key(False, k)
        for k in want - had: self.key(True, k)
        f['key'] = want

    def _up(self, n):
        f = self.fingers.pop(n, None)
        if f and f['key']:
            for k in (f['key'] if isinstance(f['key'], set) else {f['key']}): self.key(False, k)

    # --- keys and mouse ---------------------------------------------------------------------------------------
    def key(self, down, key):
        """The same key can be held twice, by a thumb and on the keyboard."""
        n = max(0, self.held.get(key, 0) + (1 if down else -1)); before = self.held.get(key, 0); self.held[key] = n
        if self.engine and bool(before) != bool(n): self.engine.key(n > 0, key)

    def release(self):
        for k, n in self.held.items():
            if n and self.engine: self.engine.key(False, k)
        self.held.clear(); self.fingers.clear(); self.mouse = None; self.turn = 0.0; self.update()

    def _code(self, e):
        k = e.key(); t = e.text().lower()
        if self.menu and k == K.Key_Space: return ord(' ')
        if not self.menu and k in KEYS: return KEYS[k]
        return ord(t) if len(t) == 1 and 32 < ord(t) < 127 else KEYS.get(k)

    def keyPressEvent(self, e):
        if self.touch: self.touch = False; self.update()                   # somebody has a keyboard
        code = self._code(e)
        if code is None: return super().keyPressEvent(e)
        if self.text and code in (E.ENTER, E.USE): self.pressed.emit()
        elif not e.isAutoRepeat(): e.accept(); self.key(True, code)

    def keyReleaseEvent(self, e):
        code = self._code(e)
        if code is None: return super().keyReleaseEvent(e)
        if not e.isAutoRepeat(): self.key(False, code)

    def mousePressEvent(self, e):
        self.setFocus()
        if self.text or not self.engine: self.pressed.emit()
        elif e.button() == Qt.MouseButton.LeftButton: self.mouse = e.position(); self.key(True, E.FIRE)

    def mouseMoveEvent(self, e):
        if self.mouse is not None: self.turn += (e.position().x() - self.mouse.x()) * 900 / max(300, self.width()); self.mouse = e.position()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.mouse is not None: self.mouse = None; self.key(False, E.FIRE)

    def focusNextPrevChild(self, _): return False                          # Tab is the map

    def focusOutEvent(self, e): self.release(); super().focusOutEvent(e)

    def take_turn(self): t = int(self.turn); self.turn -= t; return t
