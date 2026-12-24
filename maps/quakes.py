"""EQ-1: earthquakes since 1962 and the faults that have moved in the last 2.6 million years, around the Wasatch Front."""
import csv

from maps.common import *
from qgis.core import QgsRectangle

BOX = QgsRectangle(20000, 4041000, 829000, 4699000)
AGES = [('Less than 150 years', '#b3123a', 0.55, "\"age\" ILIKE '%historic%' OR \"age\" ILIKE '%150%'"), ('Less than 15,000 years', '#d9601a', 0.42, "\"age\" ILIKE 'latest quaternary%' OR \"age\" ILIKE '%15,000%' OR \"age\" ILIKE '%15 ka%'"),
        ('Less than 130,000 years', '#a8791c', 0.28, "\"age\" ILIKE 'late quaternary%' OR \"age\" ILIKE '%130,000%' OR \"age\" ILIKE '%130 ka%'"), ('Less than 2.6 million', '#8a8a8a', 0.16, 'ELSE')]
SIZES = [(3, 4, 1.1), (4, 5, 2.2), (5, 6, 3.8), (6, 8, 6.0)]


def data(g, say):
    from collections import Counter
    counties(g, 26912, "STATEFP IN ('49','16','56','08','32','04','30','35')")
    gdal.VectorTranslate(str(g), f'/vsizip/{DATA / "faults.zip"}/GDB/Qfaults_2020_WGS84.gdb', format='GPKG', accessMode='update', layerName='faults', dstSRS='EPSG:26912', spatFilter=(-116.5, 36.3, -106.2, 43.0),
                         simplifyTolerance=0.0004, geometryType='PROMOTE_TO_MULTI', SQLStatement='SELECT fault_name, section_name, age, slip_rate, slip_sense, total_fault_length FROM Qfaults_2020').Close()
    to, ll = osr.SpatialReference(), osr.SpatialReference(); to.ImportFromEPSG(26912); ll.ImportFromEPSG(4326)
    for s in (to, ll):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    t = osr.CoordinateTransformation(ll, to); ds = ogr.GetDriverByName('GPKG').Open(str(g), 1); say(Counter(f['age'] for f in ds.GetLayer('faults')).most_common(12))
    l = ds.CreateLayer('quakes', to, ogr.wkbPoint); rows = []
    for n, k in (('mag', ogr.OFTReal), ('day', ogr.OFTString), ('place', ogr.OFTString), ('depth', ogr.OFTReal)):
        l.CreateField(ogr.FieldDefn(n, k))
    l.StartTransaction()
    for r in csv.DictReader(open(DATA / 'quakes.csv')):
        x, y = t.TransformPoint(float(r['longitude']), float(r['latitude']))[:2]
        f = ogr.Feature(l.GetLayerDefn()); f['mag'], f['day'], f['place'] = float(r['mag']), r['time'][:10], r['place']; f.SetGeometry(ogr.CreateGeometryFromWkt(f'POINT({x} {y})')); l.CreateFeature(f)
        if BOX.contains(x, y):
            rows.append((float(r['mag']), r['time'][:10], r['place']))
    l.CommitTransaction(); f = l = None
    cities = ds.CreateLayer('cities', to, ogr.wkbPoint); cities.CreateField(ogr.FieldDefn('name', ogr.OFTString))
    for n, lat, lon in (('Salt Lake City', 40.7608, -111.8910), ('Provo', 40.2338, -111.6585), ('Ogden', 41.2230, -111.9738), ('Logan', 41.7370, -111.8338), ('St. George', 37.0965, -113.5684), ('Cedar City', 37.6775, -113.0619), ('Moab', 38.5733, -109.5498),
                        ('Vernal', 40.4555, -109.5287), ('Pocatello', 42.8713, -112.4455), ('Richfield', 38.7725, -112.0841), ('Price', 39.5994, -110.8107), ('Grand Junction', 39.0639, -108.5506), ('Rock Springs', 41.5875, -109.2029), ('Wendover', 40.7372, -114.0375), ('Ely', 39.2533, -114.8742)):
        x, y = t.TransformPoint(lon, lat)[:2]; f = ogr.Feature(cities.GetLayerDefn()); f['name'] = n; f.SetGeometry(ogr.CreateGeometryFromWkt(f'POINT({x} {y})')); cities.CreateFeature(f)
    f = cities = ds = None
    return sorted(rows, reverse=True)


