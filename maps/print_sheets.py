"""The flood atlas for white paper: US Letter pages that print on any home or office printer, in color or in black and white.

    print_sheets.py work PLACES...      the line work of a city (roads, names, streams, hills), once, as a clear picture
    print_sheets.py city PLACES...      twelve pages a city: overview, nine floods, a close-up, past floods
The flood is flat blue on white; the line work lies over it. Every page of a city uses the same picture, so the PDF holds it once.
Runs in QGIS's Python and inside TabGIS on a tablet (call `run(what, keys)` there: the application is already going). Folders: ATLAS, or `W`.
"""
import json
import math
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); W = Path(os.environ['ATLAS']); D, P, OUT = W / 'data', W / 'print', W / 'white'
import numpy as np                                                                    # noqa: E402
from osgeo import gdal                                                                # noqa: E402

from maps import atlas                                                                # noqa: E402
from maps.atlas_places import PLACES, YEARS, box, frame, middle, missing, root              # noqa: E402
from maps.paper import LEFT, SIDE, SOFT, Page                                         # noqa: E402

gdal.UseExceptions(); DAY = '27 December 2026'; DOTS = 400; SCALES = (6000, 12000, 18000, 24000, 36000, 48000, 60000, 72000, 84000, 96000, 108000, 120000, 144000, 192000, 240000, 288000, 336000, 384000, 432000, 480000)
BLUE = ['#d6eaf8', '#a3cfee', '#66a9dc', '#2f7cc0', '#12508f', '#06264d']
OFTEN = [('#06264d', '1 to 2-year floods'), ('#1d62a6', '5 to 10-year floods'), ('#4f97d1', '25 to 50-year floods'), ('#9ccaec', '100-year flood'), ('#dbecf9', '200 to 500-year floods')]
FOOT = 'Screening map from terrain (HAND) and estimated flows. Not for design, insurance or permits. Not a FEMA map. Harrison Stewart, ' + DAY + '. Terrain and curves: NOAA HAND 4.9 (CIROH). Flows: USGS gauges, NOAA National Water Model. Roads, streams, names: USGS The National Map. Built with TabGIS.'
CLOSE = {}                                                                            # places whose close-up is not in the middle: name: (lon, lat)


def look(key, close=False):
    """The square a page shows and its scale."""
    p = PLACES[key]
    if not close: return frame(p, SIDE, SIDE, SCALES)
    x, y = middle(p._replace(lon=CLOSE[key][0], lat=CLOSE[key][1])) if key in CLOSE else busiest(key); s = 24000; h = SIDE * s / 2000; return [x - h, y - h, x + h, y + h], s


def busiest(key):
    """The middle of the close-up: where the 1% flood meets most streets."""
    f = P / f'close-{key}.json'
    if f.exists(): return json.loads(f.read_text())
    from osgeo import ogr
    a, at = atlas.depth(key, 100); g = at[0]; m = gdal.GetDriverByName('MEM').Create('', a.shape[1], a.shape[0], 1, gdal.GDT_Byte); m.SetGeoTransform(g); m.SetProjection(at[1])
    for n in ('main', 'connect', 'local'):
        v = ogr.Open(str(part(key, n))) if part(key, n).exists() else None; l = v and v.GetLayer(0)
        if l: gdal.RasterizeLayer(m, [1], l, burn_values=[1])
    hit = ((m.ReadAsArray() > 0) & (a > 0)).astype(np.float32); s = np.pad(hit.cumsum(0).cumsum(1), ((1, 0), (1, 0))); h = int(SIDE * 24 / g[1] / 2); view, _ = frame(PLACES[key], SIDE, SIDE, SCALES)
    c0, c1, r0, r1 = (int((view[0] - g[0]) / g[1]) + h + 1, int((view[2] - g[0]) / g[1]) - h - 1, int((g[3] - view[3]) / -g[5]) + h + 1, int((g[3] - view[1]) / -g[5]) - h - 1); r, c = np.arange(r0, r1, 8), np.arange(c0, c1, 8); R, C = np.meshgrid(r, c, indexing='ij')
    n = s[R + h, C + h] - s[R - h, C + h] - s[R + h, C - h] + s[R - h, C - h]; i = np.unravel_index(int(n.argmax()), n.shape); xy = [float(g[0] + C[i] * g[1]), float(g[3] + R[i] * g[5])]; f.write_text(json.dumps(xy)); return xy


