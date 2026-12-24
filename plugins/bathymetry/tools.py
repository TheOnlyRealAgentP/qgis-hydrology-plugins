"""The Processing tools: soundings to bed, estimated channel, storage table, survey change and cross sections."""
import csv
import math

import numpy as np
from qgis.core import (Qgis, QgsCoordinateReferenceSystem, QgsCoordinateTransform, QgsFeature, QgsField, QgsFields, QgsGeometry, QgsPointXY, QgsProcessingException,
                       QgsProcessingParameterEnum, QgsProcessingParameterFeatureSink, QgsProcessingParameterFeatureSource, QgsProcessingParameterField,
                       QgsProcessingParameterFileDestination, QgsProcessingParameterRasterDestination, QgsProcessingParameterRasterLayer)
from qgis.PyQt.QtCore import QMetaType

from . import model
from .hydro import raster, style
from .hydro.algs import Tool, advanced, number

GROUP = 'Bathymetry'


def bed_look(layer):
    """Deep blue at the bottom, pale at the top, whatever the elevations are."""
    from qgis.core import QgsRasterBandStats
    s = layer.dataProvider().bandStatistics(1, QgsRasterBandStats.Stats.Min | QgsRasterBandStats.Stats.Max); a, b = s.minimumValue, max(s.maximumValue, s.minimumValue + 0.01)
    style.ramp(layer, [(a + (b - a) * i / 4, c) for i, c in enumerate(style.DEPTH[::-1])])


def lines_of(source, crs, context):
    to = QgsCoordinateTransform(source.sourceCrs(), crs, context.transformContext())
    for f in source.getFeatures():
        g = QgsGeometry(f.geometry()); g.transform(to)
        yield f, g


