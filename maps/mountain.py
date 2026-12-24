"""BY-3: Y Mountain and Rock Canyon, above the BYU campus. UT-4: the trails of Zion Canyon."""
from maps.common import *
from qgis.core import QgsRectangle

EPSG = 26912
Y_BOX, ZION = QgsRectangle(443700, 4450250, 453650, 4458150), QgsRectangle(320350, 4118450, 335600, 4130400)
GREEN = ['#a9c79a', '#cbd8a6', '#ece4ba', '#e2ca9a', '#cda988', '#dcd3cc', '#ffffff']
RED = ['#c9d3a0', '#e6dfb0', '#edcf9d', '#e2b184', '#d39a78', '#e0bfa6', '#f6e9de']


def relief(dem, stem, heights, ramp, step):
    shade, cont = terrain(DATA / dem, stem, step, z=1.0); ft = scaled(DATA / dem, DATA / f'{stem}_ft.tif', FT)
    s = hillshade(shade, opacity=0.62); s.setBlendMode(QPainter.CompositionMode.CompositionMode_Multiply)
    return s, contours(cont, step * 5, step), tint(ft, list(zip(heights, ramp)), 'Elevation'), ft


def water(g):
    river = vector(g, 'rivers', 'Rivers and streams'); rules(river, [('River', "\"class\" = 'river'", line('#1757ac', 0.6)), ('Stream', "\"class\" <> 'river'", line('#2370cd', 0.15))])
    label(river, "if(\"class\" IN ('river', 'stream'), \"name\", NULL)", text(6, italic=True, color='#0e3d7e', width=0.7), along='curved', distance=0.6, every=130)
    lake = vector(g, 'water', 'Lakes'); lake.setRenderer(QgsSingleSymbolRenderer(fill('#84b9f3', '#1757ac', 0.12))); return river, lake


def span(ft, box):
    """Lowest and highest ground on the sheet, in feet."""
    d = gdal.Open(str(ft)); t = d.GetGeoTransform(); a = d.ReadAsArray(int((box.xMinimum() - t[0]) / t[1]), int((box.yMaximum() - t[3]) / t[5]), int(box.width() / t[1]), int(box.height() / t[1])); return float(a.min()), float(a.max())


def summits(g, where='1=1'):
    return points(g, 'Summit', f"\"class\" = 'peak' AND \"name\" IS NOT NULL AND {where}", {'name': 'triangle', 'size': '2.4', 'color': '#1a1a1a', 'outline_color': '#ffffff', 'outline_width': '0.25'},
                  "\"name\" || if(\"ele\" IS NOT NULL, '\\n' || format_number(round(to_real(\"ele\") * 3.28084)) || ' ft', '')", text(6.4, True, width=0.9))


def trail_miles(g, name, exact=True):
    v = vector(g, 'roads', 'x'); return sum(f.geometry().length() for f in v.getFeatures() if f['name'] == name) / 1609.344


