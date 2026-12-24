"""RF-1: the rain a drainage design has to carry: 24 hours, 1% chance in a year."""
from maps.common import *
from qgis.core import QgsRectangle

BOX = QgsRectangle(222000, 215000, 869000, 742000)
COLORS = ['#f2f0ea', '#dbe9f2', '#b9d7ea', '#8dbfe0', '#5fa2d0', '#3b82bd', '#23629f', '#15457a', '#0c2c54']


def make(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Design rainfall, Wisconsin', 3071); inch = DATA / 'rain100_in.tif'; asc = f'/vsizip/{DATA / "atlas14.zip"}/mw100yr24ha.asc'
    grid = gdal.Warp('/vsimem/r.tif', asc, srcSRS='EPSG:4269', dstSRS='EPSG:3071', outputBounds=(200000, 190000, 890000, 765000), xRes=1000, yRes=1000, resampleAlg='bilinear', srcNodata=-9, dstNodata=-9, outputType=gdal.GDT_Float32)
    a = grid.ReadAsArray(); a = np.where(a > 0, a / 1000, np.nan); say('inches', np.nanmin(a), np.nanmax(a))
    d = gdal.GetDriverByName('GTiff').Create(str(inch), grid.RasterXSize, grid.RasterYSize, 1, gdal.GDT_Float32, ['COMPRESS=DEFLATE']); d.SetGeoTransform(grid.GetGeoTransform()); d.SetProjection(grid.GetProjection())
    d.GetRasterBand(1).SetNoDataValue(-9); d.GetRasterBand(1).WriteArray(np.where(np.isnan(a), -9, a).astype(np.float32)); d = None
    srs = osr.SpatialReference(); srs.ImportFromEPSG(3071); path = DATA / 'rain100_lines.gpkg'; path.unlink(missing_ok=True); ds = ogr.GetDriverByName('GPKG').CreateDataSource(str(path)); l = ds.CreateLayer('contours', srs, ogr.wkbLineString)
    l.CreateField(ogr.FieldDefn('id', ogr.OFTInteger)); l.CreateField(ogr.FieldDefn('inches', ogr.OFTReal)); s = gdal.Open(str(inch)); gdal.ContourGenerateEx(s.GetRasterBand(1), l, options=['LEVEL_INTERVAL=0.25', 'ID_FIELD=0', 'ELEV_FIELD=1', 'NODATA=-9']); s = l = ds = None
    g = counties(DATA / 'wisconsin.gpkg', 3071, "STATEFP IN ('55','27','19','17','26')")
    m = gdal.Rasterize('/vsimem/m.tif', gdal.VectorTranslate('/vsimem/w.gpkg', str(g), SQLStatement="SELECT * FROM borders WHERE name = 'Wisconsin'", format='GPKG'), format='GTiff', outputBounds=(200000, 190000, 890000, 765000), xRes=1000, yRes=1000, burnValues=[1]).ReadAsArray() == 1
    v = a[m & ~np.isnan(a)]; say('Wisconsin', v.min(), v.max(), np.median(v))
    rain = QgsRasterLayer(str(inch), 'Rain in 24 hours'); edges = [5, 5.5, 6, 6.5, 7, 7.5, 8, 8.5, 12]
    classes(rain, [(e, c, f'Under {e:g} in' if i == 0 else f'Over {edges[-2]:g} in' if e == 12 else f'{edges[i - 1]:g} to {e:g} in') for i, (e, c) in enumerate(zip(edges, COLORS))], 1.0)
    iso = vector(path, 'contours', 'Equal rain'); rules(iso, [('Every inch', 'abs("inches" - round("inches")) < 0.01', line('#0c2c54', 0.32)), ('Every quarter inch', 'abs("inches" - round("inches")) >= 0.01', line('#3b5f86', 0.1))])
    label(iso, 'if(abs("inches" * 2 - round("inches" * 2)) < 0.01, format_number("inches", 1) || \' in\', NULL)', text(6, True, color='#0c2c54', width=0.8), along='curved', every=70)
    mask = vector(g, 'borders', 'Other states'); mask.setSubsetString("name <> 'Wisconsin'"); mask.setRenderer(QgsSingleSymbolRenderer(fill('255,255,255,150')))
    c = vector(g, 'counties', 'County line'); c.setSubsetString("\"STATEFP\" = '55'"); c.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#6b6b6b', 'outline_width': '0.12'}))); label(c, '"NAME"', text(5.2, color='#222222', width=0.7))
    s = vector(g, 'borders', 'State line'); s.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#222222', 'outline_width': '0.45'})))
    load(prj, [s, c, mask, iso, rain])
    b = Builder(prj, Sheet(title='Design Rainfall', subtitle='100-year, 24-hour rain, Wisconsin', project='Drainage design examples', author='Harrison Stewart', date='23 December 2026', number='RF-1', status='For information only',
        facts=[(f'{v.max():.1f} in', 'most in the state'), (f'{np.median(v):.1f} in', 'middle value'), (f'{v.min():.1f} in', 'least')], legend=[rain, iso, c, s],
        notes=['A rain this big has a 1% chance of being reached or passed in any year.', 'Values are for a point. Reduce them for large drainage areas.', 'For design, read the value and its confidence limits for the site from NOAA\'s Precipitation Frequency Data Server.'],
        sources=['Rainfall: NOAA Atlas 14, Volume 8, Version 2 (Perica et al., 2013). County and state lines: U.S. Census Bureau, 2024.'], revisions=[('0', '23 Dec 2026', 'First issue')]), BOX, 'RF-1 Design rainfall', scale=2000000)
    return sheet_done(b, prj, BOX, 'RF-1', 'design-rainfall', out, say)