class BedTool(Tool):
    key, title, group_name = 'bed', 'Soundings to bed surface', GROUP
    help = ('Builds the bed of a river or lake from scattered depth soundings or survey points.\n\n'
            'For a river, give its center line: points are then compared along and across the channel instead of straight over the land, so the bed follows '
            'every bend. "Stretch" says how much farther a sounding counts along the river than across it.\n\n'
            'With a terrain raster, the bed also meets the banks without a step, and the merged terrain has the bed cut into it.\n\n'
            'The log shows how well it does: every tenth sounding is left out and predicted from the others.')

    def inputs(self):
        return [
            QgsProcessingParameterFeatureSource('POINTS', 'Soundings', [Qgis.ProcessingSourceType.VectorPoint]),
            QgsProcessingParameterField('Z', 'Field with the value', None, 'POINTS', Qgis.ProcessingFieldParameterDataType.Numeric),
            QgsProcessingParameterEnum('KIND', 'The value is', ['Bed elevation', 'Depth below the water surface'], defaultValue=0),
            number('SURFACE', 'Water surface elevation, for depths', 0.0),
            QgsProcessingParameterFeatureSource('WATER', 'Water outline', [Qgis.ProcessingSourceType.VectorPolygon]),
            QgsProcessingParameterFeatureSource('LINE', 'River center line (leave out for a lake)', [Qgis.ProcessingSourceType.VectorLine], optional=True),
            QgsProcessingParameterRasterLayer('DEM', 'Terrain to join it to', optional=True),
            number('CELL', 'Cell size (map units), when there is no terrain', 1.0, 0.001),
            number('STRETCH', 'Stretch along the river', 5.0, 1, 100),
            advanced(number('NEAR', 'Soundings used for each cell', 12, 1, 200, whole=True)),
            advanced(number('POWER', 'Distance power', 2.0, 0.5, 6)),
            QgsProcessingParameterRasterDestination('BED', 'Bed elevation'),
            QgsProcessingParameterRasterDestination('MERGED', 'Terrain with the bed', optional=True, createByDefault=False),
        ]

    def processAlgorithm(self, p, context, feedback):
        points, water = self.parameterAsSource(p, 'POINTS', context), self.parameterAsSource(p, 'WATER', context)
        dem = self.raster(p, 'DEM', context); crs = QgsCoordinateReferenceSystem.fromWkt(dem.wkt) if dem else water.sourceCrs()
        if crs.isGeographic():
            raise QgsProcessingException('Distances matter here, so use a projected coordinate system (meters or feet), not degrees.')
        shapes = [(g.asWkb().data(), 1) for _, g in lines_of(water, crs, context)]
        if dem:
            grid = dem
        else:
            box = QgsCoordinateTransform(water.sourceCrs(), crs, context.transformContext()).transformBoundingBox(water.sourceExtent())
            size = self.parameterAsDouble(p, 'CELL', context); cols, rows = math.ceil(box.width() / size) + 2, math.ceil(box.height() / size) + 2
            if cols * rows > 2e8:
                raise QgsProcessingException(f'That makes {cols:,} by {rows:,} cells. Use a larger cell size.')
            grid = raster.Grid(np.zeros((rows, cols), np.float32), (box.xMinimum() - size, size, 0, box.yMaximum() + size, 0, -size), crs.toWkt())
        wet = raster.rasterize(shapes, grid).array > 0
        field, depth, top = self.parameterAsString(p, 'Z', context), self.parameterAsEnum(p, 'KIND', context) == 1, self.parameterAsDouble(p, 'SURFACE', context)
        xyz = []
        for f, g in lines_of(points, crs, context):
            if f[field] is not None:
                try:
                    v = float(f[field])
                except (TypeError, ValueError):
                    continue
                xyz += [(q.x(), q.y(), top - v if depth else v) for q in g.vertices()]
        if len(xyz) < 3:
            raise QgsProcessingException('Fewer than three soundings have a value.')
        xyz = np.array(xyz).T; line = None
        source = self.parameterAsSource(p, 'LINE', context)
        if source:
            g = QgsGeometry.collectGeometry([QgsGeometry(g) for _, g in lines_of(source, crs, context)]).mergeLines()
            parts = g.asMultiPolyline() if g.isMultipart() else [g.asPolyline()]
            long = max(parts, key=lambda q: QgsGeometry.fromPolylineXY(q).length()); line = np.array([q.x() for q in long]), np.array([q.y() for q in long])
            if len(parts) > 1:
                feedback.pushWarning(f'The center line is in {len(parts)} pieces that do not touch. Only the longest is used.')
        stretch, near, power = self.parameterAsDouble(p, 'STRETCH', context), self.parameterAsInt(p, 'NEAR', context), self.parameterAsDouble(p, 'POWER', context)
        feedback.pushInfo(f'{xyz.shape[1]:,} soundings, {int(wet.sum()):,} wet cells')
        off = model.leave_out(xyz, line, stretch, near, power)
        if off:
            feedback.pushInfo(f'Checked against {off[2]} soundings left out: typical error {off[0]:.2f}, average {off[1]:+.2f}')
        feedback.setProgress(30)
        try:
            z = model.bed(xyz, line, wet, grid, stretch, near, power, dem, feedback.pushInfo)
        except ValueError as e:
            raise QgsProcessingException(str(e))
        feedback.setProgress(85); out = {}
        for name, a, paint in (('BED', z, bed_look), ('MERGED', np.where(np.isfinite(z), z, dem.array) if dem else None, None)):
            path = self.parameterAsOutputLayer(p, name, context)
            if path and a is not None:
                out[name] = raster.write(path, grid.like(a.astype(np.float32)), name)
                if paint:
                    style.after(context, path, paint)
        return out


