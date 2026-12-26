"""The Processing tools: terrain to HAND, HAND to flood, and the three steps from NOAA's data to a flood map."""
import os

import numpy as np
from qgis.core import (Qgis, QgsProcessingParameterDateTime, QgsProcessingParameterFolderDestination, QgsProcessingParameterPoint, QgsProcessingParameterString,
                       QgsCoordinateTransform, QgsFeature, QgsFeatureSink, QgsField, QgsFields, QgsGeometry, QgsPointXY, QgsProcessingException,
                       QgsProcessingParameterEnum, QgsProcessingParameterFeatureSink, QgsProcessingParameterFeatureSource,
                       QgsProcessingParameterField, QgsProcessingParameterFile, QgsProcessingParameterFileDestination,
                       QgsProcessingParameterRasterDestination, QgsProcessingParameterRasterLayer, QgsCoordinateReferenceSystem)
from qgis.PyQt.QtCore import QMetaType

from . import model, noaa
from .hydro import raster, style
from .hydro.algs import Tool, advanced, number, read_flows
from .hydro.net import Stopped, Trouble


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


def simple(work):
    """Run work() and turn trouble into the plain message Processing shows; Cancel ends quietly."""
    try:
        return work()
    except Stopped:
        return None
    except (Trouble, ValueError, RuntimeError) as e:
        raise QgsProcessingException(str(e))


NOAA_GROUP = 'Flood maps from NOAA data'


class DownloadTool(Tool):
    key, title, group_name = 'download', '1. Download a watershed', NOAA_GROUP
    help = ("Gets the HAND data NOAA's Office of Water Prediction publishes for a US watershed (HUC8), from the same public place FIMserv uses. No key or sign-in is needed.\n\n"
            'Give the 8-digit watershed number, or a point inside the watershed. Only the files a flood map needs are downloaded, usually 50 to 300 MB. '
            'A download that was cut off goes on where it stopped, and files that are there already are kept.')

    def inputs(self):
        return [QgsProcessingParameterString('HUC', 'Watershed number (HUC8)', optional=True),
                QgsProcessingParameterPoint('POINT', 'Or a point inside the watershed', optional=True),
                QgsProcessingParameterEnum('RELEASE', 'HAND version', list(noaa.RELEASES), defaultValue=0),
                QgsProcessingParameterFolderDestination('FOLDER', 'Save the watershed in', None, True, False)]

    def processAlgorithm(self, p, context, feedback):
        huc = self.parameterAsString(p, 'HUC', context).strip(); stop = feedback.isCanceled

        def work():
            h = huc
            if not h:
                if not p.get('POINT'):
                    raise Trouble('Give a watershed number or a point.')
                q = self.parameterAsPoint(p, 'POINT', context, QgsCoordinateReferenceSystem('EPSG:4326')); h, name = noaa.watershed(q.x(), q.y(), stop)
                feedback.pushInfo(f'{h}, {name}')
            release = list(noaa.RELEASES.values())[self.parameterAsEnum(p, 'RELEASE', context)]
            top = self.parameterAsString(p, 'FOLDER', context) or os.path.join(home(), release)
            folder = os.path.join(top, noaa.check(h)); files = noaa.listing(h, release, stop=stop)
            feedback.pushInfo(f'{len(files)} files, {sum(n for _, n, _ in files) / 1e6:,.0f} MB, {noaa.missing(files, folder) / 1e6:,.0f} MB still to download')
            noaa.download(h, folder, release, files, feedback.setProgressText, lambda f: feedback.setProgress(100 * f), stop)
            feedback.pushInfo(folder); return {'FOLDER': folder, 'HUC': h}
        return simple(work) or {}


class FlowsTool(Tool):
    key, title, group_name = 'flows', '2. Get river flows', NOAA_GROUP
    SOURCES = ('Forecast: the next 18 hours', 'Forecast: the next 10 days, every 6 hours', 'Right now', 'A past day, hour by hour (1979 to January 2023)', 'A past hour (UTC)', 'The flood that comes once in so many years')
    HOW = ('highest', 'average', 'lowest')
    help = ('Writes the flow of every river in a watershed to a CSV with feature_id and discharge in m³/s, the file FIMserv makes and the flood tool reads.\n\n'
            'Flows come from the National Water Model: its newest forecast, its present conditions, or its run over 1979 to January 2023. Only the flow part of its files is read, about 2 MB for each hour. '
            'Floods that come once in 2 to 50 years come from NOAA\'s river lines; those of 1, 100, 200 and 500 years are read off the same curve and are rougher.\n\nAll of it is public. No key or sign-in is needed. Lower 48 states only.')

    def inputs(self):
        return [QgsProcessingParameterFile('FOLDER', 'Watershed folder', Qgis.ProcessingFileParameterBehavior.Folder),
                QgsProcessingParameterEnum('SOURCE', 'Flows of', list(self.SOURCES), defaultValue=0),
                QgsProcessingParameterDateTime('WHEN', 'Past day or hour (UTC)', Qgis.ProcessingDateTimeParameterDataType.DateTime, None, True),
                QgsProcessingParameterEnum('YEARS', 'Once in', [f'{y} year{"s" * (y > 1)}' for y in noaa.YEARS], defaultValue=noaa.YEARS.index(50)),
                QgsProcessingParameterEnum('HOW', 'Over all the hours, use the', [h + ' flow' for h in self.HOW], defaultValue=0),
                advanced(number('ORDER', 'Leave out streams below this stream order', 1, 1, 12, whole=True)), advanced(number('TIMES', 'Multiply the flows by', 1.0, 0.001, 1000)),
                QgsProcessingParameterFileDestination('FLOWS', 'Flows', 'CSV files (*.csv)')]

    def processAlgorithm(self, p, context, feedback):
        def work():
            folder = model.find(self.parameterAsFile(p, 'FOLDER', context)); stop = feedback.isCanceled; ids = model.features(model.ratings(folder, feedback.pushInfo)); least = self.parameterAsInt(p, 'ORDER', context)
            if not ids:
                raise Trouble('No rating curves were found in this folder. Choose the watershed folder, the one with "branches" inside.')
            if least > 1:
                order = noaa.orders(str(folder)); ids = {i for i in ids if order.get(i, 0) >= least}; feedback.pushInfo(f'{len(ids)} rivers of order {least} or more')
            when = self.parameterAsDateTime(p, 'WHEN', context)
            q = get_flows(huc_of(folder), ids, self.parameterAsEnum(p, 'SOURCE', context), when.date().toPyDate() if when.isValid() else None, when.time().hour() if when.isValid() else 0,
                          noaa.YEARS[self.parameterAsEnum(p, 'YEARS', context)], self.HOW[self.parameterAsEnum(p, 'HOW', context)], feedback.setProgressText, lambda f: feedback.setProgress(100 * f), stop, feedback.pushInfo)
            times = self.parameterAsDouble(p, 'TIMES', context); path = noaa.write_flows(self.parameterAsFileOutput(p, 'FLOWS', context), {i: v * times for i, v in q.items()})
            feedback.pushInfo(f'{len(q)} rivers, the largest at {max(q.values()) * times:,.1f} m³/s'); return {'FLOWS': path}
        return simple(work) or {}


