"""UT-3: the state of Utah with its parks and highways. UT-5: 100-year rain. UT-6: land cover of Utah Valley."""
from maps.common import *
from maps.landcover import NLCD
from maps.rainfall import COLORS
from maps.utah import AUTHOR, DATE, EPSG, PROJECT, STATE
from qgis.core import QgsDistanceArea, QgsNullSymbolRenderer, QgsPalettedRasterRenderer, QgsRectangle, QgsTextBackgroundSettings
from qgis.PyQt.QtCore import QSizeF

AROUND = (-117.2, 36.4, -107.6, 42.6)                                          # degrees
VALLEY = QgsRectangle(405700, 4429000, 462300, 4475000)
TOWNS = [('Salt Lake City', -111.8910, 40.7608, 1), ('Ogden', -111.9738, 41.2230, 1), ('Logan', -111.8338, 41.7370, 2), ('Provo', -111.6585, 40.2338, 1), ('St. George', -113.5684, 37.0965, 1), ('Cedar City', -113.0619, 37.6775, 2), ('Moab', -109.5498, 38.5733, 2),
         ('Vernal', -109.5287, 40.4555, 2), ('Richfield', -112.0841, 38.7725, 2), ('Price', -110.8107, 39.5994, 2), ('Kanab', -112.5263, 37.0475, 2), ('Delta', -112.5772, 39.3522, 2), ('Wendover', -114.0375, 40.7372, 2), ('Green River', -110.1596, 38.9950, 2),
         ('Blanding', -109.4782, 37.6242, 2), ('Park City', -111.4980, 40.6461, 2), ('Nephi', -111.8363, 39.7102, 2), ('Escalante', -111.6021, 37.7703, 2), ('Roosevelt', -109.9888, 40.2994, 2), ('Tooele', -112.2983, 40.5308, 2)]
VALLEY_TOWNS = [('Provo', -111.6585, 40.2338, 1), ('Orem', -111.6946, 40.2969, 1), ('Lehi', -111.8508, 40.3916, 1), ('American Fork', -111.7958, 40.3769, 2), ('Pleasant Grove', -111.7385, 40.3641, 2), ('Springville', -111.6107, 40.1652, 2), ('Spanish Fork', -111.6549, 40.1150, 2), ('Payson', -111.7322, 40.0444, 2),
                ('Saratoga Springs', -111.9047, 40.3491, 2), ('Eagle Mountain', -112.0069, 40.3141, 2), ('Mapleton', -111.5785, 40.1302, 2), ('Vineyard', -111.7549, 40.2966, 2)]


def transform(epsg):
    to, ll = osr.SpatialReference(), osr.SpatialReference(); to.ImportFromEPSG(epsg); ll.ImportFromEPSG(4326)
    for s in (to, ll):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return to, osr.CoordinateTransformation(ll, to)


def towns(path, rows):
    to, t = transform(EPSG); ds = ogr.GetDriverByName('GPKG').Open(str(path), 1); l = ds.CreateLayer('towns', to, ogr.wkbPoint); l.CreateField(ogr.FieldDefn('name', ogr.OFTString)); l.CreateField(ogr.FieldDefn('rank', ogr.OFTInteger))
    for n, lon, lat, rank in rows:
        g = ogr.Geometry(ogr.wkbPoint); g.AddPoint_2D(*t.TransformPoint(lon, lat)[:2]); f = ogr.Feature(l.GetLayerDefn()); f['name'], f['rank'] = n, rank; f.SetGeometry(g); l.CreateFeature(f)
    f = l = ds = None; v = vector(path, 'towns', 'City or town'); v.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({'name': 'circle', 'size': '1.7', 'color': '#ffffff', 'outline_color': '#1a1a1a', 'outline_width': '0.45'})))
    s = QgsPalLayerSettings(); s.fieldName = 'name'; s.setFormat(text(7.4, True, width=1.0)); s.placement = Qgis.LabelPlacement.OrderedPositionsAroundPoint; s.dist = 1.0; s.priority = 10
    p = s.dataDefinedProperties(); p.setProperty(QgsPalLayerSettings.Property.Size, QgsProperty.fromExpression('if("rank" = 1, 8.4, 6.6)')); s.setDataDefinedProperties(p); v.setLabeling(QgsVectorLayerSimpleLabeling(s)); v.setLabelsEnabled(True); return v