class CarveTool(Tool):
    key, title, group_name = 'carve', 'Estimate a channel in terrain', GROUP
    help = ('Terrain from lidar shows the water surface, not the bed. This cuts an estimated channel into it: at every stream cell, bankfull width and depth '
            'come from the land that drains there, using the regional equations of Bieger et al. (2015).\n\n'
            'It is an estimate for models that need some channel, not a survey. Check it against measured sections where you can, and adjust the multipliers.')

    def inputs(self):
        return [
            QgsProcessingParameterRasterLayer('DEM', 'Elevation raster'),
            QgsProcessingParameterEnum('UNIT', 'Elevations are in', ['Meters', 'Feet'], defaultValue=0),
            QgsProcessingParameterEnum('REGION', 'Region', list(model.BANKFULL), defaultValue=0),
            QgsProcessingParameterEnum('SHAPE', 'Channel shape', list(model.SHAPES), defaultValue=0),
            number('AREA', 'Land that makes a stream (km²)', 5.0, 0.001),
            QgsProcessingParameterFeatureSource('RIVERS', 'River lines to use instead', [Qgis.ProcessingSourceType.VectorLine], optional=True),
            advanced(number('WIDER', 'Multiply widths by', 1.0, 0.01, 20)), advanced(number('DEEPER', 'Multiply depths by', 1.0, 0.01, 20)),
            QgsProcessingParameterRasterDestination('OUT', 'Terrain with a channel'),
            QgsProcessingParameterRasterDestination('CUT', 'Depth cut (m)'),
        ]

    def processAlgorithm(self, p, context, feedback):
        dem = self.raster(p, 'DEM', context); unit = raster.FEET if self.parameterAsEnum(p, 'UNIT', context) == 1 else 1.0; crs = QgsCoordinateReferenceSystem.fromWkt(dem.wkt)
        source, rivers = self.parameterAsSource(p, 'RIVERS', context), None
        if source:
            rivers = raster.rasterize([(g.asWkb().data(), 1) for _, g in lines_of(source, crs, context)], dem, touched=True).array > 0
        try:
            z, cut, _ = model.carve(dem.array * np.float32(unit), dem.cell, self.parameterAsDouble(p, 'AREA', context), list(model.BANKFULL)[self.parameterAsEnum(p, 'REGION', context)],
                                    model.SHAPES[self.parameterAsEnum(p, 'SHAPE', context)], rivers, (self.parameterAsDouble(p, 'WIDER', context), self.parameterAsDouble(p, 'DEEPER', context)), feedback.pushInfo)
        except ValueError as e:
            raise QgsProcessingException(str(e))
        out, cutting = self.parameterAsOutputLayer(p, 'OUT', context), self.parameterAsOutputLayer(p, 'CUT', context)
        raster.write(out, dem.like(z / np.float32(unit)), 'Elevation with channel'); raster.write(cutting, dem.like(cut), 'Depth cut (m)'); style.after(context, cutting, style.depth)
        return {'OUT': out, 'CUT': cutting}


class StorageTool(Tool):
    key, title, group_name = 'storage', 'Stage, area and volume', GROUP
    help = ('How much a lake, reservoir or basin holds at every water level. Writes a table with the level, water area and volume.\n\n'
            'Give an outline to count only what is inside it, for example the reservoir above a dam. Every cell below the level counts as wet.')

    def inputs(self):
        return [
            QgsProcessingParameterRasterLayer('DEM', 'Bed or terrain raster'),
            QgsProcessingParameterEnum('UNIT', 'Elevations are in', ['Meters', 'Feet'], defaultValue=0),
            QgsProcessingParameterFeatureSource('INSIDE', 'Only inside this outline', [Qgis.ProcessingSourceType.VectorPolygon], optional=True),
            number('TOP', 'Highest level (blank: top of the raster)', None, optional=True), number('STEP', 'Step', 0.5, 0.001),
            QgsProcessingParameterFileDestination('TABLE', 'Storage table', 'CSV files (*.csv)'),
        ]

    def processAlgorithm(self, p, context, feedback):
        dem = self.raster(p, 'DEM', context); feet = self.parameterAsEnum(p, 'UNIT', context) == 1; z = dem.array
        source = self.parameterAsSource(p, 'INSIDE', context)
        if source:
            crs = QgsCoordinateReferenceSystem.fromWkt(dem.wkt); z = np.where(raster.rasterize([(g.asWkb().data(), 1) for _, g in lines_of(source, crs, context)], dem).array > 0, z, np.nan)
        if not np.isfinite(z).any():
            raise QgsProcessingException('No elevations inside that outline.')
        step = self.parameterAsDouble(p, 'STEP', context); low = math.floor(float(np.nanmin(z)) / step) * step
        top = self.parameterAsDouble(p, 'TOP', context) if p.get('TOP') is not None else float(np.nanmax(z)); count = math.ceil((top - low) / step - 1e-9) + 1
        if not 1 < count <= 100000:
            raise QgsProcessingException(f'That step makes {count:,} levels. Choose another step or highest level.')
        levels = np.minimum(low + step * np.arange(count), top); area, volume = model.storage(z, dem.cell[0] * dem.cell[1], levels); volume = volume * (raster.FEET if feet else 1)
        path = self.parameterAsFileOutput(p, 'TABLE', context)
        with open(path, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f); w.writerow(['level_ft' if feet else 'level_m', 'area_m2', 'volume_m3', 'area_acres', 'volume_acre_ft'])
            for row in zip(levels, area, volume):
                w.writerow([f'{row[0]:.3f}', f'{row[1]:.1f}', f'{row[2]:.1f}', f'{row[1] / 4046.8564224:.3f}', f'{row[2] / 1233.48183754752:.3f}'])
        feedback.pushInfo(f'At {levels[-1]:.2f}: {area[-1] / 1e4:,.2f} ha and {volume[-1]:,.0f} m³ ({volume[-1] / 1233.48183754752:,.0f} acre-ft)')
        return {'TABLE': path}