# --- the line work -------------------------------------------------------------------------------------------------------------------
def shade(key):
    f = OUT / 'made' / f'{root(key)}-shade.tif'
    if not f.exists():
        d = gdal.DEMProcessing('', str(D / f'{root(key)}-dem.tif'), 'hillshade', format='MEM', zFactor=1.6, azimuth=315, altitude=45, computeEdges=True); a = d.ReadAsArray(); q = np.clip((178 - a.astype(float)) / 178, 0, 1); atlas.write(f, np.where(a > 0, np.digitize(q, [.06, .14, .24, .36, .5]), 0).astype(np.uint8), (d.GetGeoTransform(), d.GetProjection()))
    return f


def part(key, name): return P / 'parts' / f'{root(key)}-{name}.fgb'                     # sheets of a large area draw from its files: FlatGeobuf finds what is near


def split(key):
    """One small file a layer: many layers of one GeoPackage, opened again and again, trip over SQLite's side files."""
    from osgeo import ogr
    if not (P / f'{key}.gpkg').exists(): return                                      # split already, on another machine
    (P / 'parts').mkdir(exist_ok=True); d = ogr.Open(str(P / f'{key}.gpkg')); names = [d.GetLayer(i).GetName() for i in range(d.GetLayerCount())]; d = None
    for n in names:
        if not part(key, n).exists(): gdal.VectorTranslate(str(part(key, n)), str(P / f'{key}.gpkg'), format='FlatGeobuf', layers=[n]).Close()


def town_points(key, view, edge):
    """One name a town, in the middle of what the page shows of it."""
    from qgis.core import QgsFeature, QgsGeometry, QgsRectangle, QgsVectorLayer
    if not part(key, 'towns').exists(): return None
    import re
    from maps.common import vector
    w = (view[2] - view[0]) * edge; clip = QgsGeometry.fromRect(QgsRectangle(view[0] + 1.6 * w, view[1] + w, view[2] - 1.6 * w, view[3] - w)); by = {}
    for f in vector(part(key, 'towns'), 'towns', 'towns').getFeatures(): by.setdefault(re.sub(r'^(City|Town|Village|Municipality|Metro Township|Census Designated Place) of | (city|town|CDP)$', '', f['gaz_name']), []).append(f.geometry())
    v = QgsVectorLayer(f'Point?crs=EPSG:{PLACES[key].epsg}&field=name:string&field=size:double', 'towns', 'memory'); out = []
    for name, shapes_ in by.items():
        inside = [q for g in shapes_ for q in (g.asMultiPoint() if g.isMultipart() else [g.asPoint()]) if clip.contains(QgsGeometry.fromPointXY(q))]
        if not inside: continue
        x, y = (sum(q[i] for q in inside) / len(inside) for i in (0, 1)); f = QgsFeature(v.fields()); f.setAttributes([name, len(inside)]); f.setGeometry(QgsGeometry.fromPointXY(min(inside, key=lambda q: (q[0] - x) ** 2 + (q[1] - y) ** 2))); out.append(f)
    v.dataProvider().addFeatures(out); v.updateExtents(); return v


def beside_names(shape, key, view, side, size):
    """The middle of a shape, or of what the town names leave free of it: the place for its number. side: mm of the map; size: mm of the number."""
    from qgis.core import QgsGeometry, QgsRectangle
    mm = (view[2] - view[0]) / side; v = town_points(key, view, 0.05); free = QgsGeometry(shape)
    for f in v.getFeatures() if v else ():
        q = f.geometry().asPoint(); w, h = (1.0 * len(f['name']) + 1 + size / 2) * mm, (3.4 + size / 2) * mm; free = free.difference(QgsGeometry.fromRect(QgsRectangle(q[0] - w, q[1] - h, q[0] + w, q[1] + h)))
    if free.isEmpty() or free.equals(shape): free = shape
    q, room = free.poleOfInaccessibility(mm / 4); return q if room > 1.2 * mm else shape.poleOfInaccessibility(mm / 4)[0]


