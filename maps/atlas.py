"""The flood atlas: the 1 to 500-year floods of fifteen cities, in the drawing styles of the Engineering Map Sheet plugin.

    atlas.py base PLACE       the background map from the USGS, once
    atlas.py sheets PLACE     an overview and nine floods, one PDF each
    atlas.py styles PLACE     one flood in every style
The depths come from atlas_floods.py. Runs in QGIS's own Python, without a window.
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); W = Path(os.environ['ATLAS'])
import numpy as np                                                                    # noqa: E402
from osgeo import gdal, ogr, osr                                                      # noqa: E402

from maps.atlas_places import PLACES, YEARS, box, frame, missing                                       # noqa: E402

gdal.UseExceptions(); FT = 1 / 0.3048; D = W / 'data'
LIMITS = [1, 3, 6, 10, 20]
NAMES = ['Under 1 ft', '1 to 3 ft', '3 to 6 ft', '6 to 10 ft', '10 to 20 ft', 'Over 20 ft']
WATER = ['#a5d3f3', '#74b6e6', '#4597d3', '#2170b5', '#114c8c', '#08264f']
DEPTH = {'Topographic': ['#4aa9ea', '#2389d8', '#1569ba', '#0f4e96', '#0a3570', '#051c45'], 'Blueprint': ['#4fb0ea', '#7cc8f3', '#a3dbf9', '#c6eafd', '#e4f6ff', '#ffffff'], 'Night operations': ['#ffe873', '#ffbf33', '#ff8a1f', '#f4511e', '#c51162', '#7b1fa2'],
         'Model output': ['#a6f0ff', '#54cdf7', '#1f94ee', '#1c5fd6', '#2c2fa3', '#4a0d73']}
OFTEN = {'Blueprint': ['#ffffff', '#def5ff', '#bfe9fe', '#9bd7f8', '#79c1f0', '#5cabe3', '#4593d2', '#347dbd', '#2a69a6'],
         'Night operations': ['#6a1b9a', '#9c1486', '#c51162', '#e53935', '#f4511e', '#fb7b1d', '#ffa726', '#ffca3a', '#ffe873'],
         'Model output': ['#4a0d73', '#3a2391', '#2c3fae', '#1f5fd0', '#1f80e2', '#2fa2f0', '#54c0f5', '#80d9fa', '#a6f0ff']}
BLUES = ['#08264f', '#0f3f78', '#1a5a9c', '#2f76b8', '#4c93cf', '#6fafde', '#94c8ea', '#b6dbf2', '#d5eaf8']
STATE = {'Utah': 'UT', 'Texas': 'TX', 'Alabama': 'AL'}
CHANCE = {1: '99%', 2: '50%', 5: '20%', 10: '10%', 25: '4%', 50: '2%', 100: '1%', 200: '0.5%', 500: '0.2%'}


def base(key):
    """The USGS background, put together from its public map tiles."""
    p = PLACES[key]
    for name, service in ((key, 'USGSImageryOnly' if p.style == 'Model output' else 'USGSTopo'),):
        out = D / f'{name}-base.tif'
        if out.exists():
            continue
        xml = (f'<GDAL_WMS><Service name="TMS"><ServerUrl>https://basemap.nationalmap.gov/arcgis/rest/services/{service}/MapServer/tile/${{z}}/${{y}}/${{x}}</ServerUrl></Service><DataWindow><UpperLeftX>-20037508.34</UpperLeftX>'
               '<UpperLeftY>20037508.34</UpperLeftY><LowerRightX>20037508.34</LowerRightX><LowerRightY>-20037508.34</LowerRightY><TileLevel>15</TileLevel><TileCountX>1</TileCountX><TileCountY>1</TileCountY><YOrigin>top</YOrigin></DataWindow>'
               '<Projection>EPSG:3857</Projection><BlockSizeX>256</BlockSizeX><BlockSizeY>256</BlockSizeY><BandsCount>3</BandsCount><MaxConnections>2</MaxConnections><Timeout>30</Timeout></GDAL_WMS>')
        for turn in range(6):                                                         # their server has a bad moment now and then
            try:
                gdal.Warp(str(out) + '.part', gdal.Open(xml), format='GTiff', dstSRS=f'EPSG:{p.epsg}', outputBounds=box(p), xRes=3.6, yRes=3.6, resampleAlg='cubic', creationOptions=['COMPRESS=DEFLATE', 'TILED=YES', 'PHOTOMETRIC=RGB']); break
            except RuntimeError as e:
                Path(str(out) + '.part').unlink(missing_ok=True); print('again:', str(e)[:90].replace('\n', ' ')); time.sleep(5 + 10 * turn)
        else:
            raise SystemExit(f'no base map for {key}')
        os.rename(str(out) + '.part', out); print(key, service, out.stat().st_size >> 20, 'MB')


def curves(folder):
    """NOAA's rating curves without the few broken ones: some small streams carry almost nothing even 83 ft deep, and would drown their valley in any flood."""
    from plugins.hand_modeler import model
    tab = model.ratings(folder)
    for r in tab.values():
        for i, (s, q) in r.curve.items():
            if s.max() > 20 and not np.nanmax(np.where(np.isfinite(q), q, 0)) >= 20: r.lake.add(i)      # as with a reservoir: not modeled
    return tab


