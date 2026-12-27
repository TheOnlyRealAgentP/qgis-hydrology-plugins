"""White-paper pages of the study: a setting for every sub-watershed, the theory maps, and often against deep.

    print_theory.py sub PLACES...       one page a city: its sub-watersheds, their land, and their HAND settings
    print_theory.py theory NUMBERS...   the maps that make the case
    print_theory.py compare PLACES...   how often against how deep, and satellites against the model
Same rules as print_sheets.py; also runs inside TabGIS (`run(what, names)`).
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent.parent / 'research')]
import numpy as np                                                                    # noqa: E402
from osgeo import gdal, ogr                                                           # noqa: E402

from maps import atlas                                                                # noqa: E402
from maps.atlas_places import PLACES, YEARS, missing, root                                  # noqa: E402
from maps.paper import LEFT, SIDE, SOFT, Page                                         # noqa: E402
from maps.print_sheets import D, DAY, OUT, P, W, fit, look, over, part, raster, split, tag, work  # noqa: E402

FOOT = 'Research map. Not for design, insurance or permits. Not a FEMA map. Harrison Stewart, ' + DAY + '. Terrain and curves: NOAA HAND 4.9 (CIROH). Flows: USGS gauges, NOAA National Water Model. Zones: FEMA National Flood Hazard Layer. Land cover: NLCD 2021. Roads, streams, names: USGS The National Map. Built with TabGIS.'
HIT, MISS, FALSE = '#1c5cab', '#f28c38', '#f3cbdc'
ROUGH = ((0, 'Under 0.7: smoother', '#c9e3f5'), (0.7, '0.7 to 1.4: NOAA is right', '#ffffff'), (1.4, '1.4 to 4', '#fdf0dc'), (4, '4 to 12', '#fbd9ac'), (12, '12 to 40', '#f4b06a'), (40, 'Over 40', '#dd7d35'))


def level(m): return max(i for i, c in enumerate(ROUGH) if m >= c[0])


def x_(m): return '' if m is None else '>250' if m > 250 else f'{m:.1f}' if m < 9.95 else f'{m:.0f}'


def sub(key):
    from qgis.core import Qgis, QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsNullSymbolRenderer, QgsRendererCategory, QgsVectorLayerSimpleLabeling
    from maps.common import label, start, text, vector
    p = PLACES[key]; prj = start(f'{p.city} sub-watersheds', p.epsg); view, scale = look(key); land = json.loads((W / 'study' / f'landscape-{root(key)}.json').read_text()); study = json.loads((W / 'study' / 'watersheds.json').read_text())['final']; clip = ogr.CreateGeometryFromWkt('POLYGON((%f %f,%f %f,%f %f,%f %f,%f %f))' % (view[0], view[1], view[2], view[1], view[2], view[3], view[0], view[3], view[0], view[1])); seen = {}
    d = ogr.Open(str(part(key, 'sub'))); l = d.GetLayer(0)
    for f in l:
        g = f.GetGeometryRef().Intersection(clip); a = g.Area() if g else 0
        if a > 0.004 * clip.Area() and f['huc12'] in land: seen[f['huc12']] = (g.Centroid().GetY(), g.Centroid().GetX(), f['name'])
    f = l = d = None; order = sorted(seen, key=lambda h: (-round(seen[h][0] / (view[3] - view[1]) * 5), seen[h][1])); rows = [(i, h, land[h], study.get(f'{root(key)} {h}') or dict(small=None, river=None, reaches=0, before=None, after=None)) for i, h in enumerate(order, 1)]
    whole = PLACES[key].cell > 5; side = SIDE if whole else float(np.clip(264.2 - 24.6 - 32 - 4.3 * len(rows), 108, 142)); report = json.loads((W / 'study' / 'watersheds.json').read_text())['report']; more = json.loads((W / 'study' / 'watersheds-more.json').read_text())['cities'][root(key)]
    best = {h: (r['small'] if r['small'] is not None else r['river']) for _, h, _, r in rows if r['reaches']}
    v = vector(part(key, 'sub'), 'sub', 'Sub-watersheds'); style = lambda c: QgsFillSymbol.createSimple({'color': c, 'outline_color': '#000000', 'outline_width': '0.45', 'joinstyle': 'round'})      # noqa: E731
    from maps.print_sheets import beside_names, hatch
    none = lambda: hatch('#8a8a8a', 1.6, 0.1); expr = 'CASE ' + ' '.join(f"WHEN \"huc12\" = '{h}' THEN {level(m)}" for h, m in best.items()) + ' ELSE -1 END' if best else '-1'
    v.setRenderer(QgsCategorizedSymbolRenderer(expr, [QgsRendererCategory(-1, none(), 'none')] + [QgsRendererCategory(i, style(c), n) for i, (_, n, c) in enumerate(ROUGH)]))
    from qgis.core import QgsFeature, QgsGeometry, QgsRectangle, QgsVectorLayer
    mm = (view[2] - view[0]) / side; free = QgsGeometry.fromRect(QgsRectangle(view[0] + 5 * mm, view[1] + 5 * mm, view[2] - 5 * mm, view[3] - 5 * mm)).difference(QgsGeometry.fromRect(QgsRectangle(view[0], view[1], view[0] + 73 * mm, view[1] + 21 * mm)))      # not under the scale bars
    w = QgsVectorLayer(f'Point?crs=EPSG:{p.epsg}&field=n:string', 'Numbers', 'memory'); spots = []; shape_ = {f['huc12']: f.geometry().makeValid() for f in v.getFeatures()}
    for i, h, _, _ in rows:
        q = shape_[h].intersection(free); q = q if not q.isEmpty() else shape_[h]; f = QgsFeature(w.fields()); f.setAttributes([str(i)]); f.setGeometry(beside_names(q, key, view, side, 3.0) if whole else q.poleOfInaccessibility(60)[0]); spots.append(f)
    w.dataProvider().addFeatures(spots); w.updateExtents(); w.setRenderer(QgsNullSymbolRenderer()); label(w, '"n"', text(9 if whole else 15, True, '#000000', width=1.3), priority=10); q = w.labeling().settings(); q.placement = Qgis.LabelPlacement.OverPoint; w.setLabeling(QgsVectorLayerSimpleLabeling(q)); prj.addMapLayers([w, v])
    name = f'{key}-12'; g = Page(prj, name, 'A HAND setting for every sub-watershed', f'{p.what}: the flow multiplier that fits FEMA\'s 1% zone' if p.of else f'{p.city}, {p.state}: its USGS HUC12 sub-watersheds and the flow multiplier that fits FEMA\'s 1% zone', f'{tag(key)}.12', view, [v], scale * SIDE / side, side=side, foot=FOOT); over(g, work(key))
    top = g.chart(LEFT, g.map.pos().y(), side, side, view, [w], scale * SIDE / side, frame=0); top.setBackgroundEnabled(False)
    from qgis.PyQt.QtGui import QColor
    top.setBackgroundColor(QColor(255, 255, 255, 0))
    if whole:                                                                          # a region: the map takes the page, its table follows on pages of its own (research/packet_metro.py)
        (W / 'study' / f'order-{key}.json').write_text(json.dumps([h for _, h, _, _ in rows])); y = g.head('Multiplier for streams', LEFT, g.y, 60); g.swatches([(c, n) for _, n, c in ROUGH] + [(none(), 'No FEMA study to learn from')], LEFT, y, 60, 4.0, 6.6); y = g.head('How to read it', LEFT + 68, g.y, g.wide - 68)
        fit(g, ['The multiplier says how much more water the curve should be read for. It is the same as making the channel that many times rougher. The search stops at 256.', 'Up to about 3 it can be real roughness: brush, bends, bridges. Above that it stands for what HAND leaves out, above all a larger river backing up into the stream.', 'The numbers are those of the table on the next pages. Where no small stream was studied, the color is the one for rivers (order 4 and more).'], LEFT + 68, y, g.wide - 68, sizes=(7.6, 7.2, 6.8, 6.4)); g.export(OUT / 'pages' / f'{name}.pdf'); return
    x, wide = LEFT + side + 4, g.wide - side - 4; y = g.head('Multiplier for streams', x, g.map.pos().y(), wide); y = g.swatches([(c, n) for _, n, c in ROUGH] + [(none(), 'No FEMA study to learn from')], x, y, wide, 4.3, 6.6) + 1.5
    from maps.print_sheets import fit as put
    put(g, ['The multiplier says how much more water the curve should be read for. It is the same as making the channel that many times rougher. The search stops at 256.', 'Up to about 3 it can be real roughness: brush, bends, bridges. Above that it stands for what HAND leaves out, above all a larger river backing up into the stream.', 'Streams: order 1 to 3. Rivers: order 4 and more; their number colors the map where no stream was studied. Overlap: 1 is a perfect match with FEMA, 0 is none. "New" is measured only on reaches that were left out when the multiplier was chosen.', *([missing(key)[0].split('. ')[0] + '. No multiplier can bring them back.'] if missing(key) and not p.note else [])], x, y, wide, g.map.pos().y() + side)
    cols = (('', 6), ('Sub-watershed', 52), ('Relief\nft', 12.5), ('Slope\n%', 10.5), ('Flat\n%', 10), ('Town\n%', 11), ('Forest\n%', 11.5), ('Wetland\n%', 13), ('Streams\nmi/mi²', 13.5), ('Reaches\nstudied', 13), ('Streams\n×', 13), ('Rivers\n×', 11.5), ('Overlap\nnow', 12), ('Overlap\nnew', 12)); k = g.wide / sum(c[1] for c in cols); y = g.y + 0.4; room = g.low - y - 24; step = min(4.3, room / max(len(rows), 1)); size = 6.6 if step > 3.7 else 6.0 if step > 3.2 else 5.4; at = LEFT
    for i, (h, c) in enumerate(cols): g.text(h, at, y + (2.6 if '\n' not in h else 0), c * k - 1, 6, 6, True, align='left' if i < 2 else 'right'); at += c * k
    y += 6.4; g.rule(y, 0.3); y += 0.5
    for i, h, s, r in rows:
        at = LEFT; vals = [str(i), s['name'], f'{s["relief"] * 3.28084:,.0f}', f'{s["slope"]:.0f}', *(f'{100 * s[q]:.0f}' for q in ('flat', 'town', 'forest', 'wet')), f'{s["streams"] * 1.609344:.1f}', str(r['reaches'] or ''), x_(r['small']), x_(r['river']), '' if r['before'] is None else f'{r["before"]:.2f}', '' if r['after'] is None else f'{r["after"]:.2f}']
        for j, (t, (_, c)) in enumerate(zip(vals, cols)): g.text(t if j != 1 or len(t) < 40 else t[:38] + '…', at, y, c * k - 1, step, size, j in (0, 10, 11, 13), align='left' if j < 2 else 'right', middle=True); at += c * k
        y += step; g.rule(y, 0.06, color='#999999')
    g.facts([(f'{more[0]:.2f}', f'overlap with FEMA now, all studied reaches of {"this city" if root(key) == key else "the whole area"}'), (f'{report["fitted, two"]["cities"][root(key)]:.2f}', 'with the two numbers of this table, on reaches left out'), (f'{more[2]:.2f}', 'with the learned rule, moved by one amount a sub-watershed, on reaches left out')], LEFT, y + 3.5, g.wide)
    g.export(OUT / 'pages' / f'{name}.pdf'); print(name, len(rows), 'rows of', round(step, 1), 'mm')


# --- the theory maps -----------------------------------------------------------------------------------------------------------------
def read(path): d = gdal.Open(str(path)); return d.ReadAsArray(), (d.GetGeoTransform(), d.GetProjection())


T = {  # number: place, map, flood, title, notes
    2: ('selma', 'raw', 100, 'HAND today against FEMA', ['NOAA\'s terrain and rating curves as they are. Most of the Alabama River\'s valley stays dry, although the river\'s own level is high enough.', 'Most of the orange ground drains to small streams. HAND floods it only with their small flows. The river that would fill it is never asked.']),
    3: ('selma', 'gap', 100, 'How far off HAND\'s levels are', ['For each stream HAND was filled until its flood fit FEMA\'s zone best. The color is how much higher that level is than the one the rating curve gives.', 'There is a pattern: the big river is a little too high, the small streams that join it are far too low. A pattern can be learned.']),
    4: ('selma', 'spread', 100, 'Fix 1: let the big river fill its side valleys', ['No FEMA data went into this map. Ground within 6 mi of a large river also gets that river\'s level, if it lies lower and is connected.', 'Over all 15 cities the overlap goes up by 0.03. It hurts in Dallas (0.72 to 0.57), where levees hold the Trinity River and this first version ignores them.']),
    5: ('selma', 'rule', 100, 'Fix 2: a rule learned in 14 other cities', ['The rule never saw this city. It estimates the 1% level from HAND\'s own level, the flow, the slope, the stream order and the size of the reach.', 'It finds much more of the valley, but it also lowers the Alabama River itself.']),
    6: ('selma', 'own', 500, 'Fix 3: learn from the 1% zone, predict the 0.2%', ['Every reach was corrected with FEMA\'s 1% zone only, then the larger 0.2% flow was sent through it.', 'A fair warning: the 1% zone alone already overlaps this area by {alone}. Where FEMA has mapped a flood, its map is better. HAND is for all the flows FEMA never mapped.']),
    7: ('selma', 'mix', 100, 'Fix 4: a setting for every sub-watershed', ['The sub-watershed idea at work. The rule learned in the other cities is moved up or down by one amount for each sub-watershed, chosen from FEMA\'s zone on its other reaches.', 'No reach was corrected with its own zone. Every blue spot that was orange on page T-2 is a prediction that came true.']),
    8: ('montgomery', 'why', 100, 'What HAND misses, and why', ['The Alabama River is a reservoir here, and NOAA leaves reservoirs out of HAND. The largest flood on this map is not modeled at all, and no setting can fix that.', '"A bigger river is close": the stream joins one with at least five times its 1% flow within 3 mi, which can back up into it.', 'In all 15 cities 34% of the missed area is beside such cut-out rivers, and 29% is along streams with a bigger river close.']),
    9: ('saltlake', 'mix', 100, 'Where it still does not work', ['Salt Lake City stays poor with every method. Canyon creeks run in pipes and canals through the city, and water spreads over fans.', 'A setting for the sub-watershed no longer makes the map much worse, as the rule alone did, but it cannot make a creek flow where its pipe goes.', 'Part of the pink area may be real: FEMA did not study every small stream here.']),
}


def why(key, zone, at):
    """1 found, 2 missed beside a river cut out as a reservoir, 3 missed with a bigger river close, 4 missed for other reasons. Kept, because it needs the whole watershed's HAND data."""
    f = D / f'{key}-why.tif'
    if not f.exists():
        from mosaic import near
        side, has = near(key, zone.shape); wet = atlas.depth(key, 100)[0] > 0; yes = zone == 1; miss = yes & ~wet; atlas.write(f, np.select([yes & wet, miss & ~has, miss & side, miss], [1, 2, 3, 4], 0).astype(np.uint8), at)
    return read(f)[0]