def outline(g, table, name, where, color, width, style='solid'):
    v = vector(g, table, name); v.setSubsetString(where); v.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': color, 'outline_width': str(width), 'outline_style': style}))); return v


def neighbors(g, veil):
    m = vector(g, 'borders', 'Other states'); m.setSubsetString("name <> 'Utah'"); m.setRenderer(QgsSingleSymbolRenderer(fill(veil))); label(m, 'upper("name")', text(7, color='#6d675c', width=0.8, spacing=0.8)); return m


def add(g, table, src, where=None, clip=AROUND, simplify=None):
    gdal.VectorTranslate(str(g), str(src), format='GPKG', accessMode='update', layerName=table, dstSRS=f'EPSG:{EPSG}', clipSrc=clip, geometryType='PROMOTE_TO_MULTI', where=where, makeValid=True, simplifyTolerance=simplify).Close()


def signs():
    """White numbers on a blue sign."""
    f = text(5.4, True, '#ffffff', None); b = QgsTextBackgroundSettings(); b.setEnabled(True); b.setType(QgsTextBackgroundSettings.ShapeType.ShapeRectangle); b.setSizeType(QgsTextBackgroundSettings.SizeType.SizeBuffer); b.setSize(QSizeF(0.7, 0.35))
    b.setFillColor(QColor('#1f4e9c')); b.setStrokeColor(QColor('#ffffff')); b.setStrokeWidth(0.2); b.setRadii(QSizeF(0.6, 0.6)); f.setBackground(b); return f


