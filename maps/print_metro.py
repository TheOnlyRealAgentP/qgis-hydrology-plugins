"""The maps of a whole metropolitan area for white paper: where the sheets lie, the area at one look, its districts, and every street.

    print_metro.py region PLACE...      the index maps, the nine floods and the study of the whole area
    print_metro.py district SHEET...    seventeen pages a district
    print_metro.py street SHEET...      one page: the 100-year flood with street names
    print_metro.py all PLACE            everything of an area
Uses print_sheets.py and print_theory.py, and the folders research/metro.py filled. Also runs inside TabGIS (`run(what, names)`).
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent.parent / 'research')]
from maps import print_sheets as ps, print_theory as pt                               # noqa: E402
from maps.atlas_places import PLACES, YEARS, box, frame                                # noqa: E402
from maps.paper import LEFT, SIDE, Page                                               # noqa: E402
from maps.print_sheets import OUT, P, SCALES, W                                       # noqa: E402

STUDY = {   # page: map, flood, title, what it shows
    20: ('raw', 100, 'HAND today against FEMA', ['NOAA\'s terrain and rating curves as they are, with the flows of this packet.', 'Orange is where people behind FEMA\'s 1% line would see a dry map. Pink is where HAND floods ground that FEMA has dry.']),
    21: ('gap', 100, 'How far off HAND\'s levels are', ['For each stream HAND was filled until its flood fit FEMA\'s zone best. The color is how much higher that level is than the one the rating curve gives.', 'Look for groups of one color: a whole sub-watershed that is too low can be corrected by one number.']),
    22: ('spread', 100, 'Fix 1: let large rivers fill their side valleys', ['No FEMA data went into this map. Ground near a large river also gets that river\'s level, if it lies lower and is connected.', 'How large and how near was chosen in the 15 cities of the first packet. Levees are not in it.']),
    23: ('rule', 100, 'Fix 2: a rule learned in other cities', ['The rule never saw this area. It estimates the 1% level from HAND\'s own level, the flow, the slope, the stream order and the size of the reach.']),
    24: ('own', 500, 'Fix 3: learn from the 1% zone, predict the 0.2%', ['Every reach was corrected with FEMA\'s 1% zone only, then the larger 0.2% flow was sent through it.', 'The 1% zone alone already overlaps this area by {alone}. Where FEMA has mapped a flood, its map is better. HAND is for all the flows FEMA never mapped.']),
    25: ('mix', 100, 'Fix 4: a setting for every sub-watershed', ['The sub-watershed idea. A rule learned in the other cities is moved up or down by one amount for each sub-watershed, chosen from FEMA\'s zone on its other reaches.', 'No reach was corrected with its own zone: blue that was orange on the first of these maps is a prediction that came true.']),
    26: ('labmove', 100, 'Fix 5: HAND 2.0 from Lab 12, with NOAA\'s flow', ['Three changes from Lab 12: the river lies in its real channel, the water is an elevation above the sea, and within 300 m of a river the ground itself is checked against it.', 'The levels are NOAA\'s, moved by one amount a sub-watershed. That amount comes from FEMA\'s cross sections on its other reaches.']),
    27: ('lab', 100, 'HAND 2.0 with FEMA\'s own water level', ['The same map, with the water level of FEMA\'s cross sections, as in Lab 12. Only rivers with cross sections are filled.', 'This is a test of the mapping, not a forecast: FEMA made its zone from the same water level. What still differs is terrain, side streams and levees.']),
    28: ('why', 100, 'What HAND misses, and why', ['"River cut out": reservoirs are left out of NOAA\'s HAND, so their floods are not on any map here, and no setting can bring them back.', '"A bigger river is close": the stream joins one with at least five times its 1% flow within 3 mi, which can back up into it.']),
}
NEAR = {15: 20, 16: 25, 17: 27}                                                       # the pages of a district that show the study


def index(key, kind):
    """Where the districts (d) or the street sheets (s) lie."""
    from qgis.core import Qgis, QgsFeature, QgsFillSymbol, QgsGeometry, QgsNullSymbolRenderer, QgsRectangle, QgsSingleSymbolRenderer, QgsVectorLayer, QgsVectorLayerSimpleLabeling
    from maps.common import label, start, text, vector
    p = PLACES[key]; every = kind == 's'; prj = start(f'{p.city} index', p.epsg); view, scale = ps.look(key); v = QgsVectorLayer(f'Polygon?crs=EPSG:{p.epsg}&field=n:string', 'Sheets', 'memory'); out, names, spots = [], [], []; w = QgsVectorLayer(f'Point?crs=EPSG:{p.epsg}&field=n:string', 'Numbers', 'memory')
    for k, q in PLACES.items():
        if q.of != key or q.code[1] != kind.upper(): continue
        b, _ = frame(q, SIDE, SIDE, SCALES); f = QgsFeature(v.fields()); f.setAttributes([q.code.split('-')[1]]); f.setGeometry(QgsGeometry.fromRect(QgsRectangle(*b))); out.append(f); t = QgsFeature(w.fields()); t.setAttributes(f.attributes()); t.setGeometry(ps.beside_names(f.geometry(), key, view, SIDE, 3.0 if every else 6.5)); spots.append(t); names.append((q.code, q.what.split(': ', 1)[-1]))
    v.dataProvider().addFeatures(out); v.updateExtents(); v.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#b3261e', 'outline_width': '0.3' if every else '0.6'}))); w.dataProvider().addFeatures(spots); w.updateExtents(); w.setRenderer(QgsNullSymbolRenderer()); label(w, '"n"', text(9 if every else 20, True, '#b3261e', width=1.2), priority=10); s = w.labeling().settings(); s.placement = Qgis.LabelPlacement.OverPoint; w.setLabeling(QgsVectorLayerSimpleLabeling(s))
    city = vector(ps.part(key, 'limits'), 'limits', 'City limits'); city.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'color': '#e3e9ef', 'outline_color': '#5f6f80', 'outline_width': '0.2'}))); prj.addMapLayers([w, v, city]); name = f'{key}-{31 if every else 30}'
    g = Page(prj, name, 'Where the street sheets lie' if every else 'Where the districts lie', f'{p.city}, {p.state}: {len(names)} sheets at {"1:36,000 (1 inch = 0.57 miles)" if every else "1:96,000 (1 inch = 1.5 miles)"}', f'{p.code}.{name[-2:]}', view, [city], scale, foot=ps.FOOT); ps.over(g, ps.work(key))
    top = g.chart(LEFT, g.map.pos().y(), SIDE, SIDE, view, [w, v], scale, frame=0); top.setBackgroundEnabled(False)
    if every: y = g.head('How to use it', LEFT, g.y, g.wide); g.words(f'Each number is a sheet {names[0][0].split("-")[0]}-1 to {names[-1][0]} at the end of this packet, in this order. A sheet shows the 100-year flood with every street and its name. The gray area is inside the city limits; sheets reach a little past them and overlap by a strip at the edges.', LEFT, y, g.wide, 8)
    else:
        n = -(-len(names) // 3); w = g.wide / 3
        for i, (c, t) in enumerate(names): g.text(c, LEFT + i // n * w, g.y + i % n * 5, 12, 5, 7.6, True); g.text(t, LEFT + i // n * w + 12, g.y + i % n * 5, w - 12, 5, 6.7)
        g.words('Gray: inside the city limits. Every district has 17 pages: how often it floods, the 1 to 500-year floods, past floods, sub-watersheds, often against deep, satellites against the model, and three maps against FEMA\'s zone.', LEFT, g.y + n * 5 + 2.5, g.wide, 7.4)
    g.export(OUT / 'pages' / f'{name}.pdf')


def study(key, page):
    p = PLACES[key]; kind, year, title, notes = STUDY[NEAR.get(page, page)]
    if kind == 'mix' and json.loads((W / 'study' / f'score-{key}.json').read_text())['sub'] == 'ws2': kind, notes = 'ws2', ['The sub-watershed idea. Every sub-watershed has two multipliers, one for small streams and one for rivers, chosen from FEMA\'s zone on its other reaches.', *notes[1:]]
    pt.against(key, kind, year, title, notes, f'{key}-{page}', f'{p.code}.{page}')


def jobs(what, names):
    """(name, function, arguments) of every page, in order."""
    for k in names:
        p = PLACES[k]
        if what == 'region':
            yield from ((f'{k}-{30 + i}', index, (k, d)) for i, d in enumerate('ds'))
        if what in ('region', 'district'):
            yield from ((f'{k}-{i:02d}', ps.flood, (k, y)) for i, y in enumerate((0, *YEARS)))
            yield from ((f'{k}-11', ps.past, (k,)), (f'{k}-12', pt.sub, (k,)), (f'{k}-13', pt.compare, (k, 'often')), (f'{k}-14', pt.compare, (k, 'seen')), *((f'{k}-{i}', study, (k, i)) for i in (STUDY if what == 'region' else NEAR)))
        if what == 'street': yield f'{k}-07', ps.flood, (k, 100)
        if what == 'all': yield from jobs('region', [k]); yield from jobs('district', [q for q in PLACES if PLACES[q].of == k and PLACES[q].code[1] == 'D']); yield from jobs('street', [q for q in PLACES if PLACES[q].of == k and PLACES[q].code[1] == 'S'])


def run(what, names, only=(), again=True):
    """Draws the pages and returns the seconds for each. only: page numbers. again: False keeps what is there."""
    (OUT / 'made').mkdir(parents=True, exist_ok=True); (OUT / 'pages').mkdir(exist_ok=True); took = {}
    for name, f, a in jobs(what, names):
        if only and int(name[-2:]) not in only or not again and (OUT / 'pages' / f'{name}.pdf').exists(): continue
        t = time.time(); ps.work(a[0]); f(*a); took[name] = round(time.time() - t, 2); print(f'{name:14} {took[name]:6.1f} s', flush=True)
    return took


def main():
    import faulthandler; faulthandler.enable(); what, *names = sys.argv[1:]
    from qgis.core import QgsApplication
    QgsApplication.setPrefixPath(os.environ.get('QGIS_PREFIX', '/app'), True); app = QgsApplication([], True); app.initQgis(); run(what, names, [int(v) for v in os.environ.get('ONLY', '').split(',') if v]); sys.stdout.flush(); os._exit(0)


if __name__ == '__main__': main()
