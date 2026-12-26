"""The map set of the HAND study: can areas that flood statistically teach HAND how high the water gets?

    theory.py [SHEETS...]     (runs in QGIS's Python; after research/mosaic.py and research/heights.py)
Every map compares a finished HAND flood with FEMA's zones, cell by cell. The two pages of charts come from research/figures.py.
"""
import json
import os
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent.parent / 'research')]; W = Path(os.environ['ATLAS']); D = W / 'data'
import numpy as np                                                                    # noqa: E402
from osgeo import gdal, ogr, osr                                                           # noqa: E402

from maps import atlas                                                                # noqa: E402
from maps.atlas_places import PLACES, frame                                           # noqa: E402

gdal.UseExceptions()
HIT, MISS, FALSE = '#1c5cab', '#eb6834', '#e9b8d6'
GAP = [(-1e9, 'Over 3 ft too high', '#2a78d6'), (-3, 'Right within 3 ft', '#8a8f98'), (3, '3 to 10 ft too low', '#f0a04b'), (10, '10 to 20 ft too low', '#d9501e'), (20, 'Over 20 ft too low', '#7a1c12')]


def read(path): d = gdal.Open(str(path)); return d.ReadAsArray(), (d.GetGeoTransform(), d.GetProjection())


SHEETS = {
    # number: place, map, title, what it says
    2: ('selma', 'raw100', '1% flood: HAND today against FEMA'),
    3: ('selma', 'gap', 'How far off HAND\'s levels are'),
    4: ('selma', 'spread100', 'Fix 1: let the big river fill its side valleys'),
    5: ('selma', 'rule100', 'Fix 2: a rule learned in 14 other cities'),
    6: ('selma', 'own500', 'Fix 3: learn from the 1% zone, predict the 0.2%'),
    7: ('montgomery', 'why', 'What HAND misses, and why'),
    8: ('saltlake', 'rule100', 'Where the idea fails today'),
}
WHERE = {'selma': 'Alabama River, Selma, Alabama', 'montgomery': 'Alabama River and Catoma Creek, Montgomery, Alabama', 'saltlake': 'Jordan River and canyon creeks, Salt Lake City, Utah'}


