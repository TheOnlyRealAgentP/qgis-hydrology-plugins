import os
from pathlib import Path
def run(iface, processing, root, out, say, grab):
    import importlib
    iface.mainWindow().resize(1600, 960)
    from qgis.core import QgsColorRampShader, QgsProject, QgsSingleBandPseudoColorRenderer
    from qgis.gui import QgsSingleBandPseudoColorRendererWidget
    table = lambda r: [(round(i.value, 6), i.color.name(), i.label) for i in r.shader().rasterShaderFunction().colorRampItemList()]
    for name in os.environ.get('HYDRO_MAPS', 'flood').split(','):
        importlib.import_module('maps.' + name).make(say, out); say('made', name)
        for l in QgsProject.instance().mapLayers().values():       # opening the properties must not change the map
            if isinstance(getattr(l, 'renderer', lambda: None)(), QgsSingleBandPseudoColorRenderer):
                w = QgsSingleBandPseudoColorRendererWidget(l, l.extent()); same = table(w.renderer()) == table(l.renderer()); say('style kept' if same else 'STYLE CHANGED BY ITS EDITOR', l.name(), '' if same else (table(l.renderer())[:3], table(w.renderer())[:3]))