class ChangeTool(Tool):
    key, title, group_name = 'change', 'Compare two surveys', GROUP
    help = ('The later survey less the earlier one: where the bed filled (blue) and where it washed out (red), with the volumes.\n\n'
            'Every survey has some error. Give the error of each, and changes too small to tell apart (at 95%) are set to zero.')

    def inputs(self):
        return [
            QgsProcessingParameterRasterLayer('BEFORE', 'Earlier survey'), QgsProcessingParameterRasterLayer('AFTER', 'Later survey'),
            number('E1', 'Error of the earlier survey (1 standard deviation)', 0.0, 0), number('E2', 'Error of the later survey', 0.0, 0),
            QgsProcessingParameterRasterDestination('OUT', 'Change in the bed'),
        ]

    def processAlgorithm(self, p, context, feedback):
        a, b = self.raster(p, 'BEFORE', context), self.raster(p, 'AFTER', context); a = raster.match(a, b)
        sure = model.survey_error(self.parameterAsDouble(p, 'E1', context), self.parameterAsDouble(p, 'E2', context))
        d, t = model.change(a.array, b.array, b.cell[0] * b.cell[1], sure)
        if not np.isfinite(d).any():
            raise QgsProcessingException('The two surveys do not overlap.')
        feedback.pushInfo(f'Compared {t["area"] / 1e4:,.2f} ha. Smallest change counted: {sure:.3f}\nFilled {t["gained"]:,.0f}, washed out {t["lost"]:,.0f}, net {t["net"]:+,.0f} '
                          f'(square meters of ground times the height unit); average {t["mean"]:+.3f}')
        path = self.parameterAsOutputLayer(p, 'OUT', context); raster.write(path, b.like(d), 'Change'); style.after(context, path, style.change)
        return {'OUT': path, 'FILLED': t['gained'], 'WASHED_OUT': t['lost'], 'NET': t['net']}


