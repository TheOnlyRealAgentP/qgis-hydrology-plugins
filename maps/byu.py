"""BY-1: the campus of Brigham Young University. BY-2: how far ten minutes on foot take you from its library."""
from maps.common import *
from maps.walking import walk
from qgis.core import QgsExpression, QgsFeatureRequest, QgsGeometry, QgsRectangle

EPSG, BOX = 26912, QgsRectangle(443880, 4455030, 445490, 4456345)
LIBRARY = (-111.6493, 40.2490)
TIMES = [(2, '#3b0f55', 0.7), (4, '#6d2380', 0.6), (6, '#a0449f', 0.5), (8, '#cd7fc0', 0.42), (10, '#e3b9dc', 0.36)]
# mapped only as "building=yes"
ALSO = ('George H. Brimhall Building', 'William H. Snell Building', 'Taylor Building', 'Taylor Building Annex', 'Monte L. Bean Life Science Museum', 'Marriott Center', 'Marriott Center Annex', 'BYU Museum of Paleontology',
        'Student Auxiliary Services Building', 'Culinary Support Center', 'BYU Bell Tower', 'BYU Student Health Center', 'Music Building', 'Harold B. Lee Library', 'Arts Building', 'BYU Creamery on Ninth East', "Former Presidents\' Home",
        'BYU Guest House', 'BYU East', 'Risk Management Building', 'Lee North', 'BYU Service Station', 'Centennial Carillon Tower', 'Life Sciences Greenhouses')
HALL = "(\"class\" = 'dormitory' OR \"name\" LIKE 'Heritage Halls%' OR \"name\" = 'George Q. Cannon Center')"
CAMPUS = f"(NOT {HALL} AND (\"class\" = 'university' OR \"name\" IN ({', '.join(repr(n) if chr(39) not in n else chr(39) + n.replace(chr(39), chr(39) * 2) + chr(39) for n in ALSO)})))"


def data():
    g = DATA / 'byu.gpkg'; osm(DATA / 'byu.json', g, EPSG); return g


def ground(g, quiet=False):
    """Lawns, parking, streets and buildings, the same on both sheets."""
    a = vector(g, 'areas', 'Grounds')
    rules(a, [('Lawn or garden', "\"class\" IN ('lawn', 'wood')", fill('#e3efd8')), ('Sports field', "\"class\" = 'field'", fill('#c3dfb0', '#8fb87a', 0.1)), ('Parking', "\"class\" = 'parking'", fill('#eeece8', '#c9c5bd', 0.1))])
    park = vector(g, 'parks', 'Park'); park.setRenderer(QgsSingleSymbolRenderer(fill('#d5e5c5', '#a9c48f', 0.1)))
    river = vector(g, 'rivers', 'Stream'); river.setRenderer(QgsSingleSymbolRenderer(line('#5b9bd5', 0.35)))
    water = vector(g, 'water', 'Pond'); water.setRenderer(QgsSingleSymbolRenderer(fill('#c3dbe8', '#7fa9c2', 0.12)))
    r = vector(g, 'roads', 'Streets and walks')
    rules(r, [('Main street', "\"class\" IN ('trunk', 'primary', 'secondary')", line('#fbe3b0', 1.7, casing=('#a08a5a', 0.12))), ('Street', "\"class\" IN ('tertiary', 'residential', 'unclassified')", line('#ffffff', 1.2, casing=('#b5afa3', 0.1))),
              ('Driveway', "\"class\" IN ('service', 'busway')", line('#ffffff', 0.55, casing=('#cfcac0', 0.08)))] + ([] if quiet else [('Walk', "\"class\" IN ('footway', 'pedestrian', 'path', 'cycleway')", line('#b08d57', 0.2)), ('Steps', "\"class\" = 'steps'", line('#8a5a2b', 0.55, dash='0.3;0.25', cap='flat'))]))
    label(r, "CASE WHEN \"class\" IN ('trunk', 'primary', 'secondary', 'tertiary', 'residential', 'unclassified') THEN \"name\" END", text(5.6, color='#4a4030', width=0.9), along=True, every=110)
    b = vector(g, 'buildings', 'Buildings')
    rules(b, [('University building', CAMPUS, fill('#c9d3e0' if quiet else '#8fa9cc', '#7c90ab' if quiet else '#002e5d', 0.18)), ('Residence hall', HALL, fill('#e9dcc6' if quiet else '#efcf9f', '#b79b6b', 0.14)), ('Other building', 'ELSE', fill('#e6e3dd', '#bdb8ae', 0.08))])
    label(b, f"CASE WHEN ({CAMPUS} OR {HALL}) AND $area > 420 THEN wordwrap(replace(replace(\"name\", 'Heritage Halls Building', 'Heritage'), ' / Computer Building', ''), 14) || coalesce('\\n' || \"short\", '') END",
          text(4.5, True, color='#4a5a70' if quiet else '#002147', width=0.6), priority=8)
    return b, r, river, water, park, a


