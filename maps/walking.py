"""CS-1: how far you can walk from the Wisconsin State Capitol, along the real streets and paths."""
import heapq
from collections import defaultdict

from maps.common import *
from qgis.core import QgsRectangle

BOX = QgsRectangle(304965, 4771080, 306907, 4772666)
CAPITOL, SPEED = (-89.38415, 43.07468), 4 * 0.3048                          # 4 feet per second
WALK = {'footway', 'pedestrian', 'steps', 'path', 'cycleway', 'service', 'residential', 'tertiary', 'secondary', 'primary', 'unclassified', 'living_street', 'tertiary_link', 'primary_link'}
TIMES = [(5, '#4a1259', 0.62), (10, '#8f3a96', 0.5), (15, '#c67fc2', 0.4), (20, '#dcb9da', 0.34)]


def walk(src, out, epsg, center=CAPITOL, times=TIMES):
    """Shortest walking time to every point of the network (Dijkstra), as lines with the time in minutes."""
    to, ll = osr.SpatialReference(), osr.SpatialReference(); to.ImportFromEPSG(epsg); ll.ImportFromEPSG(4326)
    for s in (to, ll):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    t = osr.CoordinateTransformation(ll, to); ways = []; at = {}
    for e in json.load(open(src))['elements']:
        if e['type'] == 'way' and e.get('tags', {}).get('highway') in WALK and e['tags'].get('foot') != 'no' and e['tags'].get('indoor') != 'yes':
            ways.append([(p['lon'], p['lat']) for p in e['geometry']])
    for w in ways:
        for p in w:
            if p not in at:
                at[p] = t.TransformPoint(*p)[:2]
    near = defaultdict(list)
    for w in ways:
        for a, b in zip(w, w[1:]):
            d = float(np.hypot(at[a][0] - at[b][0], at[a][1] - at[b][1])); near[a].append((b, d)); near[b].append((a, d))
    c = t.TransformPoint(*center)[:2]; best = {}; heap = []
    for p, q in at.items():                                                 # every door of the building: start from all points of the square's inner walks
        d = float(np.hypot(q[0] - c[0], q[1] - c[1]))
        if d < 75:
            heapq.heappush(heap, (d, p))
    while heap:
        d, p = heapq.heappop(heap)
        if p in best:
            continue
        best[p] = d
        for n, l in near[p]:
            if n not in best:
                heapq.heappush(heap, (d + l, n))
    ds = ogr.GetDriverByName('GPKG').Open(str(out), 1); l = ds.CreateLayer('walk', to, ogr.wkbLineString); l.CreateField(ogr.FieldDefn('minutes', ogr.OFTInteger)); l.StartTransaction()
    group = lambda a, b: next((m for m, *_ in times if max(best.get(a, 1e9), best.get(b, 1e9)) / SPEED / 60 <= m), None)
    for w in ways:
        run, now = [], None
        for a, b in [*zip(w, w[1:]), (None, None)]:
            g = group(a, b) if a else None
            if run and g != now or a is None:
                if now:
                    q = ogr.Geometry(ogr.wkbLineString)
                    for p in run:
                        q.AddPoint_2D(*at[p])
                    f = ogr.Feature(l.GetLayerDefn()); f['minutes'] = now; f.SetGeometry(q); l.CreateFeature(f)
                run = []
            if a:
                run = run or [a]; run.append(b)
            now = g
    l.CommitTransaction(); f = l = ds = None
    pts = np.array([at[p] for p in best]); mins = np.array(list(best.values())) / SPEED / 60
    return pts, mins