class SectionsTool(Tool):
    key, title, group_name = 'sections', 'Cross sections along a river', GROUP
    help = ('Draws a cross section at even spacing along a river, reads the bed under each one, and works out area, wetted perimeter, top width, and uniform flow '
            'by Manning\'s equation at the water level you give (a depth above the lowest point of each section).\n\n'
            'The table lists every station and elevation, looking downstream if the line is drawn downstream.')

    def inputs(self):
        return [
            QgsProcessingParameterFeatureSource('LINE', 'River center line', [Qgis.ProcessingSourceType.VectorLine]),
            QgsProcessingParameterRasterLayer('DEM', 'Bed or terrain raster'),
            QgsProcessingParameterEnum('UNIT', 'Elevations are in', ['Meters', 'Feet'], defaultValue=0),
            number('EVERY', 'Spacing (map units)', 100, 0.01), number('WIDTH', 'Length of each section (map units)', 100, 0.01),
            number('DEEP', 'Water depth above the lowest point', 2.0, 0), number('SLOPE', 'Slope of the river', 0.001, 1e-7, 1), number('N', "Manning's roughness, n", 0.035, 0.005, 1),
            QgsProcessingParameterFeatureSink('OUT', 'Cross sections'), QgsProcessingParameterFileDestination('TABLE', 'Stations and elevations', 'CSV files (*.csv)'),
        ]

    def processAlgorithm(self, p, context, feedback):
        dem = self.raster(p, 'DEM', context); crs = QgsCoordinateReferenceSystem.fromWkt(dem.wkt); source = self.parameterAsSource(p, 'LINE', context)
        if crs.isGeographic():
            raise QgsProcessingException('Use a raster in meters or feet, not degrees.')
        ground = dem.srs.GetLinearUnits(); high = raster.FEET if self.parameterAsEnum(p, 'UNIT', context) == 1 else 1.0
        every, width, deep, slope, n = (self.parameterAsDouble(p, k, context) for k in ('EVERY', 'WIDTH', 'DEEP', 'SLOPE', 'N'))
        fields = QgsFields()
        for name, kind in (('section', QMetaType.Type.Int), ('along', QMetaType.Type.Double), ('lowest', QMetaType.Type.Double), ('level', QMetaType.Type.Double), ('area_m2', QMetaType.Type.Double),
                           ('perim_m', QMetaType.Type.Double), ('top_m', QMetaType.Type.Double), ('radius_m', QMetaType.Type.Double), ('flow_m3s', QMetaType.Type.Double), ('speed_ms', QMetaType.Type.Double)):
            fields.append(QgsField(name, kind))
        sink, out = self.parameterAsSink(p, 'OUT', context, fields, Qgis.WkbType.LineString, crs); table = self.parameterAsFileOutput(p, 'TABLE', context); k = 0
        step = max(abs(dem.transform[1]) / 2, width / 2000); across = np.arange(-width / 2, width / 2 + step / 2, step)
        with open(table, 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f); w.writerow(['section', 'station', 'elevation'])
            for _, g in lines_of(source, crs, context):
                for s in np.arange(every / 2, g.length(), every):
                    a, b = g.interpolate(max(s - width / 4, 0)).asPoint(), g.interpolate(min(s + width / 4, g.length())).asPoint(); c = g.interpolate(s).asPoint(); long = math.hypot(b.x() - a.x(), b.y() - a.y())
                    if not long:
                        continue
                    ux, uy = (b.x() - a.x()) / long, (b.y() - a.y()) / long; x, y = c.x() - across * uy, c.y() + across * ux; x, y = x[::-1], y[::-1]     # left bank first, looking downstream
                    z = dem.sample(x, y)
                    if np.isfinite(z).sum() < 3:
                        continue
                    k += 1; low = float(np.nanmin(z)); level = low + deep; A, P, T = model.wetted((across + width / 2) * ground, z * high, level * high); q = model.manning(A, P, slope, n)
                    h = QgsFeature(fields); h.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(x[0], y[0]), QgsPointXY(x[-1], y[-1])]))
                    h.setAttributes([k, float(s), low, level, float(A), float(P), float(T), float(A / P) if P else 0.0, float(q), float(q / A) if A else 0.0]); sink.addFeature(h)
                    w.writerows([k, f'{i:.3f}', f'{v:.3f}'] for i, v in zip(across + width / 2, z) if np.isfinite(v))
        if not k:
            raise QgsProcessingException('No section crosses the raster.')
        feedback.pushInfo(f'{k} sections'); return {'OUT': out, 'TABLE': table}


ALL = (BedTool, CarveTool, StorageTool, ChangeTool, SectionsTool)