def theory(number):
    key, kind, year, title, notes = T[number]; against(key, kind, year, title, notes, f'theory-{number:02d}', f'T-{number}')


def against(key, kind, year, title, notes, name, number):
    """One map against FEMA's zones, or what is behind the difference."""
    from qgis.core import QgsCategorizedSymbolRenderer, QgsLineSymbol, QgsProperty, QgsRendererCategory, QgsSymbolLayer
    from maps.common import start, vector
    p = PLACES[key]; prj = start(title, p.epsg); view, scale = look(key); zone, at = read(D / f'{key}-fema.tif'); every = W / 'study' / f'score-{key}.json'; every = json.loads(every.read_text()) if every.exists() else None; old = every or json.loads((W / 'study' / f'mosaic-{key}.json').read_text()); new = every or json.loads((W / 'study' / f'watershed-{key}.json').read_text())['score']; known = (zone > 0) & (zone < 4); csi = lambda r: r['hit'] / max(r['hit'] + r['false'] + r['miss'], 1e-9); found = lambda r: r['hit'] / max(r['hit'] + r['miss'], 1e-9); miles = lambda m: atlas.miles(atlas.covered(m * 1.0, at, view))      # noqa: E731
    if kind == 'gap':
        gap = {int(k): (b - a) * 3.28084 for k, (a, b) in json.loads((W / 'study' / 'heights.json').read_text())[root(key)].items()}; G = ((-1e9, 'Over 3 ft too high', '#2a78d6'), (-3, 'Right within 3 ft', '#9a9a9a'), (3, '3 to 10 ft too low', '#f7b267'), (10, '10 to 20 ft too low', '#e2621b'), (20, 'Over 20 ft too low', '#6b1f0a')); cls = lambda i: max(k for k, c in enumerate(G) if gap[i] >= c[0]); v = vector(part(key, 'gap'), 'gap', 'gap'); n = [sum(cls(i) == j for i in gap) for j in range(5)]; items = []      # noqa: E731
        for j, (_, label, color) in enumerate(G):
            s = QgsLineSymbol.createSimple({'color': '#000000', 'width': '2', 'capstyle': 'round'}); upper = QgsLineSymbol.createSimple({'color': color, 'width': '1.6', 'capstyle': 'round'}); s.appendSymbolLayer(upper.symbolLayer(0).clone())      # `upper` must live while its layer is copied
            for k, extra in ((0, 0.25), (1, 0.0)): s.symbolLayer(k).setDataDefinedProperty(QgsSymbolLayer.Property.PropertyStrokeWidth, QgsProperty.fromExpression(f'0.5 + 0.24 * "big" + {extra}'))
            items.append(QgsRendererCategory(j, s, label))
        v.setRenderer(QgsCategorizedSymbolRenderer('class', items)); lay = v; legend = [(c, f'{label}: {k} streams') for (_, label, c), k in zip(G, n)]; values = np.array(list(gap.values())); head = 'HAND\'s 1% water level is'; facts = [(f'{(values > 3).mean():.0%}', 'of streams over 3 ft too low'), (f'{np.median(values):+.0f} ft', 'typical correction'), (str(len(gap)), 'streams with a study')]
    elif kind == 'why':
        code = why(key, zone, at); colors = (HIT, '#f28c38', '#ffd97a', '#b9b9b9'); names = ('Found by HAND', 'Missed: river cut out as a reservoir', 'Missed: a bigger river is close', 'Missed: other reasons'); legend = [(c, f'{n}, {miles(code == i)}') for i, (n, c) in enumerate(zip(names, colors), 1)]; lay = raster(OUT / 'made' / f'{name}.tif', code, at, colors); r = old['raw100']; head = 'FEMA\'s 1% zone'; facts = [(f'{found(r):.0%}', 'of FEMA\'s zone found'), (f'{r["miss_gone"] / r["miss"]:.0%}', 'missed: river cut out'), (f'{r["miss_near"] / r["miss"]:.0%}', 'missed: bigger river close')]
    else:
        a = atlas.depth(key, year)[0] if kind == 'raw' else read(D / f'{key}-{kind}{year}.tif')[0]; wet = a > 0; yes = (zone == 1) | ((zone == 2) & (year == 500)); code = np.where(known, np.select([wet & yes, yes, wet], [1, 2, 3], 0), 0); lay = raster(OUT / 'made' / f'{name}.tif', code, at, (HIT, MISS, FALSE)); legend = [(c, f'{n}, {miles(code == i)}') for i, (n, c) in enumerate((('Both: HAND finds it', HIT), ('Only FEMA: HAND misses it', MISS), ('Only HAND: FEMA has it dry', FALSE)), 1)]
        before = old[f'raw{year}']; r = (lambda: every[f'{kind}{year}'])() if every else {'spread': lambda: dict(zip(('hit', 'false', 'miss'), json.loads((W / 'study' / 'spread-chosen.json').read_text())['new'])), 'mix': lambda: new[f'mix{year}'], 'raw': lambda: before}.get(kind, lambda: old[f'{kind}{year}'])(); head = 'Against FEMA\'s 1% zone' if year == 100 else 'Against FEMA\'s 1% and 0.2% zones'; both = lambda f, s: s % f(r) if kind == 'raw' else f'{s % f(before)} to {s % f(r)}'      # noqa: E731
        facts = [(both(csi, '%.2f'), 'overlap' + ('' if kind == 'raw' else ', before and after')), (f'{found(r):.0%}' if kind == 'raw' else f'{found(before):.0%} to {found(r):.0%}', 'of FEMA\'s area found'), (f'{r["false"] / max(r["hit"] + r["false"], 1e-9):.0%}', 'of HAND\'s area dry for FEMA')] if before['hit'] + before['miss'] > 0.05 else [('No zone', 'FEMA drew no 1% zone here, so there is nothing to compare with'), (atlas.miles((r['hit'] + r['false']) / 2.589988), 'under water on this map, on land FEMA calls low risk')]
        notes = [n.format(alone=f'{csi(old["zone100 as 500"]):.2f}' if 'zone100 as 500' in old else '') for n in notes] + ['Overlap: the area both show, divided by the area either shows. 1 is perfect. ' + ('' if p.of else 'Numbers are for the whole study square, a little more than this map.')]
    prj.addMapLayer(lay); g = Page(prj, name, title, f'{p.what}, {p.city}, {p.state}. {year}-year flood ({atlas.CHANCE[year]} chance in any year)', number, view, [lay], scale, foot=FOOT); over(g, work(key)); y0 = g.y; y = g.head(head, LEFT, y0, 78); y = g.swatches(legend, LEFT, y, 78, 4.5, 6.8); g.facts(facts, LEFT, max(y + 2.5, y0 + 27), 84); y = g.head('What it shows', LEFT + 92, y0, g.wide - 92); fit(g, notes, LEFT + 92, y, g.wide - 92, sizes=(8, 7.6, 7.2, 6.8, 6.4)); g.export(OUT / 'pages' / f'{name}.pdf')