def y_mountain(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Y Mountain and Rock Canyon', EPSG); g = DATA / 'provo.gpkg'; osm(DATA / 'provo.json', g, EPSG); x = DATA / 'provo_extra.gpkg'; extras(x, EPSG, [(444250, 4455500), (447600, 4455300), (452900, 4453900)], states=('Utah',))
    shade, cont, land, ft = relief('provo.tif', 'provo', (4500, 5200, 6200, 7400, 8600, 9900, 11100), GREEN, 100); cut, ends, curve = section_layers(x); area = states(x); river, lake = water(g); low, high = span(ft, Y_BOX)
    b = vector(g, 'buildings', 'Building'); b.setRenderer(QgsSingleSymbolRenderer(fill('#8d8d8d')))
    r = vector(g, 'roads', 'Roads and trails')
    rules(r, [('Main road', "\"class\" IN ('trunk', 'primary', 'secondary')", line('#fbd38d', 0.8, casing=('#7a5a24', 0.14))), ('Street', "\"class\" IN ('tertiary', 'residential', 'unclassified')", line('#ffffff', 0.4, casing=('#7d7d7d', 0.1))),
              ('Trail or track', "\"class\" IN ('path', 'track', 'bridleway') OR (\"class\" = 'footway' AND \"name\" ILIKE '%trail%')", line('#a3261a', 0.34, dash='1.4;0.7'))])
    label(r, "CASE WHEN \"class\" IN ('path', 'track', 'bridleway') AND \"name\" NOT ILIKE '%fenced%' THEN \"name\" WHEN \"class\" IN ('trunk', 'primary') THEN coalesce(regexp_replace(\"ref\", ';.*', ''), \"name\") END", text(5.8, color='#7a1c12', width=0.8), along=True, distance=0.5, every=100)
    peak = summits(g, "\"name\" NOT LIKE 'Peak %'"); prj_layers = [ends, cut, peak, r, b, lake, river, cont, shade, land]; load(prj, prj_layers, [area]); say('feet', low, high, 'Y Trail', trail_miles(g, 'Y Trail'), 'Y Mountain Trail', trail_miles(g, 'Y Mountain Trail'))
    sheet = Builder(prj, Sheet(title='Y Mountain and Rock Canyon', subtitle='Provo, Utah County, Utah', project='Utah and BYU maps', author='Harrison Stewart', date='23 December 2026', number='BY-3', status='For information only',
        facts=[(f'{high:,.0f} ft', 'highest ground'), (f'{low:,.0f} ft', 'lowest'), ('100 ft', 'contour interval')], legend=[(land, 'Elevation'), cont, r, river, peak, cut], location=[area], location_text=['The Wasatch Range east of Provo.', 'The dot is this sheet.'], section=(land, curve, "A–A'", 'ft'),
        notes=['Contours come from a 6 m grid, lightly smoothed. Not for design.', 'Trails change. Check before travel.'], vertical='NAVD 88, in feet',
        sources=['Terrain: USGS 3D Elevation Program. Roads, trails, water and summits: © OpenStreetMap contributors (ODbL). State: Natural Earth.'], revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), Y_BOX, 'BY-3 Y Mountain', scale=30000)
    return sheet_done(sheet, prj, Y_BOX, 'BY-3', 'Y-Mountain', out, say)


def zion(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Zion Canyon trails', EPSG); g = DATA / 'zion.gpkg'; osm(DATA / 'zion.json', g, EPSG); x = DATA / 'zion_extra.gpkg'; extras(x, EPSG, states=('Utah',))
    shade, cont, land, ft = relief('zion.tif', 'zion', (3800, 4500, 5200, 5900, 6500, 7100, 7800), RED, 200); area = states(x); river, lake = water(g); low, high = span(ft, ZION)
    r = vector(g, 'roads', 'Roads and trails'); closed = "coalesce(\"name\", '') ILIKE '%closed%'"
    rules(r, [('Highway', "\"class\" IN ('primary', 'secondary')", line('#fbd38d', 0.9, casing=('#7a5a24', 0.16))), ('Local road', "\"class\" IN ('tertiary', 'residential', 'unclassified')", line('#ffffff', 0.45, casing=('#6d6d6d', 0.11))),
              ('Trail', f"\"class\" IN ('path', 'footway', 'bridleway', 'steps') AND \"name\" IS NOT NULL AND NOT {closed}", line('#8c1d8a', 0.6, casing=('#ffffff', 0.15))), ('Trail, closed', closed, line('#777777', 0.45, dash='1.2;0.9', casing=('#ffffff', 0.1))),
              ('Other path or track', "\"class\" IN ('path', 'track')", line('#7a5230', 0.22, dash='1.2;0.7'))])
    label(r, "CASE WHEN \"class\" IN ('primary', 'secondary') THEN 'Utah ' || regexp_replace(regexp_replace(\"ref\", ';.*', ''), '^[A-Z]+ ', '') WHEN \"class\" IN ('path', 'footway', 'bridleway') THEN regexp_replace(\"name\", ' - Closed.*', ' (closed)') END", text(6.2, True, color='#5e105c', width=0.9), along=True, distance=0.6, every=110)
    peak = summits(g); view_ = points(g, 'Viewpoint', "\"class\" = 'viewpoint' AND \"name\" IS NOT NULL AND \"name\" NOT IN ('Pullout', 'Observation Point')", {'name': 'circle', 'size': '2.2', 'color': '#ffffff', 'outline_color': '#8c1d8a', 'outline_width': '0.5'}, '"name"', text(6, color='#5e105c', width=0.9))
    b = vector(g, 'buildings', 'Building'); b.setRenderer(QgsSingleSymbolRenderer(fill('#4a4a4a'))); load(prj, [peak, view_, r, b, lake, river, cont, shade, land], [area]); say('feet', low, high)
    sheet = Builder(prj, Sheet(title='Zion Canyon Trails', subtitle='Zion National Park, Washington County, Utah', project='Utah and BYU maps', author='Harrison Stewart', date='23 December 2026', number='UT-4', status='For information only',
        facts=[(f'{high:,.0f} ft', 'highest ground'), (f'{low:,.0f} ft', 'lowest'), ('200 ft', 'contour interval')], legend=[(land, 'Elevation'), cont, r, view_, peak, river], location=[area], location_text=['Southwest Utah.', 'The dot is this sheet.'],
        notes=['Trails open and close after rockfall and floods. Ask the park before you go.', 'Contours come from an 8 m grid, lightly smoothed: cliffs are steeper than they look. Not for navigation.'], vertical='NAVD 88, in feet',
        sources=['Terrain: USGS 3D Elevation Program. Roads, trails, water, summits and viewpoints: © OpenStreetMap contributors (ODbL). State: Natural Earth.'], revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), ZION, 'UT-4 Zion Canyon', scale=48000)
    return sheet_done(sheet, prj, ZION, 'UT-4', 'zion-canyon', out, say)


def make(say, out):
    y_mountain(say, out); return zion(say, out)