def home():
    """Where downloads are kept between projects."""
    from qgis.core import QgsApplication
    return os.path.join(QgsApplication.qgisSettingsDirPath(), 'hydrology')


def huc_of(folder):
    """The watershed number: the folder's name, or a parent's (FIMserv nests them)."""
    for part in reversed(os.path.abspath(str(folder)).split(os.sep)):
        digits = part.rsplit('_', 1)[-1]
        if len(digits) == 8 and digits.isdigit():
            return digits
    raise Trouble('The folder is not named after its watershed. Give it the 8-digit number as its name, for example 07070006.')


def get_flows(huc, ids, source, day, hour, years, how, say, progress, stop, tell=lambda s: None):
    """source counts through FlowsTool.SOURCES."""
    noaa.lower48(huc)
    if source == 5:
        q = noaa.rare(huc, years, say, stop); q = {i: v for i, v in q.items() if i in ids}
        if not q:
            raise Trouble('NOAA has no flood sizes for the rivers here.')
        if years not in noaa.KNOWN:
            tell('NOAA publishes floods of 2 to 50 years. This one is read off the same curve' + (', from 44 years of flows, so it is rough.' if years > 50 else '.'))
        return q
    if source in (3, 4):
        if day is None:
            raise Trouble('Choose the past day.')
        urls = noaa.past(day, hour if source == 4 else None)
    else:
        urls, made = noaa.forecast((noaa.SHORT, noaa.LONG, noaa.NOW)[source], stop); tell(f'National Water Model, {made:%Y-%m-%d %H}:00 UTC')
    return noaa.flows(urls, ids, how, say, progress, stop)


class NoaaTool(Tool):
    key, title, group_name = 'noaa', '3. Map the flood', NOAA_GROUP
    help = ("Maps a flood from the HAND data NOAA's Office of Water Prediction publishes for each watershed (HUC8), as FIMserv downloads it. "
            'Choose the watershed folder, the one with "branches" inside, and a CSV of flows with feature_id and discharge in m³/s, or give the same depth of water to every river.\n\n'
            'Every branch is mapped, and where branches overlap the deepest water counts.')

    def inputs(self):
        return [QgsProcessingParameterFile('FOLDER', 'Watershed folder', Qgis.ProcessingFileParameterBehavior.Folder),
                QgsProcessingParameterFile('FLOWS', 'Flows (feature_id, discharge)', extension='csv', optional=True),
                number('LEVEL', 'Or the same depth of water in every river (m)', None, 0.01, 25, optional=True),
                advanced(number('LEAST', 'Leave out water shallower than (m)', 0.03, 0, 5)),
                QgsProcessingParameterRasterDestination('DEPTH', 'Flood depth')]

    def processAlgorithm(self, p, context, feedback):
        path = self.parameterAsOutputLayer(p, 'DEPTH', context)

        def work():
            file, level = self.parameterAsFile(p, 'FLOWS', context), self.parameterAsDouble(p, 'LEVEL', context) if p.get('LEVEL') is not None else None
            if bool(file) == (level is not None):
                raise Trouble('Give a file of flows or a depth of water, one of the two.')
            q = read_flows(file) if file else None; r = model.noaa_flood(self.parameterAsFile(p, 'FOLDER', context), path, q, level, least=self.parameterAsDouble(p, 'LEAST', context), say=feedback.pushInfo, progress=lambda f: feedback.setProgress(100 * f), stop=feedback.isCanceled)
            if not r['reaches']:
                raise Trouble('None of the flows belong to rivers in this watershed.' if q else 'No river here can be flooded.')
            feedback.pushInfo(f'Flooded: {r["area_km2"]:,.2f} km², volume {r["volume_m3"]:,.0f} m³, deepest {r["deepest_m"]:.2f} m'); return r
        r = simple(work)
        if not r:
            return {}
        if r['cells']:
            style.after(context, path, style.depth)
        return {'DEPTH': path}


ALL = (TerrainTool, FloodTool, DownloadTool, FlowsTool, NoaaTool)
