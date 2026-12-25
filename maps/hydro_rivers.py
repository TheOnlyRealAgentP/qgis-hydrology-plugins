"""HY-5: how much water the land gives, drawn with every one of the 986,463 river reaches of North and Central America."""
import time

from maps.common import *
from maps.hydro_basin import AUTHOR, DATE, H, PROJECT, done
from maps.parts import chart, table
from qgis.core import QgsGraduatedSymbolRenderer, QgsRectangle, QgsRendererRange

EPSG, ZIP = 9311, f'/vsizip/{DATA / "hydrorivers_na.zip"}/HydroRIVERS_v10_na_shp/HydroRIVERS_v10_na.shp'
CFS, INCH = 35.3146667, 31557600 * 39.3700787 / 1e6                  # ft³/s in a m³/s; m³/s from a km², as inches in a year
STEPS = [(1, '#8c510a', 'Under 1'), (3, '#c98b3b', '1 to 3'), (6, '#e3c27a', '3 to 6'), (12, '#8ccfc2', '6 to 12'), (20, '#35978f', '12 to 20'), (40, '#0b665e', '20 to 40'), (1e9, '#083b6e', 'Over 40')]
MOUTHS = {70814357: 'Mississippi', 70367865: 'St. Lawrence', 70386275: 'Columbia', 70283328: 'Fraser', 70897360: 'Grijalva and Usumacinta', 70045262: 'Nelson', 70790485: 'Mobile', 70318765: 'Saguenay', 70138351: 'Churchill (Labrador)', 70026246: 'Koksoak',
          70124198: 'La Grande', 70050354: 'Stikine', 70109884: 'Skeena', 70895492: 'Papaloapan', 70207927: 'Moose', 70174032: 'Albany', 70211926: 'Nottaway', 70419457: 'Saint John', 70617856: 'Sacramento and San Joaquin', 70580124: 'Susquehanna'}


