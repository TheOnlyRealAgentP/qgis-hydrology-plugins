"""The Processing tools: terrain to HAND, HAND to flood, and NOAA's HAND data to flood."""
import numpy as np
from qgis.core import (Qgis, QgsCoordinateTransform, QgsFeature, QgsFeatureSink, QgsField, QgsFields, QgsGeometry, QgsPointXY, QgsProcessingException,
                       QgsProcessingParameterEnum, QgsProcessingParameterFeatureSink, QgsProcessingParameterFeatureSource,
                       QgsProcessingParameterField, QgsProcessingParameterFile, QgsProcessingParameterFileDestination,
                       QgsProcessingParameterRasterDestination, QgsProcessingParameterRasterLayer, QgsCoordinateReferenceSystem)
from qgis.PyQt.QtCore import QMetaType

from . import model
from .hydro import raster, style
from .hydro.algs import Tool, advanced, number, read_flows


class TerrainTool(Tool):
    key, title, group_name = 'terrain', '1. Terrain to HAND', 'HAND flood mapping'
    help = ('Works out everything a HAND flood map needs from one elevation raster: which way water runs, the streams, the catchment of each '
            'stream reach, the height of every cell above its nearest stream (HAND), and a synthetic rating curve for each reach.\n\n'
            'Give it your own river lines if you have them (for example National Water Model flowlines with a feature_id), or let it find streams '
            'wherever enough land drains together.\n\nMethods: Priority-Flood (Barnes et al. 2014), HAND (Nobre et al. 2011), rating curves (Zheng et al. 2018).')

    def inputs(self):
        return [
            QgsProcessingParameterRasterLayer('DEM', 'Elevation raster'),
            QgsProcessingParameterEnum('UNIT', 'Elevations are in', ['Meters', 'Feet'], defaultValue=0),
            number('AREA', 'Land that makes a stream (km²)', 1.0, 0.001),
            QgsProcessingParameterFeatureSource('RIVERS', 'River lines to use instead', [Qgis.ProcessingSourceType.VectorLine], optional=True),
            QgsProcessingParameterField('ID', 'River ID field (feature_id)', None, 'RIVERS', optional=True),
            number('N', "Manning's roughness, n", 0.06, 0.005, 1),
            advanced(number('LONGEST', 'Longest reach (m)', 1500, 0)),
            advanced(number('LEAST', 'Smallest slope', 1e-4, 1e-7, 1)),
            QgsProcessingParameterRasterDestination('HAND', 'Height above nearest drainage'),
            QgsProcessingParameterRasterDestination('CATCH', 'Reach catchments'),
            QgsProcessingParameterFeatureSink('REACHES', 'Stream reaches'),
            QgsProcessingParameterFileDestination('RATING', 'Rating curves', 'CSV files (*.csv)'),
            QgsProcessingParameterRasterDestination('BASE', 'Stream elevation below each cell', optional=True, createByDefault=False),
        ]

    def processAlgorithm(self, p, context, feedback):
        dem = self.raster(p, 'DEM', context)
        if self.parameterAsEnum(p, 'UNIT', context) == 1:
            dem.array *= np.float32(raster.FEET)
        crs = QgsCoordinateReferenceSystem.fromWkt(dem.wkt)
        rivers, ids = None, {}
        source = self.parameterAsSource(p, 'RIVERS', context)
        if source:
            field = self.parameterAsString(p, 'ID', context)
            to = QgsCoordinateTransform(source.sourceCrs(), crs, context.transformContext()); shapes = []
            for k, f in enumerate(source.getFeatures(), 1):
                g = f.geometry(); g.transform(to); shapes.append((g.asWkb().data(), k))
                v = f[field] if field else f.id()
                try:
                    ids[k] = int(float(v))
                except (TypeError, ValueError):
                    raise QgsProcessingException(f'The river ID must be a number, but one line has "{v}".')
            rivers = raster.rasterize(shapes, dem, touched=True).array
        try:
            t = model.Terrain(dem, self.parameterAsDouble(p, 'AREA', context), rivers, self.parameterAsDouble(p, 'LONGEST', context),
                              feedback.pushInfo, feedback.isCanceled)
        except ValueError as e:
            raise QgsProcessingException(str(e))
        if feedback.isCanceled():
            return {}
        feedback.setProgress(60); feedback.pushInfo(f'{t.n} reaches. Building rating curves')
        least = self.parameterAsDouble(p, 'LEAST', context)
        feature = np.array([ids.get(int(r), 0) for r in t.river])
        curves = t.rating(self.parameterAsDouble(p, 'N', context), least=least)
        out = {'RATING': self.parameterAsFileOutput(p, 'RATING', context)}
        t.write_rating(out['RATING'], curves, feature)
        feedback.setProgress(75)

        fields = QgsFields()
        for name, kind in (('reach_id', QMetaType.Type.Int), ('feature_id', QMetaType.Type.LongLong), ('next_id', QMetaType.Type.Int), ('length_m', QMetaType.Type.Double),
                           ('slope', QMetaType.Type.Double), ('area_km2', QMetaType.Type.Double)):
            fields.append(QgsField(name, kind))
        sink, out['REACHES'] = self.parameterAsSink(p, 'REACHES', context, fields, Qgis.WkbType.LineString, crs)
        slope, cols = t.slope(least), dem.shape[1]
        for r, path in t.lines():
            rows, col = np.divmod(path, cols); x, y = dem.xy(rows, col)
            if len(path) == 1:                                       # a reach that leaves the map at once
                x, y = np.r_[x, x + dem.transform[1] / 2], np.r_[y, y]
            f = QgsFeature(fields); i = r - 1
            f.setGeometry(QgsGeometry.fromPolylineXY([QgsPointXY(a, b) for a, b in zip(x, y)]))
            f.setAttributes([r, int(feature[i]), int(t.next[i]), round(float(t.length[i]), 1), float(slope[i]), round(float(t.drains[i]), 4)])
            sink.addFeature(f, QgsFeatureSink.Flag.FastInsert)
        feedback.setProgress(85)

        for name, array, paint in (('HAND', t.hand, style.height), ('CATCH', t.catch, None), ('BASE', t.base, None)):
            path = self.parameterAsOutputLayer(p, name, context)
            if path:
                out[name] = raster.write(path, dem.like(array), name)
                if paint:
                    style.after(context, path, paint)
        return out