def lines(key, close):
    """The layers of the line work, first on top."""
    from qgis.core import Qgis, QgsFillSymbol, QgsPalettedRasterRenderer, QgsPalLayerSettings, QgsRasterLayer, QgsSingleSymbolRenderer, QgsVectorLayerSimpleLabeling
    from qgis.PyQt.QtGui import QColor
    from maps.common import label, line, rules, text, vector
    view, s = look(key, close); close, far = s <= 40000, s >= 200000; k = 1.5 if close else 0.72 if far else 1.0; out = {}; gray, mid = '#3c3c3c', '#7a7a7a'      # three ways to draw: streets with names, a city, a whole region
    get = lambda n: vector(part(key, n), n, n) if part(key, n).exists() else None         # noqa: E731
    v = town_points(key, view, 0.05 if close else 0.07)
    if v:
        label(v, 'upper("name")', text(7.6 if far else 9.5, True, '#000000', width=1.0, spacing=0.4), priority=10); s = v.labeling().settings(); s.placement = Qgis.LabelPlacement.AroundPoint if far else Qgis.LabelPlacement.OverPoint; v.setLabeling(QgsVectorLayerSimpleLabeling(s)); out['towns'] = v
        from qgis.core import QgsNullSymbolRenderer
        v.setRenderer(QgsNullSymbolRenderer())
    v = None if far else get('places')
    if v:
        from qgis.core import QgsNullSymbolRenderer
        label(v, '"gaz_name"', text(6.4 if close else 5.6, False, '#222222', width=0.7, italic=True), priority=2, every=0); v.setRenderer(QgsNullSymbolRenderer()); out['places'] = v; s = v.labeling().settings(); s.placement = Qgis.LabelPlacement.OverPoint; t = s.thinningSettings(); t.setMinimumFeatureSize(0); t.setMaximumNumberLabels(400 if close else 26); t.setLimitNumberLabelsEnabled(True); s.setThinningSettings(t); v.setLabeling(QgsVectorLayerSimpleLabeling(s))
    ref = "CASE WHEN \"interstate\" IS NOT NULL THEN 'I-' || regexp_replace(\"interstate\", '[^0-9A-Za-z].*', '') WHEN \"us_route\" IS NOT NULL THEN 'US ' || regexp_replace(\"us_route\", '[^0-9A-Za-z].*', '') WHEN \"state_route\" IS NOT NULL THEN 'Hwy ' || regexp_replace(\"state_route\", '[^0-9A-Za-z].*', '') ELSE \"name\" END"
    for n, w, case, size in (('highways', 0.62, 0.17, 6.4), ('main', 0.34, 0.12, 5.8)):
        v = get(n)
        if v: rules(v, [(n, '', line('#ffffff', w * k, casing=(gray, case)))]); label(v, ref, text(size, True, '#111111', width=0.8), along=True, every=55 if n == 'highways' else 70, priority=7 if n == 'highways' else 6); out[n] = v
    v = None if far else get('connect')
    if v: rules(v, [('connect', '', line(gray if close else '#5a5a5a', 0.3 * k if close else 0.16))]); label(v, '"name"', text(6 if close else 4.9, False, '#222222', width=0.6), along=True, distance=0.3, every=70, priority=4); out['connect'] = v
    v = None if far else get('local')
    if v:
        rules(v, [('local', '', line('#8c8c8c' if close else '#b4b4b4', 0.18 if close else 0.07))]); out['local'] = v
        if close: label(v, '"name"', text(4.6, False, '#333333', width=0.5), along=True, distance=0.2, every=60, priority=2)
    v = get('rail')
    if v: rules(v, [('rail', '', line('#4a4a4a', 0.12)), ('ties', '', line('#4a4a4a', 0.55 * k, dash='0.12;1.6', cap='flat'))]); out['rail'] = v
    v = get('streams')
    if v:
        rules(v, [('stream', '"ftype" IN (460, 558) AND ("gnis_name" IS NOT NULL' + (')' if far else ' OR "visibilityfilter" >= 250000)'), line('#0b3c6f', 0.24 * k))] + ([] if far else [('small', '"ftype" = 460 AND "gnis_name" IS NULL AND "visibilityfilter" < 250000', line('#0b3c6f', 0.1 * k)), ('canal', '"ftype" = 336', line('#0b3c6f', 0.13 * k, dash='1.6;0.7', cap='flat'))]))
        label(v, '"gnis_name"', text(6.8 if close else 6.0, False, '#06264d', width=0.8, italic=True), along='curved', distance=0.4, every=85, priority=8); out['streams'] = v
    for n in ('rivers', 'water'):
        v = get(n)
        if v:
            v.setSubsetString('"ftype" IN (390, 436)' if n == 'water' else '"ftype" = 460'); v.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#0b3c6f', 'outline_width': '0.12'}))); out[n] = v
            if far: rules(v, [(n, '$area > 600000', QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#0b3c6f', 'outline_width': '0.12'}))])      # ponds would cover a region with dots
            if n == 'water': label(v, 'CASE WHEN $area > ' + ('2000000' if far else '60000') + ' THEN "gnis_name" END', text(6, False, '#06264d', width=0.8, italic=True), priority=6)
    r = QgsRasterLayer(str(shade(key)), 'Hills'); r.setRenderer(QgsPalettedRasterRenderer(r.dataProvider(), 1, [QgsPalettedRasterRenderer.Class(i, QColor(0, 0, 0, a), str(i)) for i, a in enumerate((10, 20, 31, 44, 58), 1)])); out['hills'] = r
    for n, far in (('highways', 34), ('main', 42), ('connect', 40), ('local', 45), ('streams', 45), ('places', 500), ('water', 40)):      # the same name not twice close together
        if n in out and out[n].labeling():
            t = (q := out[n].labeling().settings()).thinningSettings()
            if hasattr(t, 'setMinimumDistanceToDuplicate'): t.setAllowDuplicateRemoval(True); t.setMinimumDistanceToDuplicate(far); t.setMinimumDistanceToDuplicateUnit(Qgis.RenderUnit.Millimeters); q.setThinningSettings(t); out[n].setLabeling(QgsVectorLayerSimpleLabeling(q))
    return [out[n] for n in ('towns', 'places', 'streams', 'highways', 'main', 'connect', 'rail', 'local', 'rivers', 'water', 'hills') if n in out]


def work(key, close=False, dots=None):
    """The picture of the line work, clear where nothing is drawn."""
    f = OUT / 'made' / f'{key}-{"close" if close else "work"}.png'
    if f.exists(): return f
    from qgis.core import Qgis, QgsMapRendererParallelJob, QgsMapSettings, QgsRectangle
    from qgis.PyQt.QtCore import QSize, Qt
    from qgis.PyQt.QtGui import QColor
    from maps.common import start
    dots = dots or DOTS; (OUT / 'made').mkdir(parents=True, exist_ok=True); prj = start(f'{key} line work', PLACES[key].epsg); every = lines(key, close); prj.addMapLayers(every); view, _ = look(key, close); s = QgsMapSettings(); n = round(SIDE / 25.4 * dots); s.setLayers(every); s.setDestinationCrs(prj.crs()); s.setExtent(QgsRectangle(*view)); s.setOutputSize(QSize(n, n)); s.setOutputDpi(dots); s.setBackgroundColor(QColor(Qt.GlobalColor.transparent)); s.setTransformContext(prj.transformContext()); s.setFlag(Qgis.MapSettingsFlag.Antialiasing, True); s.setFlag(Qgis.MapSettingsFlag.UseAdvancedEffects, False)
    j = QgsMapRendererParallelJob(s); j.start(); j.waitForFinished(); im = j.renderedImage(); im.setDotsPerMeterX(round(dots / 0.0254)); im.setDotsPerMeterY(round(dots / 0.0254)); e = [x.message for x in j.errors()]
    if e: print('  drawing said:', e[:3])
    im = clean(im)
    if not im.save(str(f)): raise RuntimeError(f'could not write {f}')
    return f


def clean(im):
    """The same picture in the few colors it is drawn with, and 16 steps of transparency. Looks the same in print and takes a third of the room."""
    from qgis.PyQt.QtGui import QImage
    x = im.dotsPerMeterX(); im = im.convertToFormat(QImage.Format.Format_RGBA8888); w, h = im.width(), im.height(); b = im.constBits(); b.setsize(im.sizeInBytes()); a = np.frombuffer(b, np.uint8).reshape(h, im.bytesPerLine())[:, :w * 4].reshape(h, w, 4).copy()
    ink = np.array([[0, 0, 0], [255, 255, 255], [60, 60, 60], [90, 90, 90], [122, 122, 122], [150, 150, 150], [180, 180, 180], [215, 215, 215], [11, 60, 111], [6, 38, 77], [120, 145, 170]], np.int32)
    seen, back = np.unique(a[..., 0].astype(np.uint32) << 16 | a[..., 1].astype(np.uint32) << 8 | a[..., 2], return_inverse=True); c = np.stack([seen >> 16, seen >> 8 & 255, seen & 255], 1).astype(np.int32); near = np.concatenate([((c[i:i + 100000, None] - ink) ** 2).sum(2).argmin(1) for i in range(0, len(c), 100000)]); a[..., :3] = ink[near].astype(np.uint8)[back.reshape(h, w)]; a[..., 3] = (a[..., 3].astype(np.uint16) + 8) // 17 * 17; a[a[..., 3] == 0] = 0
    out = QImage(a.tobytes(), w, h, 4 * w, QImage.Format.Format_RGBA8888).copy(); out.setDotsPerMeterX(x); out.setDotsPerMeterY(x); return out


def over(page, picture):
    """Lays the line work on the page's map."""
    from qgis.core import QgsLayoutItemPicture, QgsLayoutMeasurement
    m = page.map; p = QgsLayoutItemPicture(page.layout); p.setPicturePath(str(picture)); p.setResizeMode(QgsLayoutItemPicture.ResizeMode.Stretch); page.put(p, m.pos().x(), m.pos().y(), m.rect().width(), m.rect().height()); page.layout.moveItemToBottom(p); page.layout.moveItemToBottom(m); return p


# --- pages ---------------------------------------------------------------------------------------------------------------------------
def raster(path, a, at, colors):
    """A map of classes 1, 2, 3... in flat colors."""
    from qgis.core import QgsPalettedRasterRenderer, QgsRasterLayer
    from qgis.PyQt.QtGui import QColor
    r = QgsRasterLayer(str(atlas.write(path, a.astype(np.uint8), at)), 'Map'); r.setRenderer(QgsPalettedRasterRenderer(r.dataProvider(), 1, [QgsPalettedRasterRenderer.Class(i, QColor(c), str(i)) for i, c in enumerate(colors, 1)])); return r


def fit(page, notes, x, y, w, low=None, sizes=(7.2, 6.8, 6.4, 6.0, 5.6)):
    """The notes in the largest letters that fit."""
    low = low or page.low
    for size in sizes:
        if y + sum(page.lines(n, w, size) * size * 0.3528 * 1.37 + 1.1 for n in notes) <= low: break
    else: print('  !! notes too long', page.layout.name())
    for n in notes: y = page.words(n, x, y, w, size, gap=1.1)
    return y


def tag(key): return PLACES[key].code or f'{atlas.STATE[PLACES[key].state]}-{[k for k in PLACES if PLACES[k].state == PLACES[key].state].index(key) + 1}'


def signs(page, x, y, w):
    """What the lines mean."""
    y = page.head('Lines', x, y, w)
    for i, (what, width, c, casing) in enumerate((('Highway', 0.62, '#ffffff', '#3c3c3c'), ('Street', 0.25, '#5a5a5a', None), ('Stream', 0.3, '#0b3c6f', None))):
        q = x + i * w / 3
        if casing: page.box(q, y + 1.0, 4.4, width + 0.34, c, 0.17, casing)
        else: page.rule(y + 1.4, width, q, 4.4, c)
        page.text(what, q + 5.4, y - 0.4, w / 3 - 5, 3.6, 6.2)
    return y + 4.6


def flood(key, year, close=False):
    from maps.common import start
    p = PLACES[key]; prj = start(f'{p.city} {year}', p.epsg); view, scale = look(key, close); a, at = atlas.depth(key, year) if year else (None, None); i = (0, *YEARS).index(year); name = f'{key}-{10 if close else i:02d}'
    if year: code = np.where(a > 0, atlas.steps(a, atlas.LIMITS) + np.uint8(1), np.uint8(0)); lay = raster(OUT / 'made' / f'{name}.tif', code, at, BLUE)
    else:
        code = None
        for j, y in reversed(list(enumerate(YEARS))): d, at = atlas.depth(key, y); code = np.zeros(d.shape, np.uint8) if code is None else code; code[d > 0] = (1, 1, 2, 2, 3, 3, 4, 5, 5)[j]
        lay = raster(OUT / 'made' / f'{name}.tif', code, at, [c for c, _ in OFTEN])
    prj.addMapLayer(lay); area = atlas.covered(code, at, view); title = 'How often it floods' if not year else f'{year}-year flood' + (', close-up' if close else ''); number = f'{tag(key)}.{10 if close else i}'
    g = Page(prj, name, title, f'{p.what}, {p.city}, {p.state}', number, view, [lay], scale, foot=FOOT); over(g, work(key, close)); y0, c = g.y, 60.0; x1, x2, x3 = LEFT, LEFT + 50, LEFT + 119; w3 = g.wide - 119
    y = g.head('Smallest flood that reaches a spot' if not year else 'Depth of water', x1, y0, 50); y = g.swatches(OFTEN if not year else list(zip(BLUE, atlas.NAMES)), x1, y, 50); signs(g, x1, max(y + 1.2, y0 + 30.6), 46)
    past = year and atlas.past_curve(key, year); deep = float(np.percentile(a[a > 0], 99.9)) if year and (a > 0).any() else 0
    facts = [(atlas.miles(area), 'under water in the 500-year flood')] if not year else [(atlas.CHANCE[year], 'chance in any year'), (atlas.miles(area), 'under water on this map'), ('over 20 ft' if past else 'under 1 ft' if deep < 1 else f'{deep:,.0f} ft', 'deepest' + (', see notes' if past else ''))]
    y = g.facts(facts, x2, y0 - 0.6, 64)
    if not close: y = g.head('Under water on this map, square miles', x2, y + 0.8, 64); g.bars(atlas.growth(key, view), [str(v) for v in YEARS], YEARS.index(year) if year else -1, x2, y, 64, 14.5, 'Return period in years')
    else: g.words(f'The part of the city where this flood meets the most streets, {("two", "three", "four", "five")[round(look(key)[1] / scale) - 2]} times as large as on the other pages.', x2, y + 1, 62)
    notes = [*missing(key)]
    if past: notes.append('One or more large rivers carry more than NOAA\'s rating curve covers. Their depth stops at the end of the curve, 83 ft, and is not reliable.')
    notes.append(atlas.followed(key) + (' The 1-year flood is the flow that 99 years in 100 exceed.' if year == 1 else ' Floods over 50 years reach past most records and are rough.' if not year or year >= 100 else '')); notes.append('Areas include the rivers themselves. Dams, storm drains and blocked bridges are not modeled.'); y = g.head('Notes', x3, y0, w3); fit(g, notes, x3, y, w3)
    g.export(OUT / 'pages' / f'{name}.pdf'); return name


def past(key):
    """Where it has flooded: insurance claims by block group, flood reports, and water seen from space."""
    from qgis.core import QgsFeature, QgsField, QgsFillSymbol, QgsGeometry, QgsMarkerSymbol, QgsPointXY, QgsRendererCategory, QgsCategorizedSymbolRenderer, QgsSingleSymbolRenderer, QgsVectorLayer
    from osgeo import osr
    from maps.common import start, vector
    p = PLACES[key]; prj = start(f'{p.city} past floods', p.epsg); view, scale = look(key); rows = json.loads((P / f'claims-{key}.json').read_text()); count, paid, years = {}, 0, {}
    for b, day, _, dollars, _ in rows: count[b] = count.get(b, 0) + 1; paid += dollars; years[day[:4]] = years.get(day[:4], 0) + 1
    limits = (1, 5, 20, 100, 400); names = ('1 to 4', '5 to 19', '20 to 99', '100 to 399', '400 or more'); fills = ('#fde3cf', '#fbb886', '#f0803c', '#bf4a12', '#6b2405'); v = vector(part(key, 'blocks'), 'blocks', 'Claims'); cats, used = [], set()
    by = {b: sum(n >= l for l in limits) for b, n in count.items()}; expr = 'CASE ' + ' '.join(f"WHEN \"geoid\" IN ({','.join(repr(b) for b, k in by.items() if k == j)}) THEN {j}" for j in range(1, 6) if j in by.values()) + ' ELSE 0 END' if by else '0'
    for j in range(6): cats.append(QgsRendererCategory(j, QgsFillSymbol.createSimple({'color': fills[j - 1] if j else '#ffffff', 'outline_color': '#9a9a9a', 'outline_width': '0.09'}), names[j - 1] if j else 'None'))
    v.setRenderer(QgsCategorizedSymbolRenderer(expr, cats)); lays = [v]; a, at = atlas.depth(key, 100); seen = D / f'{key}-seen.tif'
    edge = atlas.shapes(OUT / 'made' / f'{key}-edge.gpkg', (a > 0).astype(np.uint8), at); e = vector(edge, 'zones', 'Modeled 100-year flood'); e.setRenderer(QgsSingleSymbolRenderer(hatch())); lays.insert(0, e)
    if seen.exists():
        d = gdal.Open(str(seen)); s = d.ReadAsArray(); s = np.where((s > 100) | (s < 1), 0, 1).astype(np.uint8); q = (d.GetGeoTransform(), d.GetProjection()); lake = atlas.lake(key, q, s.shape)
        if lake is not None: s[lake] = 0
        m_ = gdal.GetDriverByName('MEM').Create('', s.shape[1], s.shape[0], 1, gdal.GDT_Byte); band = m_.GetRasterBand(1); band.WriteArray(s); gdal.SieveFilter(band, None, band, 200, 8); s = m_.ReadAsArray(); band = m_ = None      # specks are mostly dark roofs
        lays.insert(0, raster(OUT / 'made' / f'{key}-satellite.tif', s, q, ['#06264d']))
    events = [r for r in json.loads((P / 'storms.json').read_text()) if r['place'] == key]; t = osr.CoordinateTransformation(*(srs(x) for x in (4326, p.epsg))); spots = {}
    for r in events: x, y, _ = t.TransformPoint(r['lon'], r['lat']); spots.setdefault((round(x / 150), round(y / 150)), [x, y, 0])[2] += 1
    m = QgsVectorLayer(f'Point?crs=EPSG:{p.epsg}&field=n:integer', 'Reports', 'memory'); feats = []
    for x, y, n in spots.values(): f = QgsFeature(m.fields()); f.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(x, y))); f.setAttributes([n]); feats.append(f)
    m.dataProvider().addFeatures(feats); m.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({'name': 'triangle', 'size': '3.2', 'color': '#ffffff', 'outline_color': '#000000', 'outline_width': '0.45'}))); lays.insert(0, m); prj.addMapLayers(lays)
    name = f'{key}-11'; g = Page(prj, name, 'Where it has flooded before', f'{p.what}: claims, flood reports, and water seen from space' if p.of else f'{p.city}, {p.state}: insurance claims since 1978, flood reports since 1996, water seen from space since 1984', f'{tag(key)}.11', view, lays, scale, foot=FOOT.replace('Flows:', 'Claims: OpenFEMA NFIP. Reports: NOAA Storm Events. Satellites: EC JRC/Google. Flows:').replace(' Harrison Stewart, ' + DAY + '.', ' H. Stewart.')); over(g, work(key))
    y0 = g.y; x2, x3 = LEFT + 50, LEFT + 119; w3 = g.wide - 119; y = g.head('Insurance claims by block group', LEFT, y0, 50); y = g.swatches([('#ffffff', 'None'), *zip(fills, names)], LEFT, y, 48, 3.7, 6.4)
    y = g.swatches([(hatch(), 'Modeled 100-year flood'), ('#06264d', 'Water seen from space')], LEFT, y + 0.6, 48, 3.7, 6.4); from qgis.core import QgsLayoutItemShape
    s = QgsLayoutItemShape(g.layout); s.setShapeType(QgsLayoutItemShape.Shape.Triangle); s.setSymbol(QgsFillSymbol.createSimple({'color': '#ffffff', 'outline_color': '#000000', 'outline_width': '0.35'})); g.put(s, LEFT + 2.2, y + 0.2, 2.8, 2.6); g.text('Flood report', LEFT + 8.6, y, 40, 3.7, 6.4, middle=True)
    y = g.facts([(f'{len(rows):,}', 'claims on this map'), (money(paid), 'paid, in dollars of the time'), (str(len(events)), 'flood reports')], x2, y0 - 0.6, 64); top = sorted(years.items(), key=lambda q: -q[1])[:8]; top.sort(); y = g.head('The years with most claims', x2, y + 0.8, 64)
    if top: g.bars([n for _, n in top], [q for q, _ in top], -1, x2, y, 64, 14.5, 'Claims in the year of the flood', whole=True)
    inside = json.loads((P / 'history.json').read_text()).get(root(key)) if (P / 'history.json').exists() else None; y = g.head('How to read it', x3, y0, w3); notes = []
    if inside and inside.get('text'): notes.append(inside['text'])
    notes += ['A claim is placed by block group, not by address, to protect privacy: the whole block group is colored. Only insured buildings are counted, so few claims do not mean few floods.', 'Many claims come from rain that could not drain, away from any river. HAND does not model that.', 'Satellites pass every 8 to 16 days and cannot see through clouds or trees. They show mostly lakes and lasting water.']
    fit(g, notes, x3, y, w3)
    g.export(OUT / 'pages' / f'{name}.pdf'); return name