def runoff(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    from qgis.core import QgsApplication
    prj = start('Runoff of North America', EPSG); path = H / 'runoff.gpkg'; path.unlink(missing_ok=True); t = time.time(); ink = lambda size, *a, **k: text(size * 1.35, *a, **k)
    # first out of the zip in the order it has, then sorted inside the database: small rivers first, so that large ones are drawn over them
    raw = H / 'runoff_raw.gpkg'; raw.unlink(missing_ok=True); gdal.SetConfigOption('OGR_SQLITE_SYNCHRONOUS', 'OFF')
    gdal.VectorTranslate(str(raw), ZIP, format='GPKG', layerName='reaches', dstSRS=f'EPSG:{EPSG}', layerCreationOptions=['SPATIAL_INDEX=NO'], selectFields=['HYRIV_ID', 'MAIN_RIV', 'LENGTH_KM', 'UPLAND_SKM', 'DIS_AV_CMS']).Close(); say(f'out of the zip in {time.time() - t:.0f} s')
    gdal.VectorTranslate(str(path), str(raw), format='GPKG', layerName='reaches', SQLStatement=f'SELECT geom, HYRIV_ID, MAIN_RIV, LENGTH_KM, UPLAND_SKM, DIS_AV_CMS, DIS_AV_CMS * {INCH} / UPLAND_SKM AS inches FROM reaches ORDER BY DIS_AV_CMS').Close(); raw.unlink()
    ds = ogr.Open(str(path)); l = ds.GetLayer('reaches'); count = l.GetFeatureCount(); say(f'{count:,} reaches written in {time.time() - t:.0f} s'); t = time.time(); miles, ends, km = [0.0] * len(STEPS), {}, 0.0; limits = np.array([v for v, _, _ in STEPS])
    l.SetIgnoredFields(['OGR_GEOMETRY'])
    for f in l:
        long, q = f.GetFieldAsDouble(2), f.GetFieldAsDouble(5); km += long; miles[int(np.searchsorted(limits, q, side='right'))] += long / 1.609344
        if f.GetFieldAsInteger64(0) == f.GetFieldAsInteger64(1): ends[f.GetFieldAsInteger64(0)] = (f.GetFieldAsDouble(4), f.GetFieldAsDouble(3), q)
    f = l = ds = None; say('read in', round(time.time() - t), 's', [round(v) for v in miles]); water = sum(v[0] for v in ends.values()); land = sum(v[1] for v in ends.values()); mean = water * INCH / land
    river = vector(path, 'reaches', 'Runoff in a year, inches'); marks, low = [], 0
    for v, color, name in STEPS:
        s = line(color, 1.3); s.symbolLayer(0).setDataDefinedProperty(QgsSymbolLayer.Property.StrokeWidth, QgsProperty.fromExpression('CASE WHEN "DIS_AV_CMS" < 1 THEN 0.07 WHEN "DIS_AV_CMS" < 10 THEN 0.13 WHEN "DIS_AV_CMS" < 100 THEN 0.3 WHEN "DIS_AV_CMS" < 1000 THEN 0.75 ELSE 1.7 END')); marks.append(QgsRendererRange(low, v, s, name)); low = v
    river.setRenderer(QgsGraduatedSymbolRenderer('inches', marks)); world = QgsApplication.pkgDataPath() + '/resources/data/world_map.gpkg'
    land_l = vector(world, 'countries', 'Land'); land_l.setRenderer(QgsSingleSymbolRenderer(fill('#f4f1ea', '#b9b2a3', 0.15))); edge = vector(world, 'countries', 'Borders'); edge.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#4a4a4a', 'outline_width': '0.35'})))
    state = vector(world, 'states_provinces', 'States and provinces'); state.setSubsetString("\"iso_a2\" IN ('US','CA','MX')"); state.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#8a8478', 'outline_width': '0.12'})))
    sea = H / 'runoff_lakes.gpkg'; sea.unlink(missing_ok=True); gdal.VectorTranslate(str(sea), f'/vsizip/{DATA / "ne_lakes.zip"}', format='GPKG', layerName='lakes', geometryType='PROMOTE_TO_MULTI').Close(); lake = vector(sea, 'lakes', 'Lakes'); lake.setRenderer(QgsSingleSymbolRenderer(fill('#dbe9f3', '#7ea6c2', 0.12)))
    spot = H / 'runoff_names.gpkg'; spot.unlink(missing_ok=True); a, b = osr.SpatialReference(), osr.SpatialReference(); a.ImportFromEPSG(4326); b.ImportFromEPSG(EPSG); [s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER) for s in (a, b)]; move = osr.CoordinateTransformation(a, b)
    d = ogr.GetDriverByName('GPKG').CreateDataSource(str(spot)); w = d.CreateLayer('water', b, ogr.wkbPoint); w.CreateField(ogr.FieldDefn('name', ogr.OFTString))
    for name, x, y in (('PACIFIC\nOCEAN', -131.5, 37), ('ATLANTIC\nOCEAN', -64, 34), ('GULF', -90.5, 25.3), ('HUDSON\nBAY', -85.5, 59.4), ('CARIBBEAN SEA', -76, 15)):
        f = ogr.Feature(w.GetLayerDefn()); f['name'] = name; g = ogr.Geometry(ogr.wkbPoint); g.AddPoint_2D(*move.TransformPoint(x, y)[:2]); f.SetGeometry(g); w.CreateFeature(f)
    f = w = d = None; sea_n = vector(spot, 'water', 'Seas'); sea_n.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({'size': '0', 'color': '0,0,0,0', 'outline_style': 'no'}))); label(sea_n, '"name"', ink(9, italic=True, color='#7c97ab', halo=None, spacing=2)); s = sea_n.labeling().settings(); s.placement = Qgis.LabelPlacement.OverPoint; s.quadOffset = Qgis.LabelQuadrantPosition.Over; s.multilineAlign = Qgis.LabelMultiLineAlignment.Center; sea_n.setLabeling(QgsVectorLayerSimpleLabeling(s))
    load(prj, [sea_n, edge, state, lake, river, land_l]); box = QgsRectangle(300000, -1150000, 300000, -1150000).buffered(3300000)
    b = Builder(prj, Sheet(title='Runoff of North America', subtitle='How much water the land gives in a year, on every river reach', project=PROJECT, author=AUTHOR, date=DATE, number='HY-5', status='For information only',
        facts=[(f'{count:,}', 'river reaches, each one drawn'), (f'{km / 1.609344 / 1e6:.1f} million', 'miles of rivers'), (f'{mean:.0f} in', 'mean runoff in a year')], legend=[(river, 'Runoff in a year, inches'), (lake, 'Lakes')],
        notes=['Runoff is the mean flow of a reach over the area that drains to it, as the depth of water that would cover that area in a year. Wide lines carry more water.', 'Every reach that drains more than 10 km² (3.9 mi²) or carries more than 0.1 m³/s is on the sheet. Rivers that end in the Arctic Ocean belong to another set and are left out.',
               'Flows are model means for 1971 to 2000, before dams and withdrawals.'],
        sources=['Rivers: HydroRIVERS 1.0, © World Wildlife Fund, Inc. (Lehner and Grill, 2013, Hydrological Processes 27, 2171-2186). Flows: WaterGAP 2.2, downscaled by HydroRIVERS. Lakes, land and borders: Natural Earth.'], seal=False), box, 'HY-5 Runoff of North America', paper='ANSI D (34 × 22 in)', scale=12500000)
    y = b.bottom - b.spare + 1.5 * b.k; top = max(miles) / 1e3; c, place = chart(b, 'Miles of river by runoff', y, 44, x_range=(0, len(STEPS)), y_range=(0, next(v for v in (100, 200, 300, 400, 500, 600, 800, 1000, 1500) if v >= top * 1.08)), xticks=[(i + 0.5, n) for i, (_, _, n) in enumerate(STEPS)], xname='Inches in a year', yname='Thousand miles', left=10)
    for i, (v, (_, color, _)) in enumerate(zip(miles, STEPS)): c.bars([(i + 0.12, i + 0.88, v / 1e3)], color).say(f'{v / 1e3:,.0f}', i + 0.5, v / 1e3, dy=-0.7, anchor='middle')
    y = c.put(b, *place) + 2.5 * b.k; best = sorted(((ends[i][0], ends[i][1], ends[i][2], n) for i, n in MOUTHS.items()), reverse=True)
    y = table(b, 'The 20 largest rivers, at the sea', ['River', 'Mean flow, ft³/s', 'Basin, mi²', 'Runoff, in'], [(n, f'{round(q * CFS, -3):,.0f}', f'{round(a / 2.589988, -2):,.0f}', f'{r:.0f}') for q, a, r, n in best], [0.44, 0.22, 0.19, 0.15], y, 5.6); say('left in the panel, mm', round(b.bottom - y, 1)); t = time.time()
    done(b, prj, box, 'HY-5', 'runoff-of-north-america', out, say); say('drawn in', round(time.time() - t), 's'); return b