def campus(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('BYU campus', EPSG); g = data(); extras(DATA / 'byu_extra.gpkg', EPSG, states=('Utah',)); b, r, river, water, park, a = ground(g); s = states(DATA / 'byu_extra.gpkg')
    n = lambda e: sum(f.geometry().area() > 100 and BOX.contains(f.geometry().centroid().asPoint()) for f in b.getFeatures(QgsFeatureRequest(QgsExpression(e)))); own, halls = n(CAMPUS), n(HALL)
    walks = vector(g, 'roads', 'x'); miles = sum(f.geometry().intersection(QgsGeometry.fromRect(BOX)).length() for f in walks.getFeatures(QgsFeatureRequest(QgsExpression("\"class\" IN ('footway', 'pedestrian', 'path', 'cycleway', 'steps')")))) / 1609.344
    say('buildings', own, halls, 'miles', miles); load(prj, [b, r, river, water, park, a], [s])
    sheet = Builder(prj, Sheet(title='Campus Map', subtitle='Brigham Young University, Provo, Utah', project='Utah and BYU maps', author='Harrison Stewart', date='23 December 2026', number='BY-1', status='For information only',
        facts=[(f'{own}', 'university buildings on this sheet'), (f'{halls}', 'residence hall buildings'), (f'{miles:.0f} mi', 'of walks and steps')], legend=[b, r, a, river], location=[s], location_text=['Provo, Utah County, Utah.', 'The dot is this sheet.'],
        notes=['Not an official university map.', 'Letters under a name are the building\'s short name, where it is mapped.', 'Buildings under construction are drawn as they are mapped today.'],
        sources=['Buildings, streets, walks and grounds: © OpenStreetMap contributors (ODbL), December 2026. State: Natural Earth.'], revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), BOX, 'BY-1 Campus', scale=5000)
    return sheet_done(sheet, prj, BOX, 'BY-1', 'BYU-campus', out, say)


def minutes(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Ten minutes from the library', EPSG); g = data(); extras(DATA / 'byu_extra.gpkg', EPSG, states=('Utah',)); pts, mins = walk(DATA / 'byu.json', g, EPSG, LIBRARY, TIMES)
    b, r, river, water, park, a = ground(g, True); s = states(DATA / 'byu_extra.gpkg')
    near = {5: 0, 10: 0}; total = 0
    for f in b.getFeatures(QgsFeatureRequest(QgsExpression(CAMPUS))):
        q = f.geometry().centroid().asPoint(); d = np.hypot(pts[:, 0] - q.x(), pts[:, 1] - q.y()); i = np.where(d < 80)[0]
        if f.geometry().area() > 100 and BOX.contains(q):
            total += 1
            for k in near:
                near[k] += bool(len(i)) and mins[i[np.argmin(d[i])]] <= k
    say('campus buildings', total, near); w = vector(g, 'walk', 'Walking time from the library')
    w.setRenderer(QgsCategorizedSymbolRenderer('minutes', [QgsRendererCategory(m, line(c, z), f'{m - 2} to {m} minutes') for m, c, z in TIMES])); load(prj, [w, b, r, river, water, park, a], [s])
    sheet = Builder(prj, Sheet(title='Ten Minutes on Foot from the Library', subtitle='Brigham Young University, Provo, Utah', project='Utah and BYU maps', author='Harrison Stewart', date='23 December 2026', number='BY-2', status='For information only',
        facts=[(f'{near[5]} of {total}', 'university buildings within 5 minutes'), (f'{near[10]} of {total}', 'within 10 minutes')], legend=[w, b, r, a], location=[s], location_text=['Provo, Utah County, Utah.', 'The dot is this sheet.'],
        notes=['Shortest way along walks, steps and streets at 4 feet per second, starting around the Harold B. Lee Library.', 'Hills, crowds and waiting at crossings are not counted.', 'A building takes the time of the nearest point on a walk, at most 80 m from its middle.'],
        sources=['Buildings, streets, walks and grounds: © OpenStreetMap contributors (ODbL), December 2026. State: Natural Earth.'], revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), BOX, 'BY-2 Ten minutes', scale=5000)
    return sheet_done(sheet, prj, BOX, 'BY-2', 'BYU-ten-minutes', out, say)


def make(say, out):
    campus(say, out); return minutes(say, out)
