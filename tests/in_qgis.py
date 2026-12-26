"""Runs inside QGIS (qgis --code): loads the plugins, runs every tool on real data and exercises the panels."""
import os, sys, traceback
from pathlib import Path
from qgis.core import QgsApplication, QgsProject, QgsRasterLayer, QgsVectorLayer
from qgis.PyQt.QtCore import QTimer
from qgis.utils import iface

ROOT = Path(os.environ['HYDRO_ROOT']); OUT = Path(os.environ['HYDRO_OUT']); OUT.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(ROOT))
log = open(OUT / 'log.txt', 'w', buffering=1)
import faulthandler; faulthandler.enable(open(OUT / "crash.txt", "w")); faulthandler.dump_traceback_later(int(os.environ.get("HYDRO_STUCK") or 45), repeat=True, file=open(OUT / "stuck.txt", "w"))


def say(*a): print(*a, file=log)


def grab(name): iface.mainWindow().grab().save(str(OUT / f'{name}.png')); say('picture', name)


def main():
    import importlib, processing
    hidden = []                                          # errors in slots don't reach the test: QGIS shows them in a window, which would wait forever

    def caught(kind, error, trace, *_):
        hidden.append(''.join(traceback.format_exception(kind, error, trace))); say('ERROR IN A SLOT', hidden[-1])
    sys.excepthook = caught
    QgsProject.instance().setPresetHomePath(str(OUT))                                    # results go here, not to the person's documents
    steps = importlib.import_module('tests.' + os.environ.get('HYDRO_STEPS', 'steps'))
    try:
        steps.run(iface, processing, ROOT, OUT, say, grab)
        say('ALL OK' if not hidden else f'{len(hidden)} ERRORS')
    except Exception:
        say(traceback.format_exc()); grab('failed')
    if not os.environ.get('HYDRO_STAY'):
        QgsProject.instance().setDirty(False); QTimer.singleShot(500, lambda: os._exit(0))


QTimer.singleShot(4000, main)
