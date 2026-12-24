"""Sheet 3: the sea floor of Monterey Canyon, California."""
from maps.common import *
from qgis.core import QgsRectangle

SHEET = QgsRectangle(577000, 4049300, 616800, 4080900)
SECTION = [(579500, 4076500), (590500, 4062000), (598000, 4056500)]


def make(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Monterey Canyon bathymetry', 26910); g = DATA / 'monterey.gpkg'
    shade, cont = terrain(DATA / 'monterey.tif', 'monterey', 50, unit=1.0, z=2.5); osm(DATA / 'monterey.json', g, 26910)
    a = gdal.Open(str(DATA / 'monterey.tif')).ReadAsArray(); say(a.min(), a.max())
    sea = scaled(DATA / 'monterey.tif', DATA / 'monterey_m.tif', 1)
    shade = hillshade(shade, opacity=0.55); shade.setBlendMode(QPainter.CompositionMode.CompositionMode_Multiply)
    depth = tint(sea, [(-2000, '#08244a'), (-1500, '#0e3d7e'), (-1000, '#1b64be'), (-500, '#519ced'), (-200, '#84b9f3'), (-100, '#b6d5f8'), (0, '#e3f0fd')], 'Depth', unit='m')
    land = QgsRasterLayer(str(sea), 'Land'); s = QgsColorRampShader(-9999, 9999); s.setColorRampType(QgsColorRampShader.Type.Discrete)
    s.setColorRampItemList([QgsColorRampShader.ColorRampItem(0, QColor(255, 255, 255, 0), 'Sea'), QgsColorRampShader.ColorRampItem(float('inf'), QColor('#efe9da'), 'Land')])
    shader = QgsRasterShader(); shader.setRasterShaderFunction(s); land.setRenderer(QgsSingleBandPseudoColorRenderer(land.dataProvider(), 1, shader))
    contour = contours(cont, 250, 50, 'm', '#0b2f63', '#3f6ea8', '#08244a', where='"ft" < 0')
    coast = vector(cont, 'contours', 'Coast'); rules(coast, [('Shoreline (0 m)', '"ft" = 0', line('#3b3424', 0.35))])
    road = vector(g, 'roads', 'Highways'); road.setRenderer(QgsSingleSymbolRenderer(line('#fbd38d', 0.5, casing=('#7a5a24', 0.13))))
    town = points(g, 'Towns', "\"class\" IN ('city','town')", {'size': '1.7', 'color': '#ffffff', 'outline_color': '#1a1a1a', 'outline_width': '0.35'}, '"name"', text(7, True, width=0.9))
    x = DATA / 'monterey_extra.gpkg'; extras(x, 26910, SECTION, states=('California', 'Nevada')); cut, ends, curve = section_layers(x); area = states(x)
    load(prj, [ends, cut, town, road, coast, contour, shade, land, depth], [area])
    y, x = slice(int((4082000 - SHEET.yMaximum()) / 30), int((4082000 - SHEET.yMinimum()) / 30)), slice(int((SHEET.xMinimum() - 575994) / 30), int((SHEET.xMaximum() - 575994) / 30)); m = a[y, x]
    b = Builder(prj, Sheet(
        title='Bathymetric Map', subtitle='Monterey Canyon, Monterey Bay, California', project='Sea floor mapping examples', author='Harrison Stewart', date='23 December 2026', number='BA-1', status='For information only',
        facts=[(f'{-m.min():,.0f} m', 'deepest point on the sheet'), (f'{(m < 0).mean() * 100:.0f}%', 'of the sheet is sea'), ('50 m', 'contour interval')],
        legend=[depth, (contour, 'Depth contours'), coast, (road, 'Highways'), town, cut], location=[area], location_text=['Central California coast.', 'The dot is this sheet.'], section=(depth, curve, "A–A'", 'm'),
        notes=['NOT FOR NAVIGATION.', 'Depths come from a mosaic of surveys made at different times, resampled to 30 m.', 'Shading is lit from several directions with heights stretched 2.5 times.'],
        vertical='mixed survey datums, near mean sea level, in meters', sources=['Sea floor and land: NOAA National Centers for Environmental Information, coastal elevation mosaic. Roads and towns: © OpenStreetMap contributors (ODbL). States: Natural Earth.'],
        revisions=[('0', '23 Dec 2026', 'First issue')]), SHEET, 'BA-1 Bathymetry', scale=120000, feet=False)
    say('spare', b.spare, b.map.extent().toString(0)); prj.layoutManager().addLayout(b.layout); b.export(out / 'BA-1-bathymetric.png', 150)
    view(prj, SHEET); save(prj, DATA / 'BA-1 bathymetry.qgz')
    return b
