"""PO-1: which counties gained people and which lost them, 2020 to 2024."""
import csv
from maps.common import *
from qgis.core import QgsRectangle

BOX = QgsRectangle(-2480000, -255000, 2377000, 3696000)
STEPS = [(-99, -4, '#8c510a', 'Lost more than 4%'), (-4, -1, '#d8b365', 'Lost 1 to 4%'), (-1, 1, '#f5f2ea', 'Within 1%'), (1, 4, '#a5d5cd', 'Gained 1 to 4%'),
         (4, 8, '#4fa79c', 'Gained 4 to 8%'), (8, 999, '#01665e', 'Gained more than 8%')]


def make(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Population change by county', 5070)
    g = counties(DATA / 'population.gpkg', 5070, "STATEFP NOT IN ('02','15','60','66','69','72','78')")
    rows = {r['STATE'] + r['COUNTY']: r for r in csv.DictReader(open(DATA / 'population.csv', encoding='latin-1')) if r['SUMLEV'] == '050'}
    ds = ogr.Open(str(g), 1); l = ds.GetLayer('counties'); l.CreateField(ogr.FieldDefn('people', ogr.OFTInteger)); l.CreateField(ogr.FieldDefn('change', ogr.OFTReal)); lost = gained = missing = 0
    l.StartTransaction()
    for f in l:
        r = rows.get(f['GEOID'])
        if not r:
            missing += 1; continue
        a, b = int(r['ESTIMATESBASE2020']), int(r['POPESTIMATE2024']); f['people'], f['change'] = b, 100 * (b - a) / a; lost += b < a; gained += b > a; l.SetFeature(f)
    l.CommitTransaction(); f = l = ds = None; say('counties', lost, gained, 'no numbers', missing)
    total = sum(int(r['POPESTIMATE2024']) for k, r in rows.items() if k[:2] not in ('02', '15')); base = sum(int(r['ESTIMATESBASE2020']) for k, r in rows.items() if k[:2] not in ('02', '15'))
    c = vector(g, 'counties', 'Change in population')
    rules(c, [(name, f'"change" >= {a} AND "change" < {b}', fill(color, '#ffffff', 0.04)) for a, b, color, name in STEPS])
    s = vector(g, 'borders', 'State line'); s.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#4a4a4a', 'outline_width': '0.22'})))
    label(s, 'name', text(6.4, True, color='#333333', width=0.9))
    load(prj, [s, c])
    b = Builder(prj, Sheet(title='Population Change', subtitle='Counties of the lower 48 states, April 2020 to July 2024', project='Thematic mapping examples', author='Harrison Stewart', date='23 December 2026', number='PO-1', status='For information only',
        facts=[(f'{100 * (total - base) / base:+.1f}%', 'all 48 states and D.C.'), (f'{gained:,}', 'counties gained people'), (f'{lost:,}', 'counties lost people')],
        legend=[c, s], notes=['Change is from the April 2020 estimates base to the July 2024 estimate, in percent of the 2020 number.', 'A county can cover a large area and hold few people. Color shows the rate, not how many people.', 'Connecticut is shown by planning region, as the Census Bureau now does.'],
        sources=['Population: U.S. Census Bureau, County Population Totals 2020–2024 (Vintage 2024). Outlines: Census Bureau cartographic boundary files, 2024.'],
        revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), BOX, 'PO-1 Population change', scale=15000000, feet=False)
    return sheet_done(b, prj, BOX, 'PO-1', 'population-change', out, say)