def relief(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Utah', EPSG); g = counties(DATA / 'state.gpkg', EPSG, "STATEFP IN ('49','16','56','08','32','04','35')"); ft = scaled(DATA / 'utah_dem.tif', DATA / 'utah_ft.tif', FT)
    add(g, 'highways', f'/vsizip/{DATA}/roads_utah.zip', "RTTYP IN ('I', 'U', 'S')", simplify=0.0006); add(g, 'parks', DATA / 'parks.json', clip=None)
    for table, files in (('lakes', ('lakes', 'lakes_north_america')), ('rivers', ('rivers_lake_centerlines', 'rivers_north_america'))):
        for i, n in enumerate(files):
            gdal.VectorTranslate(str(g), f'/vsizip/{DATA}/ne_{n}.zip', format='GPKG', accessMode='append' if i else 'update', layerName=table, dstSRS=f'EPSG:{EPSG}', clipSrc=AROUND, geometryType='PROMOTE_TO_MULTI', SQLStatement=f'SELECT name FROM ne_10m_{n}').Close()
    land = tint(ft, [(2000, '#8fb08a'), (4300, '#c7d3a4'), (5500, '#ebe2b8'), (7000, '#dfc296'), (8500, '#c79f7e'), (10000, '#cfc0b8'), (13000, '#ffffff')], 'Elevation'); s = hillshade(DATA / 'utah_shade.tif', opacity=0.6); s.setBlendMode(QPainter.CompositionMode.CompositionMode_Multiply)
    lake = vector(g, 'lakes', 'Lake'); lake.setRenderer(QgsSingleSymbolRenderer(fill('#8fbfe6', '#2f6ea8', 0.12))); label(lake, 'if($area > 60000000, wordwrap("name", 12), NULL)', text(6.2, italic=True, color='#0e3d7e', width=0.8), priority=7)
    river = vector(g, 'rivers', 'River'); river.setRenderer(QgsSingleSymbolRenderer(line('#2f6ea8', 0.32))); label(river, '"name"', text(6, italic=True, color='#0e3d7e', width=0.8), along='curved', distance=0.5, every=150)
    road = vector(g, 'highways', 'Highways'); rules(road, [('Interstate', "\"RTTYP\" = 'I'", line('#c2452d', 0.75, casing=('#ffffff', 0.15))), ('US highway', "\"RTTYP\" = 'U'", line('#a8763a', 0.42, casing=('#ffffff', 0.1))), ('State highway', "\"RTTYP\" = 'S'", line('#7d7468', 0.16))])
    label(road, "if(\"RTTYP\" = 'U', regexp_replace(\"FULLNAME\", '^([EW] )?US Hwy ([0-9]+).*', 'US \\\\2'), NULL)", text(5.6, True, color='#5f3d12', width=0.9), along=True, every=90, priority=3)
    shield = vector(g, 'highways', 'Interstate numbers'); shield.setSubsetString("RTTYP = 'I' AND FULLNAME NOT LIKE '%Bus%'"); shield.setRenderer(QgsNullSymbolRenderer()); label(shield, "replace(\"FULLNAME\", 'I- ', '')", signs(), priority=8, every=75)
    q = shield.labeling().settings(); q.placement = Qgis.LabelPlacement.Horizontal; w = q.lineSettings(); w.setMergeLines(True); q.setLineSettings(w); shield.setLabeling(QgsVectorLayerSimpleLabeling(q))
    park = vector(g, 'parks', 'National Park Service'); rules(park, [('National park', "\"UNIT_TYPE\" = 'National Parks'", fill('0,104,55,120', '#00582e', 0.35)), ('Other park unit', 'ELSE', fill('120,170,60,95', '#5d8a2a', 0.25))])
    label(park, "if(\"UNIT_TYPE\" = 'National Parks', wordwrap(replace(\"UNIT_NAME\", ' National Park', ' NP'), 13), NULL)", text(7, True, italic=True, color='#00421f', width=1.0), priority=9)
    c = outline(g, 'counties', 'County line', "\"STATEFP\" = '49'", '#8f887a', 0.12); b = outline(g, 'borders', 'State line', "name = 'Utah'", '#2b2b2b', 0.5); mask = neighbors(g, '250,248,244,170'); town = towns(g, TOWNS)
    area = vector(g, 'borders', 'States'); area.setRenderer(QgsSingleSymbolRenderer(fill('#e4dfd3', '#7a7466', 0.2))); label(area, '"name"', text(6, color='#555555', halo='#e4dfd3'))
    names = {f['UNIT_NAME'] for f in park.getFeatures() if f['UNIT_TYPE'] == 'National Parks'}; say(sorted(names)); assert len(names) == 5
    d = QgsDistanceArea(); d.setSourceCrs(prj.crs(), prj.transformContext()); d.setEllipsoid('GRS80'); border = d.measureArea(next(b.getFeatures()).geometry()) / 1609.344 ** 2; say('square miles', border)
    load(prj, [town, shield, park, road, lake, river, b, c, mask, s, land], [area])
    sheet = Builder(prj, Sheet(title='Utah', subtitle='Terrain, highways and national parks', project=PROJECT, author=AUTHOR, date=DATE, number='UT-3', status='For information only', facts=[('5', 'national parks'), ('29', 'counties'), (f'{border:,.0f}', 'square miles, with water')],
        legend=[(land, 'Elevation'), road, park, river, lake, town], location=[area], location_text=['Utah and its neighbors.', 'The box is this sheet.'], notes=['Lakes are drawn at an average size. Great Salt Lake is much smaller in dry years.', 'State highways are drawn without their numbers.'], vertical='NAVD 88, in feet',
        sources=['Terrain: USGS 3D Elevation Program. Highways, county and state lines: U.S. Census Bureau, 2024. Parks: National Park Service. Lakes and rivers: Natural Earth.'], revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), STATE, 'UT-3 Utah', scale=2250000)
    return sheet_done(sheet, prj, STATE, 'UT-3', 'utah', out, say)


def rain(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Design rainfall, Utah', EPSG); inch = DATA / 'utah_rain_in.tif'; box = (20000, 4070000, 760000, 4680000); cell = dict(outputBounds=box, xRes=1000, yRes=1000)
    grid = gdal.Warp('/vsimem/u.tif', f'/vsizip/{DATA / "atlas14_sw.zip"}/sw100yr24ha.asc', srcSRS='EPSG:4269', dstSRS=f'EPSG:{EPSG}', resampleAlg='bilinear', srcNodata=-999, dstNodata=-9, outputType=gdal.GDT_Float32, **cell)
    a = grid.ReadAsArray(); a = np.where(a > 0, a / 1000, np.nan); g = counties(DATA / 'utah_rain.gpkg', EPSG, "STATEFP IN ('49','16','56','08','32','04','35')")
    m = gdal.Rasterize('/vsimem/um.tif', gdal.VectorTranslate('/vsimem/u.gpkg', str(g), SQLStatement="SELECT * FROM borders WHERE name = 'Utah'", format='GPKG'), format='GTiff', burnValues=[1], **cell).ReadAsArray() == 1
    v = a[m & ~np.isnan(a)]; say('Utah', v.min(), v.max(), np.percentile(v, [5, 25, 50, 75, 95]), 'missing', int((m & np.isnan(a)).sum())); assert v.min() > 1.2
    d = gdal.GetDriverByName('GTiff').Create(str(inch), grid.RasterXSize, grid.RasterYSize, 1, gdal.GDT_Float32, ['COMPRESS=DEFLATE']); d.SetGeoTransform(grid.GetGeoTransform()); d.SetProjection(grid.GetProjection()); d.GetRasterBand(1).SetNoDataValue(-9); d.GetRasterBand(1).WriteArray(np.where(np.isnan(a), -9, a).astype(np.float32))
    gdal.FillNodata(d.GetRasterBand(1), None, 4, 0); d = None                    # only so that the color reaches the state line; the numbers above are without it
    srs = osr.SpatialReference(); srs.ImportFromEPSG(EPSG); path = DATA / 'utah_rain_lines.gpkg'; path.unlink(missing_ok=True); ds = ogr.GetDriverByName('GPKG').CreateDataSource(str(path)); l = ds.CreateLayer('contours', srs, ogr.wkbLineString)
    l.CreateField(ogr.FieldDefn('id', ogr.OFTInteger)); l.CreateField(ogr.FieldDefn('inches', ogr.OFTReal)); s = gdal.Open(str(inch)); gdal.ContourGenerateEx(s.GetRasterBand(1), l, options=['LEVEL_INTERVAL=0.5', 'ID_FIELD=0', 'ELEV_FIELD=1', 'NODATA=-9']); s = l = ds = None
    r = QgsRasterLayer(str(inch), 'Rain in 24 hours'); edges = [2, 2.5, 3, 3.5, 4, 4.5, 5, 6, 12]
    classes(r, [(e, c, f'Under {e:g} in' if i == 0 else f'Over {edges[-2]:g} in' if e == 12 else f'{edges[i - 1]:g} to {e:g} in') for i, (e, c) in enumerate(zip(edges, COLORS))], 1.0)
    iso = vector(path, 'contours', 'Equal rain'); rules(iso, [('Every inch', 'abs("inches" - round("inches")) < 0.01', line('#0c2c54', 0.28)), ('Every half inch', 'abs("inches" - round("inches")) >= 0.01', line('#3b5f86', 0.1))])
    label(iso, "if(abs(\"inches\" - round(\"inches\")) < 0.01 AND $length > 40000, format_number(\"inches\", 0) || ' in', NULL)", text(5.8, True, color='#0c2c54', width=0.8), along='curved', every=90)
    c = outline(g, 'counties', 'County line', "\"STATEFP\" = '49'", '#6b6b6b', 0.14); label(c, '"NAME"', text(5.8, color='#222222', width=0.8)); b = outline(g, 'borders', 'State line', "name = 'Utah'", '#222222', 0.45); mask = neighbors(g, '250,248,244,190')
    area = vector(g, 'borders', 'States'); area.setRenderer(QgsSingleSymbolRenderer(fill('#e4dfd3', '#7a7466', 0.2))); label(area, '"name"', text(6, color='#555555', halo='#e4dfd3')); load(prj, [b, c, mask, iso, r], [area])
    sheet = Builder(prj, Sheet(title='Design Rainfall', subtitle='100-year, 24-hour rain, Utah', project=PROJECT, author=AUTHOR, date=DATE, number='UT-5', status='For information only', facts=[(f'{v.max():.1f} in', 'most in the state'), (f'{np.median(v):.1f} in', 'middle value'), (f'{v.min():.1f} in', 'least')],
        legend=[r, iso, c, b], location=[area], location_text=['Utah and its neighbors.', 'The box is this sheet.'],
        notes=['A rain this big has a 1% chance of being reached or passed in any year.', 'In the high mountains part of it can fall as snow.', 'Values are for a point. For design, read the value and its confidence limits for the site from NOAA\'s Precipitation Frequency Data Server.'],
        sources=['Rainfall: NOAA Atlas 14, Volume 1, Version 5 (Bonnin et al., 2011). County and state lines: U.S. Census Bureau, 2024.'], revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), STATE, 'UT-5 Design rainfall', scale=2250000)
    return sheet_done(sheet, prj, STATE, 'UT-5', 'utah-design-rainfall', out, say)


def valley(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Land cover, Utah Valley', EPSG); src = DATA / 'valley_nlcd.tif'; gdal.Warp(str(src), str(DATA / 'landcover_utah.tif'), srcSRS='EPSG:5070', dstSRS=f'EPSG:{EPSG}', outputBounds=(404000, 4427000, 464000, 4477000), xRes=30, yRes=30, resampleAlg='near', creationOptions=['COMPRESS=DEFLATE', 'TILED=YES'])
    a = gdal.Open(str(src)).ReadAsArray(); m = a[int((4477000 - VALLEY.yMaximum()) / 30):int((4477000 - VALLEY.yMinimum()) / 30), int((VALLEY.xMinimum() - 404000) / 30):int((VALLEY.xMaximum() - 404000) / 30)]
    n = {k: int((m == k).sum()) for k, *_ in NLCD}; whole = sum(n.values()); say(a.shape, n, 'other', m.size - whole); r = QgsRasterLayer(str(src), 'Land cover'); shown = [(k, c, name) for k, c, name in NLCD if n[k] > whole * 0.0005]
    r.setRenderer(QgsPalettedRasterRenderer(r.dataProvider(), 1, [QgsPalettedRasterRenderer.Class(k, QColor(c), f'{name}, {100 * n[k] / whole:.1f}%') for k, c, name in shown])); shade = hillshade(DATA / 'wasatch_shade.tif', opacity=0.35); shade.setBlendMode(QPainter.CompositionMode.CompositionMode_Multiply)
    g = counties(DATA / 'valley.gpkg', EPSG, "STATEFP = '49'"); town = towns(g, VALLEY_TOWNS); c = outline(g, 'counties', 'County line', '1=1', '#1a1a1a', 0.35, 'dash'); label(c, "\"NAMELSAD\"", text(8, True, color='#333333', width=1.1), priority=2)
    x = DATA / 'valley_extra.gpkg'; extras(x, EPSG, states=('Utah',)); area = states(x); load(prj, [town, c, shade, r], [area])
    sheet = Builder(prj, Sheet(title='Land Cover of Utah Valley', subtitle='Utah County, Utah, 2021', project=PROJECT, author=AUTHOR, date=DATE, number='UT-6', status='For information only',
        facts=[(f'{100 * (n[21] + n[22] + n[23] + n[24]) / whole:.0f}%', 'developed'), (f'{100 * n[11] / whole:.0f}%', 'open water'), (f'{100 * (n[81] + n[82]) / whole:.0f}%', 'crops, hay and pasture')], legend=[r, town, c], location=[area], location_text=['Utah Lake and the cities east of it.', 'The dot is this sheet.'],
        notes=['Each cell is 30 m across. Percentages are of the area on this sheet.', 'Satellites see cover, not ownership or zoning.'], sources=['Land cover: National Land Cover Database 2021, U.S. Geological Survey and the MRLC Consortium. Relief: USGS 3D Elevation Program. County lines: U.S. Census Bureau, 2024. State: Natural Earth.'],
        revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), VALLEY, 'UT-6 Utah Valley', scale=175000)
    return sheet_done(sheet, prj, VALLEY, 'UT-6', 'utah-valley-land-cover', out, say)


def make(say, out):
    relief(say, out); rain(say, out); return valley(say, out)