def hatch(color='#12508f', apart=1.0, width=0.14, angle=45):
    """Thin slanted lines with an outline: can lie over colors without changing them."""
    from qgis.core import QgsFillSymbol, QgsLinePatternFillSymbolLayer, QgsLineSymbol
    s = QgsFillSymbol.createSimple({'style': 'no', 'outline_color': color, 'outline_width': '0.2'}); p = QgsLinePatternFillSymbolLayer(); p.setLineAngle(angle); p.setDistance(apart); p.setSubSymbol(QgsLineSymbol.createSimple({'color': color, 'width': str(width)})); s.appendSymbolLayer(p); return s


def money(v): return f'${v / 1e9:.2f} B' if v >= 1e9 else f'${v / 1e6:.0f} M' if v >= 1e7 else f'${v / 1e6:.1f} M' if v >= 1e6 else f'${v / 1e3:.0f} K' if v >= 1e3 else f'${v:.0f}'


def srs(epsg):
    from osgeo import osr
    s = osr.SpatialReference(); s.ImportFromEPSG(epsg); s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER); return s


def run(what, keys=(), only=(), close=True):
    """Does the work and returns the seconds for every page."""
    (OUT / 'made').mkdir(parents=True, exist_ok=True); (OUT / 'pages').mkdir(exist_ok=True); took = {}
    def timed(name, f, *a):
        t = time.time(); f(*a); took[name] = round(time.time() - t, 2); print(f'{name:22} {took[name]:6.1f} s', flush=True)
    for key in keys or PLACES:
        split(key)
        if what in ('work', 'city'): timed(f'{key} line work', work, key)
        if what in ('work', 'city') and close: timed(f'{key} close line work', work, key, True)
        if what == 'city':
            for i, y in enumerate((0, *YEARS)):
                if not only or i in only: timed(f'{key}-{i:02d}', flood, key, y)
            if close and (not only or 10 in only): timed(f'{key}-10', flood, key, 100, True)
            if not only or 11 in only: timed(f'{key}-11', past, key)
    return took


def main():
    import faulthandler; faulthandler.enable(); what, *keys = sys.argv[1:]
    from qgis.core import QgsApplication
    QgsApplication.setPrefixPath(os.environ.get('QGIS_PREFIX', '/app'), True); app = QgsApplication([], True); app.initQgis(); run(what, keys, [int(v) for v in os.environ.get('ONLY', '').split(',') if v]); sys.stdout.flush(); os._exit(0)


if __name__ == '__main__': main()