def sheet(number, out):
    from qgis.core import QgsCategorizedSymbolRenderer, QgsLineSymbol, QgsPalettedRasterRenderer, QgsRasterLayer, QgsRectangle, QgsRendererCategory, QgsVectorLayer
    from qgis.PyQt.QtGui import QColor
    from maps.common import extras, start, states
    from plugins.map_sheet.sheet import FEET_SCALES, Builder, Sheet
    key, kind, title = SHEETS[number]; p = PLACES[key]; made = W / 'made'; prj = start(f'Theory {number}', p.epsg); view, scale = frame(p, 317.8, 263.4, FEET_SCALES)
    zone, at = read(D / f'{key}-fema.tif'); score = json.loads((W / 'study' / f'mosaic-{key}.json').read_text()); known = (zone > 0) & (zone < 4); csi = lambda r: r['hit'] / (r['hit'] + r['false'] + r['miss']); found = lambda r: r['hit'] / (r['hit'] + r['miss'])      # noqa: E731
    back = QgsRasterLayer(str(D / f'{key}-base.tif'), 'USGS base map'); miles = lambda m: atlas.miles(atlas.covered(m * 1.0, at, view))      # noqa: E731
    how = {'found': 'Overlap is the area both show, divided by the area either shows: 1 is perfect, 0 is no match. The numbers above are for the whole study square, a little more than this map.'}
    year = 500 if kind == 'own500' else 100; name = 'FEMA\'s 1% zone' if year == 100 else 'FEMA\'s 1% and 0.2% zones together'
    if kind == 'gap':
        gap = {int(k): (b - a) * 3.28084 for k, (a, b) in json.loads((W / 'study' / 'heights.json').read_text())[key].items()}; path = made / f'{key}-gap.gpkg'; path.unlink(missing_ok=True); seen, lines = set(), []; kind_of = lambda i: max(k for k, c in enumerate(GAP) if gap[i] >= c[0])      # noqa: E731
        for huc in p.hucs:
            d = ogr.Open(str(D / 'huc' / huc / 'nwm_subset_streams.gpkg')); l = d.GetLayer(0); srs = l.GetSpatialRef().ExportToWkt()
            for f in l:
                i = int(f['ID'])
                if i in gap and i not in seen: seen.add(i); lines.append((i, float(f['order_'] or 1), bytes(f.GetGeometryRef().ExportToWkb())))
            f = l = d = None                                                          # features must go before their file
        o = ogr.GetDriverByName('GPKG').CreateDataSource(str(path)); t = o.CreateLayer('gap', osr.SpatialReference(srs), ogr.wkbMultiLineString); t.CreateField(ogr.FieldDefn('class', ogr.OFTInteger)); t.CreateField(ogr.FieldDefn('big', ogr.OFTReal))
        for i, big, shape in lines: g = ogr.Feature(t.GetLayerDefn()); g.SetGeometry(ogr.ForceToMultiLineString(ogr.CreateGeometryFromWkb(shape))); g['class'] = kind_of(i); g['big'] = big; t.CreateFeature(g)
        g = t = o = None; v = QgsVectorLayer(str(path), 'gap', 'ogr'); n = [sum(kind_of(i) == j for i in seen) for j in range(5)]; items = []
        from qgis.core import QgsProperty, QgsSymbolLayer
        for j, (_, label, color) in enumerate(GAP):
            s = QgsLineSymbol.createSimple({'color': '#ffffff', 'width': '2.4', 'capstyle': 'round'}); top = QgsLineSymbol.createSimple({'color': color, 'width': '1.6', 'capstyle': 'round'}); s.appendSymbolLayer(top.symbolLayer(0).clone())
            for k, extra in ((0, 0.8), (1, 0.0)): s.symbolLayer(k).setDataDefinedProperty(QgsSymbolLayer.Property.PropertyStrokeWidth, QgsProperty.fromExpression(f'0.7 + 0.28 * "big" + {extra}'))
            items.append(QgsRendererCategory(j, s, f'{label}: {n[j]} streams'))
        v.setRenderer(QgsCategorizedSymbolRenderer('class', items)); lay, legend = [v], [(v, 'HAND\'s 1% water level')]; values = np.array([gap[i] for i in seen]); low = float((values > 3).mean())
        facts = [(f'{low:.0%}', 'of streams more than 3 ft too low'), (f'{np.median(values):+.0f} ft', 'typical correction'), (str(len(seen)), 'streams with a FEMA study')]
        notes = ['For each stream, HAND was filled until its flood fit FEMA\'s 1% zone best. The color is how much higher that level is than the one NOAA\'s rating curve gives for the 1% flow.',
                 'The errors have a pattern. The Alabama River is a little too high. The small streams that join it are far too low: the river backs up into them, which their own small flow cannot explain. A pattern can be learned.',
                 'This level carries the errors of the flow and of FEMA\'s study too, not only those of the curve.']
    elif kind == 'why':
        from mosaic import near
        side, has = near(key, zone.shape); wet = atlas.depth(key, 100)[0] > 0; yes = zone == 1; miss = yes & ~wet; code = np.select([yes & wet, miss & ~has, miss & side, miss], [1, 2, 3, 4], 0)
        r = score['raw100']; parts = [r['miss_gone'] / r['miss'], r['miss_near'] / r['miss']]; label = ['Found by HAND', 'Missed: river cut out as a reservoir', 'Missed: a bigger river is close', 'Missed: other reasons']; color = [HIT, '#eb6834', '#f2c230', '#b04a8f']
        facts = [(f'{found(r):.0%}', 'of FEMA\'s zone found'), (f'{parts[0]:.0%}', 'of the misses: river cut out'), (f'{parts[1]:.0%}', 'of the misses: bigger river close')]
        notes = ['Here the Alabama River is a reservoir. NOAA\'s HAND leaves reservoirs out, so the largest flood on this map is not modeled at all. No rating curve can fix that.',
                 '"A bigger river is close": the stream joins a river with at least five times its 1% flow within 5 km (3 mi). The big river can back up into it. NOAA names backwater as a limit of its rating curves.',
                 'In all 15 cities, 34% of the missed area is beside rivers cut out as reservoirs and 29% is along streams with a bigger river close.']; legend_title = 'FEMA\'s 1% zone'
    else:
        a = atlas.depth(key, year)[0] if kind.startswith('raw') else read(D / f'{key}-{kind}.tif')[0]; wet = a > 0; yes = (zone == 1) | ((zone == 2) & (year == 500)); code = np.where(known, np.select([wet & yes, yes, wet], [1, 2, 3], 0), 0)
        label, color, legend_title = ['Both: HAND finds it', 'Only FEMA: HAND misses it', 'Only HAND: FEMA has it dry'], [HIT, MISS, FALSE], f'Against {name}'; r, old = score[kind] if kind in score else dict(zip(('hit', 'false', 'miss'), json.loads((W / 'study' / 'spread-chosen.json').read_text())['new'])), score[f'raw{year}']; before = kind.startswith('raw')
        facts = [(f'{csi(r):.2f}' if before else f'{csi(old):.2f} to {csi(r):.2f}', 'overlap' if before else 'overlap, before and after'), (f'{found(r):.0%}' if before else f'{found(old):.0%} to {found(r):.0%}', 'of FEMA\'s area found'), (f'{r["false"] / (r["hit"] + r["false"]):.0%}', 'of HAND\'s area is dry on FEMA\'s map')]
        notes = {'raw100': ['NOAA\'s terrain and rating curves as they are, with the 1% flow of each river. The Alabama River\'s own level is high enough (sheet T-3). Still, most of its valley stays dry.', 'Most of the orange ground drains to small streams. HAND floods it only with their small flows, although the river would fill it.'],
                 'rule100': ['The rule was learned from 14 other cities and never saw this one. It estimates how high the 1% flood gets from HAND\'s own level, the flow, the slope, the stream order and the size of the reach.', 'It finds much more of the valley, but it also lowers the Alabama River itself, and some ground HAND had right turns dry. Fixes 1 and 2 have to work together.'],
                 'spread100': ['No FEMA data went into this map. Every spot within 6 mi of a large river also gets the level of the nearest point on that river, if that is above the ground and connected.', 'How large (a 1% flow over 5,300 cfs) and how near were chosen in the other 14 cities.', 'The pink ground shows the next problem: the river\'s own level is too high here (sheet T-3), and now it spreads.', 'It is a first try. Over all 15 cities the overlap goes from 0.44 to 0.47. It hurts in Dallas (0.72 to 0.57), where levees hold the Trinity River back and this simple version ignores them.'],
                 'own500': ['Each reach was corrected with FEMA\'s 1% zone only. Then its larger 0.2% flow was sent through the corrected curve. FEMA\'s 0.2% zone was not used until this comparison.',
                            f'A fair warning: FEMA\'s 1% zone alone already overlaps this area by {csi(score["zone100 as 500"]):.2f}. Where FEMA has mapped a flood, its map is the better one. A corrected HAND is for all the flows FEMA never mapped.']}[kind]
        if key == 'saltlake':
            notes = ['The same rule makes this map worse. It raises the water in canyon creeks and in city streams that run in pipes and canals, and the flood spreads over ground FEMA has as dry.',
                     'Most reaches it learned from are in Alabama and Texas, with wet country and wide valleys. Utah\'s streams come out of steep canyons onto fans, where water spreads and sinks in. A rule has to know the landscape it is used in.', 'Part of the pink area may be real: FEMA did not study every small stream here.']
        notes.append(how['found'])
    if kind != 'gap':
        area = [miles(code == k) for k in range(1, len(label) + 1)]; lay = QgsRasterLayer(str(atlas.write(made / f'theory-{number}.tif', code.astype(np.uint8), at)), 'Comparison')
        lay.setRenderer(QgsPalettedRasterRenderer(lay.dataProvider(), 1, [QgsPalettedRasterRenderer.Class(k + 1, QColor(c), f'{n}, {a}') for k, (n, c, a) in enumerate(zip(label, color, area))])); lay.setOpacity(0.85); lay, legend = [lay], [(lay, legend_title)]
    where = made / f'{key}-state.gpkg'
    if not where.exists(): extras(where, p.epsg, states=[p.state])
    loc = states(where); prj.addMapLayers([*lay, back, loc])
    s = Sheet(title=title, subtitle=WHERE[key], project='Teaching HAND with flood zones', author='Harrison Stewart', date='25 December 2026', number=f'T-{number}', status='Research, not for design', notes=[*notes, 'A research map. Not for design, insurance or permits, and not a FEMA map.'],
              sources=['Terrain and rating curves: NOAA Office of Water Prediction, HAND 4.9, hosted by CIROH. Flows: USGS stream gauges and NOAA National Water Model statistics. Flood zones: FEMA National Flood Hazard Layer. Base map: USGS The National Map.'], revisions=[('0', '25 Dec 2026', 'First issue')], legend=legend, facts=facts, location=[loc])
    b = Builder(prj, s, QgsRectangle(*view), title, 'ANSI B (17 × 11 in)', scale, layers=[*lay, back], style='Flood study'); print(number, key, kind, facts, 'spare %.0f mm' % b.spare, b.export(out, 170), flush=True); assert b.spare >= 0, 'the panel is too full'


def main():
    import faulthandler; faulthandler.enable()
    from qgis.core import QgsApplication
    QgsApplication.setPrefixPath(os.environ.get('QGIS_PREFIX', '/app'), True); app = QgsApplication([], True); app.initQgis(); (W / 'pdf').mkdir(exist_ok=True)
    for n in map(int, sys.argv[1:] or SHEETS): sheet(n, W / 'pdf' / f'theory-{n}.{os.environ.get("KIND", "pdf")}')
    sys.stdout.flush(); os._exit(0)


if __name__ == '__main__':
    main()
