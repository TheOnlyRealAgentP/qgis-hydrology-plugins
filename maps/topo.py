"""Sheet 2: the shape of the land at Mount St. Helens, Washington."""
from maps.common import *
from qgis.core import QgsRectangle

SHEET = QgsRectangle(554350, 5109500, 570270, 5122140)
SECTION = [(556600, 5113700), (562250, 5116900), (568300, 5120400)]


def make(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Mount St. Helens topography', 26910); g = DATA / 'helens.gpkg'
    shade, cont = terrain(DATA / 'helens.tif', 'helens', 100, z=1.0); osm(DATA / 'helens.json', g, 26910)
    ft = scaled(DATA / 'helens.tif', DATA / 'helens_ft.tif', FT)
    a = gdal.Open(str(ft)).ReadAsArray(); say(a.min(), a.max())
    shade = hillshade(shade, opacity=0.6)
    land = tint(ft, [(2000, '#9fbf8f'), (3000, '#c9d6a3'), (4000, '#ebe3b9'), (5000, '#e0c795'), (6000, '#c9a582'), (7000, '#d9cfc8'), (8300, '#ffffff')], 'Elevation')
    shade.setBlendMode(QPainter.CompositionMode.CompositionMode_Multiply)
    contour = contours(cont, 500, 100); road = roads(g)
    rules(road, [('Road', "\"class\" NOT IN ('track','path','footway','cycleway','steps','bridleway')", line('#ffffff', 0.45, casing=('#5c5c5c', 0.13))), ('Trail', "\"class\" IN ('path','footway','bridleway','track')", line('#a3261a', 0.24, dash='1.2;0.7'))])
    label(road, '"name"', text(5.6, color='#7a1c12', width=0.7), along=True, distance=0.5, every=90)
    river = vector(g, 'rivers', 'Rivers and streams'); rules(river, [('River', "\"class\" = 'river'", line('#1757ac', 0.4)), ('Stream', "\"class\" <> 'river'", line('#2370cd', 0.16))])
    label(river, '"name"', text(6, italic=True, color='#0e3d7e', width=0.7), along='curved', distance=0.6, every=110)
    water = vector(g, 'water', 'Lakes'); water.setRenderer(QgsSingleSymbolRenderer(fill('#84b9f3', '#1757ac', 0.15))); label(water, 'if($area > 60000, "name", NULL)', text(6.6, italic=True, color='#0e3d7e'))
    r, c = np.unravel_index(np.argmax(a), a.shape); t = gdal.Open(str(ft)).GetGeoTransform(); x = DATA / 'helens_extra.gpkg'
    extras(x, 26910, SECTION, [('Mount St. Helens', t[0] + (c + 0.5) * t[1], t[3] + (r + 0.5) * t[5], float(a.max()))], ('Washington', 'Oregon'))
    cut, ends, curve = section_layers(x); area = states(x)
    top = vector(x, 'spots', 'Highest point'); top.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({'name': 'triangle', 'size': '3.4', 'color': '#b3123a', 'outline_color': '#ffffff', 'outline_width': '0.3'})))
    label(top, "\"name\" || '\\n' || format_number(\"ft\") || ' ft'", text(8.4, True, width=1.1), priority=10)
    peak = points(g, 'Summits', "\"class\" IN ('peak','volcano') AND \"name\" IS NOT NULL", {'name': 'triangle', 'size': '2.2', 'color': '#1a1a1a', 'outline_color': '#ffffff', 'outline_width': '0.25'},
                  "\"name\" || if(\"ele\" IS NOT NULL, '\\n' || format_number(round(to_real(\"ele\") * 3.28084)) || ' ft', '')", text(6.6, True, width=0.9))
    load(prj, [top, ends, cut, peak, road, water, river, contour, shade, land], [area])
    m = a[int((5122600 - SHEET.yMaximum()) / 8):int((5122600 - SHEET.yMinimum()) / 8), int((SHEET.xMinimum() - 553900) / 8):int((SHEET.xMaximum() - 553900) / 8)]
    b = Builder(prj, Sheet(
        title='Topographic Map', subtitle='Mount St. Helens, Skamania County, Washington', project='Terrain mapping examples', author='Harrison Stewart', date='23 December 2026', number='TP-1', status='For information only',
        facts=[(f'{m.max():,.0f} ft', 'highest ground'), (f'{m.min():,.0f} ft', 'lowest'), ('100 ft', 'contour interval')],
        legend=[(land, 'Elevation'), contour, (road, 'Roads and trails'), (river, 'Rivers and streams'), water, peak, top, cut], location=[area], location_text=['Southwest Washington, in the Cascade Range.', 'The dot is this sheet.'], section=(land, curve, "A–A'", 'ft'),
        notes=['Contours come from an 8 m grid, lightly smoothed. Not for design.', 'Trails and roads change after snow and slides. Check before travel.'],
        vertical='NAVD 88, in feet', sources=['Terrain: USGS 3D Elevation Program. Roads, trails, water and summits: © OpenStreetMap contributors (ODbL). States: Natural Earth.'],
        revisions=[('0', '23 Dec 2026', 'First issue')]), SHEET, 'TP-1 Topography', scale=48000)
    say('spare', b.spare, b.map.extent().toString(0)); prj.layoutManager().addLayout(b.layout); b.export(out / 'TP-1-topographic.png', 150)
    view(prj, SHEET); save(prj, DATA / 'TP-1 topography.qgz')
    return b
