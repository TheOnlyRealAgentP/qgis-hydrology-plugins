"""The parts every Processing tool in these plugins shares."""
import csv
import os

from qgis.core import (Qgis, QgsProcessingAlgorithm, QgsProcessingException, QgsProcessingParameterDefinition, QgsProcessingParameterNumber,
                       QgsProcessingProvider)
from qgis.PyQt.QtGui import QIcon

from . import raster


class Tool(QgsProcessingAlgorithm):
    """A tool described by class attributes: key, title, group, help, icon, and inputs()."""
    key = title = group_name = help = ''
    folder = ''

    def name(self): return self.key
    def displayName(self): return self.title
    def group(self): return self.group_name
    def groupId(self): return self.group_name.lower().replace(' ', '_')
    def shortHelpString(self): return self.help
    def createInstance(self): return type(self)()
    def icon(self): return QIcon(os.path.join(self.folder, 'icon.svg'))

    def initAlgorithm(self, config=None):
        for p in self.inputs():
            self.addParameter(p)

    def raster(self, p, name, context, **kw):
        layer = self.parameterAsRasterLayer(p, name, context)
        if not layer:
            return None
        try:
            return raster.read(layer.source(), **kw)
        except RuntimeError as e:
            raise QgsProcessingException(f'{layer.name()} could not be read as a file: {e}')


def number(name, text, default, low=None, high=None, whole=False, optional=False, advanced=False):
    kind = Qgis.ProcessingNumberParameterType.Integer if whole else Qgis.ProcessingNumberParameterType.Double
    p = QgsProcessingParameterNumber(name, text, kind, default, optional)
    if low is not None:
        p.setMinimum(low)
    if high is not None:
        p.setMaximum(high)
    if advanced:
        p.setFlags(p.flags() | Qgis.ProcessingParameterFlag.Advanced)
    return p


def advanced(p):
    p.setFlags(p.flags() | Qgis.ProcessingParameterFlag.Advanced)
    return p


class Provider(QgsProcessingProvider):
    def __init__(self, key, title, folder, tools):
        super().__init__()
        self._key, self._title, self._folder, self._tools = key, title, folder, tools

    def id(self): return self._key
    def name(self): return self._title
    def icon(self): return QIcon(os.path.join(self._folder, 'icon.svg'))

    def loadAlgorithms(self):
        for t in self._tools:
            t.folder = self._folder
            self.addAlgorithm(t())


def read_flows(path):
    """{id: flow in m3/s} from a CSV with an id column and a discharge column, as FIMserv writes them."""
    try:
        with open(path, newline='', encoding='utf-8-sig') as f:
            rows = csv.reader(f)
            head = [h.strip().lower() for h in next(rows, [])]
            if len(head) < 2:
                raise ValueError('The file of flows needs two columns: feature_id and discharge.')
            ids = next((i for i, h in enumerate(head) if h in ('feature_id', 'hydroid', 'reach_id', 'comid', 'id')), 0)
            q = next((i for i, h in enumerate(head) if h.startswith(('discharge', 'flow', 'streamflow', 'q')) and i != ids), 1 if ids == 0 else 0)
            scale = 0.028316846592 if 'cfs' in head[q] or 'ft3' in head[q] or 'ft³' in head[q] else 1.0; out = {}
            for k, r in enumerate(rows, 2):
                if len(r) > max(ids, q) and r[ids].strip() and r[q].strip():
                    try:
                        i, v = int(float(r[ids])), float(r[q]) * scale
                    except (ValueError, OverflowError):
                        raise ValueError(f'Line {k} of the file of flows is not two numbers: "{r[ids]}", "{r[q]}".')
                    if v == v and v >= 0:                              # missing values are written as NaN or a negative number
                        out[i] = v
    except UnicodeDecodeError:
        raise ValueError('The file of flows is not a CSV text file.')
    if not out:
        raise ValueError('The file of flows has no flows in it.')
    return out