def make(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Earthquakes and faults', 26912); g = DATA / 'quakes.gpkg'; rows = data(g, say); say(len(rows), rows[:6])
    st = vector(g, 'borders', 'State line'); st.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#555555', 'outline_width': '0.35'})))
    land = vector(g, 'borders', 'States'); land.setRenderer(QgsSingleSymbolRenderer(fill('#f4f1ea', '#7a7466', 0.2))); label(land, '"name"', text(6, color='#555555', halo='#f4f1ea'))
    base = vector(g, 'counties', 'County line'); base.setRenderer(QgsSingleSymbolRenderer(fill('#f6f4ee', '#d8d3c6', 0.12)))
    f = vector(g, 'faults', 'Last movement of fault'); rules(f, [(n, e, line(c, w)) for n, c, w, e in AGES])
    q = vector(g, 'quakes', 'Earthquake, by magnitude')
    rules(q, [(f'{a} to {b}' if b < 7 else f'{a} and over', f'"mag" >= {a} AND "mag" < {b}', QgsMarkerSymbol.createSimple({'name': 'circle', 'size': str(z), 'color': '31,95,139,130' if a < 5 else '18,60,90,170', 'outline_color': '#ffffff', 'outline_width': '0.12'})) for a, b, z in SIZES])
    big = {r[1] for r in rows if r[0] >= 5.6}
    label(q, 'if("day" IN (%s) AND "mag" >= 5.6, \'M \' || format_number("mag", 1) || \', \' || left("day", 4), NULL)' % ','.join(f"'{d}'" for d in big), text(6, True, '#123c5a', width=1), priority=9)
    c = vector(g, 'cities', 'City'); c.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({'name': 'square', 'size': '1.7', 'color': '#1a1a1a', 'outline_color': '#ffffff', 'outline_width': '0.25'})))
    s = QgsPalLayerSettings(); s.fieldName = 'name'; s.setFormat(text(6.4, True, width=1)); s.placement = Qgis.LabelPlacement.OrderedPositionsAroundPoint; s.dist = 1; s.priority = 10; c.setLabeling(QgsVectorLayerSimpleLabeling(s)); c.setLabelsEnabled(True)
    load(prj, [c, q, f, st, base], [land]); five = sum(r[0] >= 5 for r in rows)
    b = Builder(prj, Sheet(title='Earthquakes and Active Faults', subtitle='Utah and neighboring states, 1962 to 2026', project='Geologic hazard mapping examples', author='Harrison Stewart', date='23 December 2026', number='EQ-1', status='For information only',
        facts=[(f'{len(rows):,}', 'earthquakes of magnitude 3 or more'), (f'{five}', 'of magnitude 5 or more'), (f'M {rows[0][0]:.1f}', f'the largest, {rows[0][1][:4]}')], legend=[q, f, c, st], location=[land], location_text=['Utah and its neighbors.', 'The box is this sheet.'],
        notes=['Faults are colored by the years since their last large earthquake, as far as it is known.', 'Quarry blasts are left out. Small earthquakes before about 1980 are missing where there were few instruments.', 'A fault that is not shown is not proof that there is none. Do not use this sheet for site studies.'],
        sources=['Earthquakes: ANSS Comprehensive Catalog, U.S. Geological Survey, read December 2026. Faults: Quaternary Fault and Fold Database, U.S. Geological Survey, 2020. County lines: U.S. Census Bureau, 2024.'],
        revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), BOX, 'EQ-1 Earthquakes', scale=2500000)
    return sheet_done(b, prj, BOX, 'EQ-1', 'earthquakes', out, say)
