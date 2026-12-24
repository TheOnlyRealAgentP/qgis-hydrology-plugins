"""Ready-made looks for the results, so a map reads well as soon as it loads."""
from qgis.core import (QgsColorRampLegendNodeSettings, QgsColorRampShader, QgsGradientColorRamp, QgsGradientStop, QgsProcessingLayerPostProcessorInterface, QgsRasterBandStats, QgsRasterShader,
                       QgsSingleBandPseudoColorRenderer)
from qgis.PyQt.QtGui import QColor

DEPTH = ('#cce3fd', '#84b9f3', '#257de0', '#1757ac', '#0b2f63')        # shallow to deep, one hue
CHANGE = ('#b2432f', '#e9a48f', '#f2f0ec', '#8fb8e6', '#1f5fae')       # lower, the same, higher
_kept = []                                                           # QGIS doesn't keep post-processors alive itself


def ramp(layer, stops, opacity=1.0, cut_below=None, suffix=' m'):
    """stops: [(value, color)], smooth between them. Below cut_below nothing is drawn."""
    low, high = stops[0][0], stops[-1][0]
    # The range and the ramp are stored too: without them QGIS makes up new colors when the layer's properties are opened
    source = QgsGradientColorRamp(QColor(stops[0][1]), QColor(stops[-1][1]), False, [QgsGradientStop((v - low) / (high - low), QColor(c)) for v, c in stops[1:-1]])
    s = QgsColorRampShader(low, high, source, QgsColorRampShader.Type.Interpolated)
    items = [QgsColorRampShader.ColorRampItem(v, QColor(c), f'{v:.3g}{suffix}') for v, c in stops]
    if cut_below is not None:
        items.insert(0, QgsColorRampShader.ColorRampItem(cut_below, QColor(255, 255, 255, 0), ''))
    s.setColorRampItemList(items); s.setClip(False)
    named = QgsColorRampLegendNodeSettings(); named.setUseContinuousLegend(False); s.setLegendSettings(named)     # the legend names every step
    shader = QgsRasterShader(); shader.setRasterShaderFunction(s)
    r = QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, shader)
    r.setClassificationMin(low); r.setClassificationMax(high)
    r.setOpacity(opacity); layer.setRenderer(r); layer.triggerRepaint()


def depth(layer, deepest=None):
    if deepest is None:
        stat = layer.dataProvider().bandStatistics(1, QgsRasterBandStats.Stats.Max | QgsRasterBandStats.Stats.Mean)
        deepest = max(round(min(stat.maximumValue, stat.mean * 3)), 1)
    ramp(layer, [(0.01, DEPTH[0]), (deepest * 0.15, DEPTH[1]), (deepest * 0.4, DEPTH[2]), (deepest * 0.7, DEPTH[3]), (deepest, DEPTH[4])], 0.85)


def height(layer, top=20):
    """HAND: deep blue at the river, sand on the hills."""
    ramp(layer, [(0, '#0e3d7e'), (top * 0.05, '#338ced'), (top * 0.15, '#b6d5f8'), (top * 0.4, '#efe6cf'), (top, '#b98f55')], 0.8)


def change(layer, most=None):
    if most is None:
        s = layer.dataProvider().bandStatistics(1, QgsRasterBandStats.Stats.StdDev)
        most = max(round(s.stdDev * 2, 1), 0.1)
    ramp(layer, list(zip((-most, -most / 2, 0, most / 2, most), CHANGE)), 0.9)


class Look(QgsProcessingLayerPostProcessorInterface):
    def __init__(self, paint):
        super().__init__(); self.paint = paint; _kept.append(self)

    def postProcessLayer(self, layer, context, feedback):
        self.paint(layer)


def after(context, path, paint):
    if context.willLoadLayerOnCompletion(path):
        context.layerToLoadOnCompletionDetails(path).setPostProcessor(Look(paint))