def make(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Walking time from the Capitol', 26916); g = DATA / 'madison.gpkg'; osm(DATA / 'madison.json', g, 26916)
    extras(DATA / 'madison_extra.gpkg', 26916, states=('Wisconsin', 'Illinois', 'Iowa', 'Minnesota', 'Michigan')); pts, mins = walk(DATA / 'madison.json', g, 26916)
    b = vector(g, 'buildings', 'Building'); near = {5: 0, 10: 0, 15: 0}; total = 0
    for f in b.getFeatures():
        q = f.geometry().centroid().asPoint(); d = np.hypot(pts[:, 0] - q.x(), pts[:, 1] - q.y()); i = np.where(d < 60)[0]
        total += 1
        if len(i):
            m = mins[i[np.argmin(d[i])]]
            for k in near:
                near[k] += m <= k
    say('buildings', total, near, 'points', len(pts))
    b.setRenderer(QgsSingleSymbolRenderer(fill('#d8d3ca', '#a8a196', 0.08))); label(b, 'if($area > 3500 AND length("name") < 34, wordwrap("name", 14), NULL)', text(4.6, color='#4a4a4a', width=0.6), priority=2)
    water = vector(g, 'water', 'Lake'); water.setRenderer(QgsSingleSymbolRenderer(fill('#c3dbe8', '#7fa9c2', 0.15))); label(water, 'if($area > 1000000, "name", NULL)', text(12, color='#3c6f8f', halo=None, italic=True, spacing=1.2))
    park = vector(g, 'parks', 'Park'); park.setRenderer(QgsSingleSymbolRenderer(fill('#d5e5c5', '#a9c48f', 0.1))); label(park, 'if($area > 6000, wordwrap("name", 16), NULL)', text(5, color='#4d6b35', width=0.5, italic=True), priority=3)
    rail = vector(g, 'rails', 'Railway'); rail.setRenderer(QgsSingleSymbolRenderer(line('#6b6b6b', 0.3, dash='1.6;0.8')))
    r = vector(g, 'roads', 'Streets')
    rules(r, [('Main street', "\"class\" IN ('primary','secondary','primary_link')", line('#ffffff', 1.5, casing=('#b9b2a6', 0.12))), ('Street', "\"class\" IN ('tertiary','residential','unclassified','tertiary_link','living_street')", line('#ffffff', 1.0, casing=('#c9c3b8', 0.1)))])
    label(r, "CASE WHEN \"class\" IN ('primary','secondary','tertiary','residential','unclassified') THEN \"name\" END", text(5.6, color='#2b2b2b', width=0.9), along=True, every=110)
    w = vector(g, 'walk', 'Walking time from the Capitol')
    w.setRenderer(QgsCategorizedSymbolRenderer('minutes', [QgsRendererCategory(m, line(c, z), f'{m - 5} to {m} minutes') for m, c, z in TIMES]))
    show = {'name': 'circle', 'size': '1.9', 'outline_color': '#ffffff', 'outline_width': '0.25'}
    lib = points(g, 'Library', "\"class\" = 'library'", {**show, 'color': '#1f5f8b'}, 'wordwrap("name", 18)', text(4.8, color='#1f5f8b', width=0.7))
    th = points(g, 'Theater', "\"class\" = 'theatre'", {**show, 'color': '#b3541e'}, 'wordwrap("name", 18)', text(4.8, color='#b3541e', width=0.7))
    s = states(DATA / 'madison_extra.gpkg'); load(prj, [lib, th, w, r, rail, b, park, water], [s])
    sheet = Builder(prj, Sheet(title='Walking Time from the State Capitol', subtitle='Downtown Madison, Wisconsin', project='Transportation mapping examples', author='Harrison Stewart', date='23 December 2026', number='CS-1', status='For information only',
        facts=[(f'{near[5]:,}', 'buildings within 5 minutes'), (f'{near[10]:,}', 'within 10 minutes'), (f'{near[15]:,}', 'within 15 minutes')], legend=[w, lib, th, r, rail, b, park, water], location=[s],
        location_text=['Madison, Wisconsin.', 'The box is this sheet.'],
        notes=['Shortest way along streets, sidewalks and paths at 4 feet per second. Waiting at crossings and hills are not counted.', 'Buildings take the time of the nearest point on the network, at most 60 m away.'],
        sources=['Streets, paths, buildings, parks and water: OpenStreetMap contributors, December 2026. States: Natural Earth.'], revisions=[('0', '23 Dec 2026', 'First issue')], seal=False), BOX, 'CS-1 Walking time', scale=6000)
    return sheet_done(sheet, prj, BOX, 'CS-1', 'walking-time', out, say)