class FloodTool(Tool):
    key, title, group_name = 'flood', '2. Flood depth', 'HAND flood mapping'
    help = ('Turns HAND into water depth. Each reach gets a water level, and every cell lower than that above its stream is flooded.\n\n'
            'Give one stage for everywhere, one flow for everywhere, or a CSV with feature_id (or HydroID) and discharge in m³/s, the format FIMserv uses. '
            'Flows become stages through the rating curves.')

    def inputs(self):
        return [
            QgsProcessingParameterRasterLayer('HAND', 'Height above nearest drainage'),
            QgsProcessingParameterRasterLayer('CATCH', 'Reach catchments'),
            QgsProcessingParameterEnum('FROM', 'Water level from', ['A stage (m)', 'A flow (m³/s), by rating curve', 'A file of flows, by rating curve'], defaultValue=0),
            number('VALUE', 'Stage or flow', 3.0, 0),
            QgsProcessingParameterFile('RATING', 'Rating curves', extension='csv', optional=True),
            QgsProcessingParameterFile('FLOWS', 'Flows (feature_id, discharge)', extension='csv', optional=True),
            QgsProcessingParameterRasterDestination('DEPTH', 'Flood depth'),
        ]

    def processAlgorithm(self, p, context, feedback):
        hand, catch = self.raster(p, 'HAND', context), self.raster(p, 'CATCH', context, whole=True)
        if hand.shape != catch.shape:
            catch = raster.match(catch, hand)
        how, value = self.parameterAsEnum(p, 'FROM', context), self.parameterAsDouble(p, 'VALUE', context)
        if how == 0:
            stage = {int(i): value for i in np.unique(catch.array) if i > 0}
        else:
            rating, flows = self.parameterAsFile(p, 'RATING', context), self.parameterAsFile(p, 'FLOWS', context)
            if not rating or (how == 2 and not flows):
                raise QgsProcessingException('Choose the rating curves' + (' and the file of flows.' if how == 2 else '.'))
            r = model.Rating(rating)
            stage = r.stages(flow=value) if how == 1 else r.stages(read_flows(flows))
            feedback.pushInfo(f'{len(stage)} of {len(r.curve)} reaches have a flow')
            if not stage:
                raise QgsProcessingException('None of the flow IDs match the rating curves.')
        d = model.depth(hand.array, catch.array, stage)
        wet = np.isfinite(d); area = hand.cell[0] * hand.cell[1]
        if wet.any():
            feedback.pushInfo(f'Flooded: {wet.sum() * area / 1e6:,.2f} km², volume {np.nansum(d) * area:,.0f} m³, deepest {np.nanmax(d):.2f} m')
        path = self.parameterAsOutputLayer(p, 'DEPTH', context)
        raster.write(path, hand.like(d), 'Flood depth (m)'); style.after(context, path, style.depth)
        return {'DEPTH': path}


class NoaaTool(Tool):
    key, title, group_name = 'noaa', 'Flood depth from NOAA HAND data', 'HAND flood mapping'
    help = ("Maps a flood from the HAND data NOAA's Office of Water Prediction publishes for each watershed (HUC8), as FIMserv downloads it. "
            'Choose the watershed folder, the one with "branches" inside, and a CSV of flows with feature_id and discharge in m³/s.\n\n'
            'Every branch is mapped, and where branches overlap the deepest water counts.')

    def inputs(self):
        return [QgsProcessingParameterFile('FOLDER', 'Watershed folder', Qgis.ProcessingFileParameterBehavior.Folder),
                QgsProcessingParameterFile('FLOWS', 'Flows (feature_id, discharge)', extension='csv'),
                QgsProcessingParameterRasterDestination('DEPTH', 'Flood depth')]

    def processAlgorithm(self, p, context, feedback):
        flows = read_flows(self.parameterAsFile(p, 'FLOWS', context))
        feedback.pushInfo(f'{len(flows)} flows')
        try:
            d, used = model.noaa_depth(self.parameterAsFile(p, 'FOLDER', context), flows, feedback.pushInfo, feedback.isCanceled)
        except (ValueError, StopIteration) as e:
            raise QgsProcessingException(str(e))
        path = self.parameterAsOutputLayer(p, 'DEPTH', context)
        raster.write(path, d, 'Flood depth (m)'); style.after(context, path, style.depth)
        return {'DEPTH': path}


ALL = (TerrainTool, FloodTool, NoaaTool)
