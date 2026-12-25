# SPDX-License-Identifier: GPL-2.0-or-later
"""The Doom engine as a library: start it, give it one step at a time, look at the picture and at where everything is."""
import _ctypes
import ctypes as C
import platform
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
WAD = HERE / 'freedoom1.wad'
RIGHT, LEFT, UP, DOWN, STRAFE_L, STRAFE_R, USE, FIRE, RUN = 0xae, 0xac, 0xad, 0xaf, 0xa0, 0xa1, 0xa2, 0xa3, 0x80 + 0x36
ESC, ENTER, TAB, BACKSPACE, PREVIOUS, NEXT = 27, 13, 9, 0x7f, ord('['), ord(']')
STEPS = 35                                                                 # in a second
WEAPONS = ['Fist', 'Pistol', 'Shotgun', 'Minigun', 'Rocket launcher', 'Polaric energy cannon', 'SKAG 1337', 'Angle grinder', 'Double-barreled shotgun']


class Player(C.Structure):
    _fields_ = [(n, C.c_double) for n in ('x', 'y', 'z', 'angle')] + [(n, C.c_int) for n in 'health armor ammo kills items secrets total_kills total_items total_secrets episode map tics in_level dead weapon menu demo'.split()]


class Thing(C.Structure):
    _fields_ = [(n, C.c_double) for n in ('x', 'y', 'angle')] + [(n, C.c_int) for n in ('type', 'health', 'number', 'monster')]


def library():
    machine = platform.machine().lower()
    if hasattr(sys, 'getandroidapilevel') and sys.maxsize > 2 ** 32: return HERE / 'lib' / 'libdoom-arm64.so'          # qTabGIS is an ARM app, also where the processor is an Intel one that translates it
    if sys.platform == 'linux' and machine in ('x86_64', 'amd64'): return HERE / 'lib' / 'libdoom-x86_64.so'
    raise OSError(f'There is no engine for {sys.platform} on {machine}. Build one with extras/doom/build.sh.')


class Engine:
    """One game at a time: the engine keeps its state in global variables, so a new game file needs a freshly loaded library."""

    def __init__(self, folder, wad=WAD, demo=None):
        self.wad = Path(wad); Path(folder).mkdir(parents=True, exist_ok=True)
        if not self.wad.is_file(): raise OSError(f'{self.wad.name} is missing.')
        L = self.lib = C.CDLL(str(library())); L.doom_picture.restype = C.c_void_p; L.doom_message.restype = C.c_char_p
        L.doom_start.argtypes = [C.c_char_p, C.c_int, C.POINTER(C.c_char_p)]; L.doom_demo.argtypes = [C.c_char_p]
        words = [b'doom', b'-iwad', str(self.wad).encode(), b'-nogui', b'-nosound', *([b'-playdemo', demo.encode()] if demo else [])]
        self.running = bool(L.doom_start(str(folder).encode(), len(words), (C.c_char_p * len(words))(*words))); self.info = Player(); self.many = (Thing * 4096)()
        if not self.running: raise OSError(self.message or 'The game did not start.')
        self.size = L.doom_width(), L.doom_height()

    message = property(lambda self: self.lib.doom_message().decode('latin1').strip() if self.lib else '')

    def step(self, turn=0):
        if self.running: self.running = bool(self.lib.doom_tick(int(turn)))
        return self.running

    def key(self, down, key):
        if self.running: self.lib.doom_key(int(down), key)

    def play(self, episode, number, skill=2):
        """skill: 0 very easy ... 4 the hardest"""
        if self.running: self.lib.doom_warp(skill, episode, number)

    def demo(self, name):
        if self.running: self.lib.doom_demo(name.encode())

    def picture(self): return self.lib.doom_picture() if self.lib else None

    def player(self): self.lib.doom_player(C.byref(self.info)); return self.info

    def things(self): n = self.lib.doom_things(self.many, len(self.many)); return self.many[:n]

    def close(self):
        if self.lib:
            self.lib.doom_close(); handle, self.lib, self.running = self.lib._handle, None, False; _ctypes.dlclose(handle)