# --- often against deep, seen against modeled ----------------------------------------------------------------------------------------
def compare(key, kind):
    from maps.atlas_compare import MIX, ORDER, seen
    from maps.common import start
    p = PLACES[key]; prj = start(f'{p.city} comparison', p.epsg); view, scale = look(key); first = deep = None
    for i, y in reversed(list(enumerate(YEARS, 1))): d, at = atlas.depth(key, y); deep = d if y == 500 else deep; first = np.zeros(d.shape, np.uint8) if first is None else first; first[d > 0] = i
    wet = first > 0; part_ = wet.astype(np.uint8) * (np.uint8(1) + (first <= 5) + (first <= 2)); name = f'compare-{ORDER.index(key) + 1}-{kind}' if key in ORDER else f'{key}-{13 if kind == "often" else 14}'; number = f'CM-{ORDER.index(key) + 1}.{1 if kind == "often" else 2}' if key in ORDER else f'{tag(key)}.{name[-2:]}'
    if kind == 'often': code = np.where(wet, np.where(wet, atlas.steps(deep, [3, 10]), np.uint8(0)) * np.uint8(3) + part_, np.uint8(0)); across, side = (('50 to 500', '5 to 25', '1 or 2'), 'Smallest flood that reaches it, years'), (('Under 3 ft', '3 to 10 ft', 'Over 10 ft'), 'Depth in the\n500-year flood')
    else: up = atlas.steps(seen(key), [1, 50]); right = np.where(part_ == 3, np.uint8(2), (part_ > 0).astype(np.uint8)); code = up * np.uint8(3) + right + np.uint8(1); code[(up == 0) & (right == 0)] = 0; across, side = (('Not reached', '5 to 500', '1 or 2'), 'Smallest modeled flood that reaches it, years'), (('Never', 'Under half', 'Half or more'), 'Years satellites\nsaw water')
    area = {c: atlas.covered(code == c, at, view) for c in range(1, 10)}; total = sum(area.values()); lay = raster(OUT / 'made' / f'{name}.tif', code, at, [MIX[(c - 1) // 3][(c - 1) % 3] for c in range(1, 10)]); prj.addMapLayer(lay)
    title = 'How often against how deep' if kind == 'often' else 'Seen from space against modeled'; foot = FOOT.replace('Zones: FEMA National Flood Hazard Layer. Land cover: NLCD 2021. ', '' if kind == 'often' else 'Water seen from space: Global Surface Water 1984 to 2021, EC JRC/Google. '); g = Page(prj, name, title, f'{p.what}, {p.city}, {p.state}', number, view, [lay], scale, foot=foot); over(g, work(key)); x, y0, head, cell, high = LEFT, g.y, 21, 20.5, 8.6; g.text(side[1], x, y0, head, 7, 6, True); y = y0 + 6.6
    for row in (2, 1, 0):
        g.text(side[0][row], x, y, head - 1, high, 6.4, middle=True)
        for col in range(3):
            c = row * 3 + col + 1
            if kind == 'seen' and c == 1: g.text('dry', x + head, y, cell, high, 6.4, color=SOFT, align='center', middle=True); continue
            g.box(x + head + col * cell, y, cell - 0.6, high - 0.6, MIX[row][col], 0.15); g.text(atlas.miles(area[c]), x + head + col * cell, y, cell - 0.6, high - 0.6, 7, True, '#ffffff' if c in (7, 8, 9) else '#000000', align='center', middle=True)
        y += high
    for col in range(3): g.text(across[0][col], x + head + col * cell, y + 0.3, cell, 3.4, 6.2, align='center')
    g.text(across[1], x + head, y + 3.9, 3 * cell, 3.4, 6.2, True, align='center'); x2 = LEFT + 92; w2 = g.wide - 92
    if kind == 'often': always = area[3] + area[6] + area[9]; facts = [(atlas.miles(always), 'flood every year or two'), (atlas.miles(total), 'reached by the 500-year flood'), (f'{100 * always / total:.0f}%', 'of the reach floods often')]; notes = ['Dark blue: floods often, and a rare flood gets over 10 ft deep. Green: often but shallow. Magenta: seldom, but then deep. Gray: seldom and shallow.', atlas.followed(key)]
    else: saw = sum(area[c] for c in range(4, 10)); both = sum(area[c] for c in (5, 6, 8, 9)); facts = [(f'{100 * both / saw:.0f}%', 'of the water seen is in the modeled reach'), (atlas.miles(both), 'overlap'), (atlas.miles(area[1] + area[2] + area[3]), 'modeled, never seen')]; notes = ['Dark blue is where both agree that water comes at least every second year. Magenta: seen but not modeled, mostly lakes, ponds, marshes and some dark roofs. Green: modeled but never seen.', 'Satellites pass every 8 to 16 days and cannot see through trees or clouds: "never seen" is not "never flooded".']
    y = g.facts(facts, x2, y0 - 0.6, w2); fit(g, [*missing(key), *notes], x2, y + 1, w2, sizes=(7.6, 7.2, 6.8, 6.4, 6.0, 5.6)); g.export(OUT / 'pages' / f'{name}.pdf')


def run(what, names=()):
    from maps.atlas_compare import ORDER
    (OUT / 'made').mkdir(parents=True, exist_ok=True); (OUT / 'pages').mkdir(exist_ok=True); took = {}
    def timed(name, f, *a): t = time.time(); f(*a); took[name] = round(time.time() - t, 2); print(f'{name:22} {took[name]:6.1f} s', flush=True)
    if what == 'sub':
        for k in names or PLACES: split(k); work(k); timed(f'{k}-12', sub, k)
    elif what == 'theory':
        for n in map(int, names or T): split(T[n][0]); work(T[n][0]); timed(f'theory-{n:02d}', theory, n)
    else:
        for k in names or ORDER:
            split(k); work(k)          # first: it empties the project
            for kind in ('often', 'seen'): timed(f'compare-{k}-{kind}', compare, k, kind)
    return took


def main():
    import faulthandler; faulthandler.enable(); what, *names = sys.argv[1:]
    from qgis.core import QgsApplication
    QgsApplication.setPrefixPath(os.environ.get('QGIS_PREFIX', '/app'), True); app = QgsApplication([], True); app.initQgis(); run(what, names); sys.stdout.flush(); os._exit(0)


if __name__ == '__main__': main()
