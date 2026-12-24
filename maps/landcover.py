"""LC-1: land cover from the National Land Cover Database, with the area of each class."""
from maps.common import *
from qgis.core import QgsRectangle, QgsPalettedRasterRenderer

BOX = QgsRectangle(262600, 2211200, 327360, 2263880)
NLCD = [(11, '#466b9f', 'Open water'), (21, '#dec5c5', 'Developed, open space'), (22, '#d99282', 'Developed, low'), (23, '#eb0000', 'Developed, medium'), (24, '#ab0000', 'Developed, high'), (31, '#b3ac9f', 'Bare ground'),
        (41, '#68ab5f', 'Deciduous forest'), (42, '#1c5f2c', 'Evergreen forest'), (43, '#b5c58f', 'Mixed forest'), (52, '#ccb879', 'Shrub'), (71, '#dfdfc2', 'Grassland'), (81, '#dcd939', 'Hay and pasture'),
        (82, '#ab6c28', 'Crops'), (90, '#b8d9eb', 'Woody wetland'), (95, '#6c9fb8', 'Marsh')]


def make(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Land cover', 5070); src = DATA / 'nlcd.tif'; gdal.Translate(str(src), str(DATA / 'landcover.tif'), creationOptions=['COMPRESS=DEFLATE', 'TILED=YES'], outputSRS='EPSG:5070')
    a = gdal.Open(str(src)).ReadAsArray(); t = gdal.Open(str(src)).GetGeoTransform()
    m = a[int((t[3] - BOX.yMaximum()) / 30):int((t[3] - BOX.yMinimum()) / 30), int((BOX.xMinimum() - t[0]) / 30):int((BOX.xMaximum() - t[0]) / 30)]; n = {k: int((m == k).sum()) for k, *_ in NLCD}; whole = sum(n.values()); say(a.shape, t, n)
    r = QgsRasterLayer(str(src), 'Land cover'); shown = [(k, c, name) for k, c, name in NLCD if n[k] > whole * 0.0005]
    r.setRenderer(QgsPalettedRasterRenderer(r.dataProvider(), 1, [QgsPalettedRasterRenderer.Class(k, QColor(c), f'{name}, {100 * n[k] / whole:.1f}%') for k, c, name in shown]))
    g = counties(DATA / 'landcover.gpkg', 5070, "STATEFP IN ('19','27','55')")
    c = vector(g, 'counties', 'County line'); c.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#1a1a1a', 'outline_width': '0.4', 'outline_style': 'dash'}))); label(c, "\"NAMELSAD\" || ', ' || \"STUSPS\"", text(9, True, width=1.2))
    names = [f['NAME'] for f in c.getFeatures(BOX)]; say(names)
    s = vector(g, 'borders', 'States'); s.setRenderer(QgsSingleSymbolRenderer(fill('#e4dfd3', '#7a7466', 0.2))); label(s, '"name"', text(6, color='#555555', halo='#e4dfd3'))
    load(prj, [c, r], [s]); crops = 100 * n[82] / whole; forest = 100 * (n[41] + n[42] + n[43]) / whole; grass = 100 * (n[71] + n[81]) / whole
    b = Builder(prj, Sheet(title='Land Cover', subtitle='Northeast Iowa, 2021', project='Environmental mapping examples', author='Harrison Stewart', date='23 December 2026', number='LC-1', status='For information only',
        facts=[(f'{crops:.0f}%', 'crops'), (f'{forest:.0f}%', 'forest'), (f'{grass:.0f}%', 'pasture and grass')], legend=[r, c], location=[s], location_text=['Iowa, Minnesota and Wisconsin.', 'The box is this sheet.'],
        notes=['Each cell is 30 m across. Percentages are of the area on this sheet.', 'Satellites see cover, not ownership or zoning.'],
        sources=['Land cover: National Land Cover Database 2021, U.S. Geological Survey and the MRLC Consortium. County lines: U.S. Census Bureau, 2024.'], revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), BOX, 'LC-1 Land cover', scale=200000)
    return sheet_done(b, prj, BOX, 'LC-1', 'land-cover', out, say)