def depth(key, years):
    """Feet of water, the deepest of the watersheds that meet here."""
    p = PLACES[key]; best = None; joined = (D / f'{key}-all-{years}.tif').exists()             # research/metro.py puts the watersheds of a large area together
    for h in ('all',) if joined else p.hucs:
        d = gdal.Open(str(D / f'{key}-{h}-{years}.tif')); b = d.GetRasterBand(1); g = d.GetGeoTransform(); f = round(p.cell / g[1]); a = b.ReadAsArray(buf_xsize=d.RasterXSize // f, buf_ysize=d.RasterYSize // f).astype(np.float32); n = b.GetNoDataValue()
        a[~np.isfinite(a) | (a <= 0) | (a == n if n is not None else False)] = 0; best = a if best is None else np.maximum(best, a); at = (g[0], g[1] * f, 0, g[3], 0, g[5] * f), d.GetProjection(); b = d = None
    if joined: return best * np.float32(FT), at
    mask = lake(key, at, best.shape)
    if mask is not None: best[mask] = 0
    return best * np.float32(FT), at


def lake(key, at, shape):
    """A watershed can end in the middle of a lake. The lake itself is no flood."""
    if not PLACES[key].lake: return None
    out = D / f'{key}-lake.gpkg'
    if not out.exists():
        import urllib.parse, urllib.request
        q = urllib.parse.urlencode(dict(where=f"gnis_name='{PLACES[key].lake}'", outFields='gnis_name', outSR=4326, f='geojson', geometry='%f,%f' % (PLACES[key].lon - .08, PLACES[key].lat), geometryType='esriGeometryPoint', inSR=4326, distance=30, units='esriSRUnit_Kilometer'))
        for layer in (12, 10):
            data = urllib.request.urlopen(f'https://hydro.nationalmap.gov/arcgis/rest/services/nhd/MapServer/{layer}/query?{q}', timeout=60).read().decode()
            if len(json.loads(data).get('features', [])): break
        gdal.FileFromMemBuffer('/vsimem/lake.json', data.encode()); gdal.VectorTranslate(str(out), '/vsimem/lake.json', format='GPKG', layerName='lake', dstSRS=f'EPSG:{PLACES[key].epsg}').Close()
    m = gdal.GetDriverByName('MEM').Create('', shape[1], shape[0], 1, gdal.GDT_Byte); m.SetGeoTransform(at[0]); m.SetProjection(at[1]); v = gdal.OpenEx(str(out)); gdal.RasterizeLayer(m, [1], v.GetLayer(0), burn_values=[1]); return m.ReadAsArray() > 0


def steps(a, limits):
    """Which class each cell is in, one byte a cell, a strip at a time: a whole region would not fit otherwise."""
    out = np.zeros(a.shape, np.uint8)
    for r in range(0, a.shape[0], 1024): out[r:r + 1024] = np.digitize(a[r:r + 1024], limits)
    return out


def write(path, a, at, none=0):
    o = gdal.GetDriverByName('GTiff').Create(str(path), a.shape[1], a.shape[0], 1, gdal.GDT_Float32 if a.dtype == np.float32 else gdal.GDT_Byte, ['COMPRESS=DEFLATE', 'TILED=YES'])
    o.SetGeoTransform(at[0]); o.SetProjection(at[1]); b = o.GetRasterBand(1); b.SetNoDataValue(none); b.WriteArray(a); b = o = None
    return path


def shapes(path, classes, at):
    """Class areas as polygons, without specks, for the styles that hatch."""
    m = gdal.GetDriverByName('MEM').Create('', classes.shape[1], classes.shape[0], 1, gdal.GDT_Byte); m.SetGeoTransform(at[0]); m.SetProjection(at[1]); b = m.GetRasterBand(1); b.WriteArray(classes); gdal.SieveFilter(b, None, b, 60, 8)
    Path(path).unlink(missing_ok=True); srs = osr.SpatialReference(); srs.ImportFromWkt(at[1]); o = ogr.GetDriverByName('GPKG').CreateDataSource(str(path)); l = o.CreateLayer('zones', srs, ogr.wkbPolygon); l.CreateField(ogr.FieldDefn('zone', ogr.OFTInteger))
    l.SetAttributeFilter(None); gdal.Polygonize(b, b, l, 0, []); b = None; l = o = None
    return path


def layers(key, style, years, made, seen):
    """The flood in the colors of a style. Returns the layers, what to call them in the legend, and the numbers."""
    from qgis.core import QgsCategorizedSymbolRenderer, QgsFillSymbol, QgsLinePatternFillSymbolLayer, QgsLineSymbol, QgsRasterLayer, QgsRendererCategory, QgsVectorLayer
    from maps.common import classes
    over = years == 0; made.mkdir(parents=True, exist_ok=True)
    if over:
        a = None
        for i, y in reversed(list(enumerate(YEARS, 1))):
            d, at = depth(key, y); a = np.zeros(d.shape, np.uint8) if a is None else a; a[d > 0] = i
        wet, deepest = a > 0, None; names = [f'{y}-year flood' + (' (nearly every year)' if y == 1 else '') for y in YEARS]; colors = OFTEN.get(style, BLUES); zones = np.where(wet, np.digitize(a, [3, 6, 8]) + 1, 0).astype(np.uint8)     # 1 to 5, 10 to 50, 100... years
        zones = np.select([a == 0, a <= 2, a <= 4, a <= 6, a == 7], [0, 1, 2, 3, 4], 5).astype(np.uint8); zone_names = ['1 to 2-year floods', '5 to 10-year floods', '25 to 50-year floods', '100-year flood', '200 to 500-year floods']
    else:
        a, at = depth(key, years); wet, deepest = a > 0, float(np.percentile(a[a > 0], 99.9)) if (a > 0).any() else 0; names, colors = NAMES, DEPTH.get(style, WATER)
        zones = np.where(wet, np.digitize(a, [3, 10]) + 1, 0).astype(np.uint8); zone_names = ['Under 3 ft', '3 to 10 ft', 'Over 10 ft']
    area = covered(a, at, seen)
    if style == 'Plan sheet':
        v = QgsVectorLayer(str(shapes(made / f'{key}-{years}-zones.gpkg', zones, at)) + '|layername=zones', 'Water', 'ogr'); items = []
        for i, n in enumerate(zone_names):
            s = QgsFillSymbol.createSimple({'color': ('#f2f2f2', '#d9d9d9', '#bdbdbd', '#8f8f8f', '#5e5e5e')[i if over else i * 2], 'outline_color': '#000000', 'outline_width': '0.12'})
            if over: s = QgsFillSymbol.createSimple({'color': ('#1a1a1a', '#5e5e5e', '#969696', '#c4c4c4', '#ececec')[i], 'outline_color': '#000000', 'outline_width': '0.1'})
            elif i < 2:
                p = QgsLinePatternFillSymbolLayer(); p.setLineAngle(45 if i == 0 else 135); p.setDistance(1.1 if i == 0 else 0.7); p.setSubSymbol(QgsLineSymbol.createSimple({'color': '#000000', 'width': '0.1'})); s.appendSymbolLayer(p)
            items.append(QgsRendererCategory(i + 1, s, n))
        v.setRenderer(QgsCategorizedSymbolRenderer('zone', items)); return [v], [(v, 'How often it floods' if over else 'Depth of water')], area, deepest
    lay = QgsRasterLayer(str(write(made / f'{key}-{years}.tif', a, at)), 'Flood'); last = len(YEARS) + .5 if over else 1e9
    limits = [i + .5 for i in range(1, len(YEARS))] + [last] if over else LIMITS + [last]
    if over: classes(lay, list(zip(limits, colors, names)), 0.9)
    else:
        from maps.common import colors as paint
        paint(lay, [(v, c, n) for v, c, n in zip(LIMITS + [float('inf')], colors, names)], 0, 0.88, steps=True)
    out, legend = [lay], [(lay, 'Smallest flood that reaches here' if over else 'Depth of water')]
    if style == 'Flood study' and not over and years < 500:                            # the way insurance maps show it: the rare flood behind the common one
        d, _ = depth(key, 500); z = QgsVectorLayer(str(shapes(made / f'{key}-500-zones.gpkg', (d > 0).astype(np.uint8), at)) + '|layername=zones', 'Also reached by the 500-year flood', 'ogr'); z.renderer().setSymbol(QgsFillSymbol.createSimple({'color': '#f5b26b', 'outline_color': '#c9731a', 'outline_width': '0.12'}))
        z.setOpacity(0.75); out.append(z); legend.append((z, None))
    return out, legend, area, deepest


def miles(a): return f'{a:,.0f} mi²' if a >= 1000 else f'{a:,.1f} mi²' if a >= 1 else f'{a:.2f} mi²'


def covered(a, at, seen):
    """Square miles under water in the part a sheet shows."""
    g = at[0]; x0, y0, x1, y1 = seen; r0, r1, c0, c1 = (int((g[3] - y1) / -g[5]), int((g[3] - y0) / -g[5]), int((x0 - g[0]) / g[1]), int((x1 - g[0]) / g[1]))
    return float((a[r0:r1, c0:c1] > 0).sum() * g[1] * -g[5] / 2589988.11)


def past_curve(key, years):
    """Does a river on the map carry more than NOAA's rating curve covers? Its depth then stops at the end of the curve, 83 ft. Needs research/reaches.py (PART=0.05)."""
    f = W / 'study' / f'ends-{key}.json'; f = f if f.exists() else W / 'study' / f'part-{key}.json'; flows = {int(k): v for k, v in json.loads((D / f'flows-{key}.json').read_text()).items()}
    return f.exists() and any(flows[x['feature']][YEARS.index(years)] >= max(x['qs']) for x in json.loads(f.read_text()))


def growth(key, seen):
    """The same for all nine floods."""
    f = W / 'made' / f'{key}-area-{round(seen[0])}-{round(seen[1])}.json'
    if not f.exists() or f.stat().st_mtime < (D / f'flows-{key}.json').stat().st_mtime:
        f.parent.mkdir(exist_ok=True); f.write_text(json.dumps([covered(*depth(key, y), seen) for y in YEARS]))
    return json.loads(f.read_text())


def followed(key):
    """Which rivers got their floods from a gauge, the largest first."""
    big = {}
    for g in json.loads((D / f'gauges-{key}.json').read_text()): big[g['river']] = max(g['q'][6], big.get(g['river'], 0))
    names = sorted(big, key=big.get, reverse=True)
    if not names: return 'Flows are NOAA\'s flood statistics for the National Water Model (Log-Pearson III).'
    more = f' and {len(names) - 3} more' if len(names) > 3 else ''; list_ = ', '.join(names[:3]) if more else ' and '.join(filter(None, [', '.join(names[:-1]), names[-1]]))
    return f'Flood flows of {list_}{more} weigh yearly peaks at USGS gauges (Log-Pearson III) with NOAA\'s National Water Model. Other streams follow the model alone.'


def bars(b, values, now, color, other):
    """A small bar chart in the free part of the panel: how much more a larger flood covers."""
    k, y, high = b.k, b.bottom - b.spare + 2.5 * b.k, min(22 * b.k, b.spare - 25 * b.k); b.rule(y); y = b.heading('Under water on this map, square miles', y + 3 * k); left, step = b.x + 4 * k, (b.side - 8 * k) / len(values); top = max(values) or 1
    for i, (v, t) in enumerate(zip(values, YEARS)):
        h = max(high * v / top, 0.3); x = left + i * step; b.box(x + 0.8 * k, y + 3.4 * k + high - h, step - 1.6 * k, h, 0, color if t == now or not now else other)
        b.text(f'{v:.1f}' if v < 99.5 else f'{v:.0f}', x, y + 0.2 * k + high - h, step, 3 * k, 5.4, t == now, center=True); b.text(str(t), x, y + 4.1 * k + high, step, 3 * k, 5.6, t == now, center=True)
    b.text('Return period in years', left, y + 7.3 * k + high, b.side - 8 * k, 3 * k, 5.2, color='#555555', center=True)


def sheet(key, style, years, number, out):
    from qgis.core import QgsRasterLayer, QgsRectangle
    from maps.common import extras, start, states
    from plugins.map_sheet.sheet import FEET_SCALES, STYLES, Builder, Sheet
    p = PLACES[key]; made = W / 'made'; prj = start(f'{p.city} floods', p.epsg)
    look = STYLES[style]; seen, scale = frame(p, 401.8 if look.side == 'below' else 317.8 if not look.border else 323.8, 183.4 if look.side == 'below' else 263.4, FEET_SCALES)
    water, legend, area, deepest = layers(key, style, years, made, seen); back = QgsRasterLayer(str(D / f'{key}-base.tif'), 'USGS base map'); where = made / f'{key}-state.gpkg'
    if not where.exists(): extras(where, p.epsg, states=[p.state])
    loc = states(where); prj.addMapLayers([*water, back, loc]); few = STYLES[style].side == 'below'
    title = 'How often it floods' if years == 0 else f'{years}-year flood'
    flow = followed(key)
    if years == 1: flow += ' The 1-year flood is the flow that 99 years in 100 exceed.'
    elif years == 0 or years >= 100: flow += ' Floods over 50 years reach past most records and are rough.'
    facts = [(miles(area), 'under water in the 500-year flood')] if years == 0 else [(CHANCE[years], 'chance in any year'), (miles(area), 'under water'), ('over 20 ft', 'deepest, see the notes') if past_curve(key, years) else (f'{deepest:,.0f} ft', 'deepest')]
    notes = ['A screening map from terrain (HAND) and estimated flows. Not for design, insurance or permits, and not a FEMA map.', *missing(key), flow, 'Areas include the rivers themselves. Dam operation, storm drains and blocked bridges are not modeled.']
    if years and past_curve(key, years): notes.insert(1, 'One or more large rivers here carry more than NOAA\'s rating curve covers. Their depth stops at the end of the curve, 83 ft, and is not reliable.')
    s = Sheet(title=title, subtitle=f'{p.what}, {p.city}, {p.state}', project=f'{p.state} flood atlas: {p.city}', author='Harrison Stewart', date='25 December 2026', number=number, status='For information only', notes=notes,
              sources=['Terrain: NOAA Office of Water Prediction, HAND 4.9, hosted by CIROH. Flows: USGS stream gauges and NOAA National Water Model statistics. Base map: USGS The National Map.'], revisions=[('0', '25 Dec 2026', 'First issue')], legend=legend, facts=facts, location=[] if few else [loc], seal=not STYLES[style].side == 'left')
    b = Builder(prj, s, QgsRectangle(*seen), title, 'ANSI B (17 × 11 in)', scale, layers=[*water, back], style=style)
    if b.spare > 34 * b.k and not few:
        bars(b, growth(key, seen), years, {'Plan sheet': '#1a1a1a', 'Blueprint': '#fefefe', 'Night operations': '#f2b705', 'Model output': '#54cdf7'}.get(style, '#1a5a9c'), {'Plan sheet': '#c4c4c4', 'Blueprint': '#4a86bd', 'Night operations': '#5a4a12', 'Model output': '#48606f'}.get(style, '#bcd3e6'))
    r = b.export(out, 170); print(key, style, title, f'{area:.1f} mi2', 'spare %.0f mm' % b.spare, r, 'scale', round(b.map.scale()), flush=True); assert b.spare >= 0, 'the panel is too full'


def main():
    what, *keys = sys.argv[1:]
    if what == 'base':
        for k in keys: base(k)
        return
    from qgis.core import QgsApplication
    QgsApplication.setPrefixPath(os.environ.get('QGIS_PREFIX', '/app'), True); app = QgsApplication([], True); app.initQgis(); (W / 'pdf').mkdir(exist_ok=True)
    for key in keys:
        p = PLACES[key]; n = [k for k in PLACES if PLACES[k].state == p.state].index(key) + 1
        if what == 'styles':
            from plugins.map_sheet.sheet import STYLES
            for i, s in enumerate(STYLES, 1): sheet(key, s, int(os.environ.get('YEARS', 100)), f'ST-{i}', W / 'pdf' / f'style-{i}-{s.replace(" ", "-")}.{os.environ.get("KIND", "pdf")}')
        else:
            for i, y in enumerate((0, *YEARS)):
                if os.environ.get('ONLY') and str(y) not in os.environ['ONLY'].split(','): continue
                sheet(key, p.style, y, f'{STATE[p.state]}-{n}.{i}', W / 'pdf' / f'{key}-{i}.{os.environ.get("KIND", "pdf")}')
    sys.stdout.flush(); os._exit(0)                                                   # QGIS's own way out is not needed here, and sometimes crashes without a window


if __name__ == '__main__':
    main()
