"""UT-1: which Utah counties grew, 2020 to 2024. UT-2: earthquakes and faults along the Wasatch Front."""
import csv

from maps.common import *
from maps.quakes import AGES, SIZES, data as quake_data
from qgis.core import QgsNullSymbolRenderer, QgsRectangle

EPSG, STATE = 26912, QgsRectangle(66000, 4080000, 710000, 4668000)
FRONT = QgsRectangle(293000, 4401500, 535000, 4599000)
PROJECT, AUTHOR, DATE = 'Utah and BYU maps', 'Harrison Stewart', '23 December 2026'


def growth(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Population change in Utah', EPSG); g = counties(DATA / 'utah.gpkg', EPSG, "STATEFP IN ('49','16','56','08','32','04','35')")
    rows = {r['STATE'] + r['COUNTY']: r for r in csv.DictReader(open(DATA / 'population.csv', encoding='latin-1')) if r['SUMLEV'] == '050' and r['STATE'] == '49'}
    ds = ogr.Open(str(g), 1); l = ds.GetLayer('counties'); l.CreateField(ogr.FieldDefn('people', ogr.OFTInteger)); l.CreateField(ogr.FieldDefn('change', ogr.OFTReal)); every = []
    l.StartTransaction()
    for f in l:
        r = rows.get(f['GEOID'])
        if r:
            a, b = int(r['ESTIMATESBASE2020']), int(r['POPESTIMATE2024']); f['people'], f['change'] = b, 100 * (b - a) / a; every.append((100 * (b - a) / a, f['NAME'], b)); l.SetFeature(f)
    l.CommitTransaction(); f = l = ds = None; every.sort(reverse=True); say(len(every), every[:3], every[-3:]); assert len(every) == 29
    a, b = (sum(int(r[k]) for r in rows.values()) for k in ('ESTIMATESBASE2020', 'POPESTIMATE2024'))
    c = vector(g, 'counties', 'Change in population'); c.setSubsetString("\"STATEFP\" = '49'")
    steps = [(-99, -1, '#d8b365', 'Lost more than 1%'), (-1, 1, '#f5f2ea', 'Within 1%'), (1, 4, '#cfe8e2', 'Gained 1 to 4%'), (4, 8, '#8fcabf', 'Gained 4 to 8%'), (8, 12, '#4fa79c', 'Gained 8 to 12%'), (12, 999, '#01665e', 'Gained more than 12%')]
    rules(c, [(name, f'"change" >= {x} AND "change" < {y}', fill(color, '#ffffff', 0.25)) for x, y, color, name in steps])
    label(c, """concat('<b>', "NAME", '</b> ', if("change" > 0, '+', ''), format_number("change", 1), '%<br><span style="font-size:5.4pt">', format_number("people"), '</span>')""", text(7, color='#1a1a1a', width=0.9))
    s = c.labeling().settings(); f = s.format(); f.setAllowHtmlFormatting(True); s.setFormat(f); s.placement = Qgis.LabelPlacement.Horizontal; s.fitInPolygonOnly = False; c.setLabeling(QgsVectorLayerSimpleLabeling(s))
    n = vector(g, 'counties', 'Other states, counties'); n.setSubsetString("\"STATEFP\" <> '49'"); n.setRenderer(QgsSingleSymbolRenderer(fill('#efece5', '#ddd8cc', 0.12)))
    b2 = vector(g, 'borders', 'State line'); b2.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#4a4a4a', 'outline_width': '0.4'})))
    label(b2, "if(\"name\" <> 'Utah', upper(\"name\"), NULL)", text(7, color='#8a8478', halo='#efece5', spacing=0.8))
    land = vector(g, 'borders', 'States'); land.setRenderer(QgsSingleSymbolRenderer(fill('#e4dfd3', '#7a7466', 0.2))); label(land, '"name"', text(6, color='#555555', halo='#e4dfd3'))
    load(prj, [b2, c, n], [land]); up = sum(x[0] > 0 for x in every)
    sheet = Builder(prj, Sheet(title='Population Change in Utah', subtitle='By county, April 2020 to July 2024', project=PROJECT, author=AUTHOR, date=DATE, number='UT-1', status='For information only',
        facts=[(f'{100 * (b - a) / a:+.1f}%', f'whole state, now {b / 1e6:.2f} million'), (f'{up} of 29', 'counties gained people'), (f'{every[0][0]:+.0f}%', f'{every[0][1]} County, the fastest')], legend=[c, b2], location=[land], location_text=['Utah and its neighbors.', 'The box is this sheet.'],
        notes=['Change is from the April 2020 estimates base to the July 2024 estimate, in percent of the 2020 number. The small number is the 2024 estimate.', 'A small county can change by many percent with few people.'],
        sources=['Population: U.S. Census Bureau, County Population Totals 2020–2024 (Vintage 2024). Outlines: Census Bureau cartographic boundary files, 2024.'], revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), STATE, 'UT-1 Population change', scale=2250000)
    return sheet_done(sheet, prj, STATE, 'UT-1', 'utah-population-change', out, say)


def fault_names(g):
    """One smooth line beside every section of the Wasatch fault, only to carry its name: the mapped traces are too short and too crooked for it."""
    ds = ogr.GetDriverByName('GPKG').Open(str(g), 1); src = ds.GetLayer('faults'); src.SetAttributeFilter("fault_name = 'Wasatch fault zone' AND age = 'latest Quaternary'"); found = {}
    for f in src:
        for part in f.GetGeometryRef():
            found.setdefault(f['section_name'].replace(' section', ''), []).extend(part.GetPoints())
    src.SetAttributeFilter(None); l = ds.CreateLayer('fault_names', src.GetSpatialRef(), ogr.wkbLineString); l.CreateField(ogr.FieldDefn('name', ogr.OFTString))
    for name, pts in found.items():
        p = np.array([q[:2] for q in pts]); k = np.arange(p[:, 1].min(), p[:, 1].max(), 6000); mid = [(p[(p[:, 1] >= y) & (p[:, 1] < y + 6000), 0], y + 3000) for y in k]; mid = [(x.min(), y) for x, y in mid if len(x)]
        if len(mid) < 4:
            continue
        x, y = np.array(mid).T; x = np.convolve(np.pad(x, 2, 'edge'), np.ones(5) / 5, 'valid') - 2600; q = ogr.Geometry(ogr.wkbLineString)
        for a, b in zip(x, y):
            q.AddPoint_2D(float(a), float(b))
        f = ogr.Feature(l.GetLayerDefn()); f['name'] = 'Wasatch fault, ' + name; f.SetGeometry(q); l.CreateFeature(f)
    f = l = src = ds = None


def front(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Wasatch Front earthquakes', EPSG); g = DATA / 'wasatch.gpkg'; quake_data(g, say); fault_names(g); ground = DATA / 'wasatch_shade.tif'
    seg = vector(g, 'faults', 'Last movement of fault'); rules(seg, [(n, e, line(c, w * 1.5)) for n, c, w, e in AGES[1:]])                # nothing here has broken the ground in the last 150 years
    names = vector(g, 'fault_names', 'Fault names'); names.setRenderer(QgsNullSymbolRenderer()); label(names, '"name"', text(6.6, True, italic=True, color='#7a3208', width=1), along='curved', priority=10)
    label(seg, "CASE WHEN \"fault_name\" ILIKE 'wasatch%' THEN NULL WHEN $length > 25000 THEN regexp_replace(\"fault_name\", ' \\\\(.*', '') END", text(6, italic=True, color='#7a3208', width=0.9), along='curved', distance=0.8, every=140)
    q = vector(g, 'quakes', 'Earthquake, by magnitude')
    rules(q, [(f'{a} to {b}' if b < 7 else f'{a} and over', f'"mag" >= {a} AND "mag" < {b}', QgsMarkerSymbol.createSimple({'name': 'circle', 'size': str(z * 1.25), 'color': '31,95,139,150' if a < 5 else '18,60,90,190', 'outline_color': '#ffffff', 'outline_width': '0.15'})) for a, b, z in SIZES if a < 6])
    inside = [(f['mag'], f['day'], f['place']) for f in q.getFeatures(FRONT)]; inside.sort(reverse=True); say(len(inside), inside[:5]); big = {d for m, d, _ in inside if m >= 4.8}
    label(q, 'if("day" IN (%s) AND "mag" >= 4.8, \'M \' || format_number("mag", 1) || \', \' || left("day", 4), NULL)' % ','.join(f"'{d}'" for d in big), text(6.6, True, '#123c5a', width=1.1), priority=9)
    c = vector(g, 'cities', 'City'); c.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({'name': 'square', 'size': '2', 'color': '#1a1a1a', 'outline_color': '#ffffff', 'outline_width': '0.25'})))
    s = QgsPalLayerSettings(); s.fieldName = 'name'; s.setFormat(text(8, True, width=1.1)); s.placement = Qgis.LabelPlacement.OrderedPositionsAroundPoint; s.dist = 1.2; s.priority = 10; c.setLabeling(QgsVectorLayerSimpleLabeling(s)); c.setLabelsEnabled(True)
    base = vector(g, 'counties', 'County line'); base.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#a59f92', 'outline_width': '0.2'}))); label(base, 'upper("NAME")', text(6, color='#8a8478', width=0.7, spacing=0.6), priority=1)
    st = vector(g, 'borders', 'State line'); st.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#555555', 'outline_width': '0.45'})))
    land = vector(g, 'borders', 'States'); land.setRenderer(QgsSingleSymbolRenderer(fill('#f4f1ea', '#7a7466', 0.2))); label(land, '"name"', text(6, color='#555555', halo='#f4f1ea'))
    back = [hillshade(ground, opacity=0.4)] if ground.exists() else []
    load(prj, [c, q, names, seg, st, base, *back], [land]); m, day, place = inside[0]
    sheet = Builder(prj, Sheet(title='Wasatch Front Earthquakes and Faults', subtitle='Northern Utah, 1962 to 2026', project=PROJECT, author=AUTHOR, date=DATE, number='UT-2', status='For information only',
        facts=[(f'{len(inside)}', 'earthquakes of magnitude 3 or more'), (f'{sum(x[0] >= 4 for x in inside)}', 'of magnitude 4 or more'), (f'M {m:.1f}', f'the largest, {day[:4]}')], legend=[q, seg, c, st, base], location=[land], location_text=['Northern Utah.', 'The box is this sheet.'],
        notes=['Faults are colored by the years since their last large earthquake, as far as it is known.', 'Quarry blasts are left out. Small earthquakes before about 1980 are missing where there were few instruments.', 'A fault that is not shown is not proof that there is none. Do not use this sheet for site studies.'],
        sources=['Earthquakes: ANSS Comprehensive Catalog, U.S. Geological Survey, read December 2026. Faults: Quaternary Fault and Fold Database, U.S. Geological Survey, 2020.' + (' Relief: USGS 3D Elevation Program.' if back else '') + ' County lines: U.S. Census Bureau, 2024.'],
        revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), FRONT, 'UT-2 Wasatch Front', scale=750000)
    return sheet_done(sheet, prj, FRONT, 'UT-2', 'wasatch-front', out, say)


def make(say, out):
    growth(say, out); return front(say, out)
