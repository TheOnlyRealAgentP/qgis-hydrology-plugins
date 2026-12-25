"""HY-1: the basin of the Provo River, measured from 57 million cells of terrain and checked against the USGS. HY-3: how long its water travels."""
import math
import os

from maps.common import *
from maps.parts import chart, table
from qgis.core import QgsPointXY, QgsRectangle

EPSG, H, CELL, MI2 = 26912, DATA / 'hydro', 10.0, 2589988.110336
PROJECT, AUTHOR, DATE = 'Hydrology of Utah and North America', 'Harrison Stewart', '25 December 2026'
GAUGES = [('10153800', 'North Fork Provo River'), ('10154000', 'Shingle Creek'), ('10154200', 'Provo River near Woodland'), ('10155000', 'Provo River near Hailstone'), ('10155100', 'Provo River below Jordanelle Dam'),
          ('10155500', 'Provo River near Charleston'), ('10156000', 'Snake Creek'), ('10157500', 'Daniels Creek'), ('10158500', 'Round Valley Creek'), ('10159500', 'Provo River below Deer Creek Dam'),
          ('10160000', 'Deer Creek'), ('10160500', 'Provo River near Wildwood'), ('10160800', 'North Fork at Wildwood'), ('10161000', 'Provo River at Vivian Park'), ('10161500', 'South Fork Provo River'), ('10162000', 'Provo River, Provo Canyon')]
ASIDE = {10: (5.5, 4.5), 11: (-6, -3), 12: (6, -3.5), 14: (5, -3), 15: (5.5, 3.5), 16: (-5.5, -3), 6: (4.5, -3.5), 7: (-5, 3)}      # where gauges are close, the number stands beside the dot, mm
found = {}                                                       # the measured basin, for the second sheet


def rdb(path):
    """A table in the USGS's own text format."""
    rows = [l.rstrip('\n').split('\t') for l in open(path, encoding='utf-8', errors='replace') if l.strip() and not l.startswith('#')]
    return [dict(zip(rows[0], r)) for r in rows[2:]] if len(rows) > 2 else []


def to_map(epsg=EPSG, source=4269):
    a, b = osr.SpatialReference(), osr.SpatialReference(); a.ImportFromEPSG(source); b.ImportFromEPSG(epsg)
    for s in (a, b): s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return osr.CoordinateTransformation(a, b), b


def measure(say):
    """Flow directions for the whole window, then the basins of the gauges, cut out of it."""
    if found: return found
    import time
    from hydro import core, raster
    t = time.time(); g = raster.read(H / 'basin.tif'); z = g.array; keep = os.environ.get('HYDRO_KEEP')            # HYDRO_KEEP: a folder for the slow part, while working on the sheets
    if keep and os.path.exists(keep + '/hy_acc.npy'): d, acc = np.load(keep + '/hy_dir.npy'), np.load(keep + '/hy_acc.npy')
    else:
        _, d = core.flow(z, CELL, CELL); acc = core.accumulate(d)
        if keep: np.save(keep + '/hy_dir.npy', d); np.save(keep + '/hy_acc.npy', acc)
    say(f'{z.size:,} cells, flow and drainage area in {time.time() - t:.1f} s, Rust: {bool(core.LIB)}')
    move, _ = to_map(); site = {r['site_no']: r for r in rdb(H / 'sites.rdb')}; ids = np.zeros(z.shape, np.int32); gauges = []
    for n, (no, name) in enumerate(GAUGES, 1):
        s = site[no]; x, y, _ = move.TransformPoint(float(s['dec_long_va']), float(s['dec_lat_va'])); r, c = (int(v) for v in g.rowcol(x, y)); want = float(s['drain_area_va'])
        near = acc[r - 30:r + 31, c - 30:c + 31] * CELL ** 2 / MI2; i, j = np.unravel_index(np.abs(np.log(near / want)).argmin(), near.shape); r, c = r - 30 + int(i), c - 30 + int(j)
        ids[r, c] = n; gauges.append(dict(n=n, no=no, name=name, usgs=want, mine=float(near[i, j]), row=r, col=c))
    _, _, catch, _ = core.hand(z, d, ids, CELL, CELL); inside = catch > 0; rows, cols = np.flatnonzero(inside.any(1)), np.flatnonzero(inside.any(0))
    a, b, e, f = max(rows[0] - 60, 0), rows[-1] + 61, max(cols[0] - 60, 0), cols[-1] + 61; part = (slice(a, b), slice(e, f)); xs, ys = g.xy(np.array([a]), np.array([e])); x0, y0 = float(xs[0]) - CELL / 2, float(ys[0]) + CELL / 2
    for q in gauges: q['row'] -= a; q['col'] -= e; q['x'], q['y'] = x0 + (q['col'] + 0.5) * CELL, y0 - (q['row'] + 0.5) * CELL
    dd = d[part].copy(); edge = np.zeros(dd.shape, bool); edge[[0, -1]] = edge[:, [0, -1]] = True; dd[edge & (dd < 8)] = core.OUT          # the cut has edges of its own; all of them are outside the basin
    found.update(z=z[part].copy(), d=dd, acc=acc[part].copy(), catch=catch[part].copy(), x0=x0, y0=y0, gauges=gauges, cells=z.size); say('basin', round((catch > 0).sum() * CELL ** 2 / MI2, 1), 'mi2', dd.shape); return found


def save_grid(path, a, x0, y0, cell, nodata=None, kind=None):
    Path(path).unlink(missing_ok=True); Path(str(path) + '.aux.xml').unlink(missing_ok=True); s = osr.SpatialReference(); s.ImportFromEPSG(EPSG); real = a.dtype.kind == 'f'
    o = gdal.GetDriverByName('GTiff').Create(str(path), a.shape[1], a.shape[0], 1, kind or (gdal.GDT_Float32 if real else gdal.GDT_Int32), ['COMPRESS=DEFLATE', f'PREDICTOR={3 if real else 2}', 'TILED=YES'])
    o.SetGeoTransform((x0, cell, 0, y0, 0, -cell)); o.SetProjection(s.ExportToWkt()); band = o.GetRasterBand(1)
    if nodata is not None: band.SetNoDataValue(nodata)
    band.WriteArray(a); o = band = None; return path


def halve(a, by=2):
    r, c = a.shape[0] // by * by, a.shape[1] // by * by; return np.nanmean(a[:r, :c].reshape(r // by, by, c // by, by), axis=(1, 3)) if a.dtype.kind == 'f' else a[by // 2:r:by, by // 2:c:by]


def network(m, least=1.0):
    """The streams that drain at least `least` square kilometers, as lines with their Strahler order, from the flow directions."""
    from hydro import core
    d, acc = m['d'], m['acc']; on = (acc >= least * 1e6 / CELL ** 2) & (m['catch'] > 0); reach, n = core.reaches(d, on); reach[m['catch'] == 0] = 0; flat = reach.ravel(); cells = np.flatnonzero(flat); cells = cells[np.lexsort((acc.ravel()[cells], flat[cells]))]
    cols = d.shape[1]; step = np.array([r * cols + c for r, c in core.STEP] + [0] * 248); down = lambda c: c + step[d.ravel()[c]]
    first = np.flatnonzero(np.diff(flat[cells], prepend=0)); last = np.append(first[1:], len(cells)) - 1; name = flat[cells[first]]; foot = down(cells[last]); to = dict(zip(name.tolist(), flat[foot].tolist())); size = dict(zip(name.tolist(), acc.ravel()[cells[last]].tolist()))
    order, fed = {}, {}
    for r in sorted(size, key=size.get):                       # upstream reaches drain less, so they come first
        above = fed.get(r, [1]); top = max(above); order[r] = top + (above.count(top) > 1); t = to[r]
        if t and t != r: fed.setdefault(t, []).append(order[r])
    lines = {}
    for a, b, r, f in zip(first, last, name.tolist(), foot.tolist()):
        path = np.append(cells[a:b + 1], f); lines[r] = np.column_stack([m['x0'] + (path % cols + 0.5) * CELL, m['y0'] - (path // cols + 0.5) * CELL])
    return lines, order, {r: v * CELL ** 2 / MI2 for r, v in size.items()}, to


def polygons(ds, name, ids, x0, y0, cell, srs, simplify, fields=()):
    """The outline of every number in a grid."""
    mem = gdal.GetDriverByName('MEM').Create('', ids.shape[1], ids.shape[0], 1, gdal.GDT_Int32); mem.SetGeoTransform((x0, cell, 0, y0, 0, -cell)); mem.SetProjection(srs.ExportToWkt()); mem.GetRasterBand(1).WriteArray(ids)
    t = gdal.GetDriverByName('MEM').Create('', 0, 0, 0, gdal.GDT_Unknown); l = t.CreateLayer('p', srs, ogr.wkbPolygon); l.CreateField(ogr.FieldDefn('n', ogr.OFTInteger)); gdal.Polygonize(mem.GetRasterBand(1), mem.GetRasterBand(1), l, 0)
    out = ds.CreateLayer(name, srs, ogr.wkbMultiPolygon); out.CreateField(ogr.FieldDefn('n', ogr.OFTInteger)); shapes = {}
    for f in l: shapes.setdefault(f['n'], []).append(f.GetGeometryRef().Clone())
    for n, parts in sorted(shapes.items()):
        g = ogr.Geometry(ogr.wkbMultiPolygon)
        for p in parts:
            if p.GetArea() > 40 * cell * cell or len(parts) == 1: g.AddGeometry(p)
        g = ogr.ForceToMultiPolygon(g.UnionCascaded().SimplifyPreserveTopology(simplify)); f = ogr.Feature(out.GetLayerDefn()); f['n'] = n; f.SetGeometry(g); out.CreateFeature(f)
    return out


def prepare(m, say):
    """Everything both sheets draw, in one GeoPackage and four small rasters."""
    _, srs = to_map(); out = H / 'provo_basin.gpkg'; osm(H / 'osm.json', H / 'provo_osm.gpkg', EPSG); out.unlink(missing_ok=True); ds = ogr.GetDriverByName('GPKG').CreateDataSource(str(out)); ds.StartTransaction()
    lines, order, size, to = network(m); say(len(lines), 'reaches, highest order', max(order.values())); l = ds.CreateLayer('streams', srs, ogr.wkbLineString)
    for f, k in (('order', ogr.OFTInteger), ('mi2', ogr.OFTReal)): l.CreateField(ogr.FieldDefn(f, k))
    km = 0
    for r, p in lines.items():
        g = ogr.Geometry(ogr.wkbLineString); [g.AddPoint_2D(*q) for q in p.tolist()]; km += g.Length() / 1000; f = ogr.Feature(l.GetLayerDefn()); f['order'], f['mi2'] = order[r], size[r]; f.SetGeometry(g.Simplify(9)); l.CreateFeature(f)
    polygons(ds, 'parts', halve(m['catch'], 3), m['x0'], m['y0'], 3 * CELL, srs, 45); whole = halve((m['catch'] > 0).astype(np.int32), 3); b = polygons(ds, 'basin', whole, m['x0'], m['y0'], 3 * CELL, srs, 45)
    f = b.GetNextFeature(); g = f.GetGeometryRef().Clone(); box = ogr.CreateGeometryFromWkt('POLYGON((400000 4400000,560000 4400000,560000 4560000,400000 4560000,400000 4400000))'); l = ds.CreateLayer('outside', srs, ogr.wkbMultiPolygon); f = ogr.Feature(l.GetLayerDefn()); f.SetGeometry(ogr.ForceToMultiPolygon(box.Difference(g))); l.CreateFeature(f)
    l = ds.CreateLayer('gauges', srs, ogr.wkbPoint)
    for n, k in (('n', ogr.OFTInteger), ('site', ogr.OFTString), ('name', ogr.OFTString), ('usgs_mi2', ogr.OFTReal), ('mi2', ogr.OFTReal)): l.CreateField(ogr.FieldDefn(n, k))
    for q in m['gauges']:
        f = ogr.Feature(l.GetLayerDefn()); f['n'], f['site'], f['name'], f['usgs_mi2'], f['mi2'] = q['n'], q['no'], q['name'], q['usgs'], q['mine']; p = ogr.Geometry(ogr.wkbPoint); p.AddPoint_2D(q['x'], q['y']); f.SetGeometry(p); l.CreateFeature(f)
    f = l = b = None; ds.CommitTransaction(); ds = None
    outlet = m['gauges'][-1]; end = int(max(lines, key=lambda r: size[r])); up = {}
    for r, t in to.items(): up.setdefault(t, []).append(r)
    path, r = [], end
    while r: path.append(lines[r]); r = max((x for x in up.get(r, []) if x != r), key=lambda x: size[x], default=0)
    main = np.vstack(path[::-1])                                # from the highest reach to the canyon's mouth
    ft = halve(np.where(m['catch'] > 0, m['z'], np.nan).astype(np.float32)) * np.float32(FT); save_grid(H / 'provo_ft.tif', np.where(np.isfinite(ft), ft, -9999).astype(np.float32), m['x0'], m['y0'], 2 * CELL, -9999)
    gdal.DEMProcessing(str(H / 'provo_shade.tif'), str(H / 'basin.tif'), 'hillshade', multiDirectional=True, zFactor=1.5, creationOptions=['COMPRESS=DEFLATE', 'TILED=YES'])
    m.update(main=main, streams=len(lines), km=km, order=max(order.values()), ready=True); return m


def base(say):
    """The layers that both sheets share."""
    m = measure(say)
    if not m.get('ready'): prepare(m, say)
    g = H / 'provo_basin.gpkg'; o = H / 'provo_osm.gpkg'
    lake = vector(o, 'water', 'Lakes and reservoirs'); lake.setRenderer(QgsSingleSymbolRenderer(fill('#a9d3ec', '#2f7fb5', 0.15))); lake.setSubsetString("\"name\" IS NULL OR \"name\" NOT LIKE '%River%'")
    label(lake, "if($area > 1500000, \"name\", NULL)", text(9, italic=True, color='#14507a', width=0.9)); s = lake.labeling().settings(); s.placement = Qgis.LabelPlacement.Horizontal; s.fitInPolygonOnly = False; lake.setLabeling(QgsVectorLayerSimpleLabeling(s))
    road = vector(o, 'roads', 'Main roads'); rules(road, [('Highway', "\"class\" IN ('motorway','trunk','primary')", line('#8a6d3b', 0.35)), ('Secondary road', "\"class\" = 'secondary'", line('#a78d62', 0.2))])
    label(road, "if(\"class\" IN ('motorway','trunk','primary'), regexp_replace(coalesce(\"ref\", ''), ';.*', ''), NULL)", text(6.5, color='#5c4520', width=0.8), along=True, every=140)
    town = points(o, 'Towns', "\"class\" IN ('city','town') OR \"name\" IN ('Midway','Kamas','Francis','Woodland','Wallsburg','Charleston','Oakley','Daniel','Sundance','Hideout')", {'name': 'square', 'size': '2', 'color': '#1a1a1a', 'outline_color': 'white', 'outline_width': '0.25'}, '"name"', text(9.5, True, width=1.1))
    outside = vector(g, 'outside', 'Outside the basin'); outside.setRenderer(QgsSingleSymbolRenderer(fill('255,255,255,150'))); edge = vector(g, 'basin', 'Edge of the basin'); edge.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#7a1f3d', 'outline_width': '1.1', 'joinstyle': 'round'})))
    shade = hillshade(H / 'provo_shade.tif', opacity=0.75)
    return m, g, dict(lake=lake, road=road, town=town, outside=outside, edge=edge, shade=shade)


def streams(g, name='Streams'):
    v = vector(g, 'streams', name); rules(v, [(n, f'"order" {w}', line('#1c5fa8', s)) for n, w, s in (('Order 1 and 2', '<= 2', 0.18), ('Order 3', '= 3', 0.4), ('Order 4', '= 4', 0.75), ('Order 5 and up', '>= 5', 1.2))]); return v


def frame():
    """The middle of the terrain, so that the map is covered to its edges."""
    return QgsRectangle(472500, 4478500, 472500, 4478500).buffered(28000)


def percent(v): return '0.0%' if abs(v) < 0.05 else f'{v:+.1f}%'


def tops(g, apart=3500):
    """The highest named peaks of the basin, not too close together."""
    ds = ogr.Open(str(H / 'provo_osm.gpkg')); b = ogr.Open(str(g)); f = next(iter(b.GetLayer('basin'))); area = f.GetGeometryRef().Buffer(700); have = []
    peaks = sorted(((float(q['ele'] or 0), q['name'], q.GetFID(), q.GetGeometryRef().GetX(), q.GetGeometryRef().GetY()) for q in ds.GetLayer('places') if q['class'] == 'peak' and q['name'] and str(q['ele'] or '').replace('.', '', 1).isdigit() and q.GetGeometryRef().Within(area)), reverse=True)
    for p in peaks:
        if all(math.hypot(p[3] - q[3], p[4] - q[4]) > apart for q in have) and len(have) < 14: have.append(p)
    return '"fid" IN (%s)' % ','.join(str(p[2]) for p in have)


def numbers(g):
    """The gauges: a dot where each one is, and its number in a ring."""
    from qgis.core import QgsFontMarkerSymbolLayer, QgsSimpleMarkerSymbolLayer
    v = vector(g, 'gauges', 'USGS streamgage, by number'); d, dark = QgsMarkerSymbol.createSimple({'name': 'circle', 'size': '1.7', 'color': '#7a1f3d', 'outline_color': 'white', 'outline_width': '0.2'}), QColor('#7a1f3d')
    move = "CASE " + ' '.join(f'WHEN "n" = {n} THEN \'{x},{y}\'' for n, (x, y) in ASIDE.items()) + " ELSE '0,0' END"
    ring = QgsSimpleMarkerSymbolLayer(Qgis.MarkerShape.Circle, 6.0, 0, Qgis.ScaleMethod.ScaleDiameter, QColor('white'), dark); ring.setStrokeWidth(0.6); word = QgsFontMarkerSymbolLayer(FONT, '7', 3.9, dark); word.setFontStyle('Bold'); word.setDataDefinedProperty(QgsSymbolLayer.Property.Character, QgsProperty.fromExpression('to_string("n")'))
    for l in (ring, word): l.setDataDefinedProperty(QgsSymbolLayer.Property.Offset, QgsProperty.fromExpression(move)); d.appendSymbolLayer(l)
    v.setRenderer(QgsSingleSymbolRenderer(d)); return v


def done(b, prj, box, number, title, out, say, dpi=110):
    say(number, 'panel spare', round(b.spare, 1), 'scale', round(b.map.scale())); prj.layoutManager().addLayout(b.layout); b.export(out / f'{number}-{title}.png', dpi); b.export(out / f'{number}-{title}.pdf', 200); view(prj, box); save(prj, H / f'{number} {title.replace("-", " ")}.qgz'); return b


def basin(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Provo River Basin', EPSG); m, g, l = base(say); flow = streams(g); ink = lambda size, *a, **k: text(size * 1.35, *a, **k)
    tone = tint(H / 'provo_ft.tif', [(5000, '#5b8f63'), (6000, '#9cbf80'), (7000, '#e3dfa2'), (8000, '#d9b77a'), (9000, '#b98a5b'), (10000, '#a58a80'), (11000, '#d3ccd0'), (12000, '#ffffff')], 'Height of the ground', 0.8)
    part = vector(g, 'parts', 'Basin of a gauge'); part.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#7a1f3d', 'outline_width': '0.45', 'outline_style': 'dash', 'joinstyle': 'round'})))
    dot = numbers(g)
    peak = points(H / 'provo_osm.gpkg', 'Peaks', tops(g), {'name': 'triangle', 'size': '2.6', 'color': '#5a4636', 'outline_color': 'white', 'outline_width': '0.2'}, "\"name\" || '\\n' || format_number(to_real(\"ele\") / 0.3048, 0) || ' ft'", ink(5.4, color='#3d2f24', width=0.7), 0.8)
    load(prj, [dot, l['town'], peak, l['edge'], part, l['road'], l['lake'], flow, l['outside'], tone, l['shade']]); box = frame()
    z = m['z'][m['catch'] > 0] * FT; levels = np.linspace(math.floor(z.min() / 500) * 500, math.ceil(z.max() / 500) * 500, 60); above = [(100 * float((z > v).mean()), float(v)) for v in levels]; mid = float(np.median(z)); area = z.size * CELL ** 2 / MI2
    main = QgsLineString([QgsPoint(*q) for q in m['main'][::4]]); miles = main.length() * FT / 5280; worst = max(m['gauges'], key=lambda q: abs(q['mine'] / q['usgs'] - 1)); off = np.median([abs(q['mine'] / q['usgs'] - 1) for q in m['gauges']]) * 100; say('main', miles, 'mid', mid, 'typical difference', off)
    b = Builder(prj, Sheet(title='Provo River Basin', subtitle='From the Uinta Mountains to the mouth of Provo Canyon, Utah', project=PROJECT, author=AUTHOR, date=DATE, number='HY-1', status='For information only',
        facts=[(f'{area:,.0f} mi²', 'drain to the canyon mouth'), (f'{miles:,.0f} mi', 'longest stream'), (f'{off:.1f}%', 'typical difference from the USGS areas')],
        legend=[(tone, 'Height of the ground'), (flow, 'Streams'), dot, part, (l['edge'], 'Edge of the basin'), l['lake'], l['road']], section=(tone, main, 'down the longest stream', 'ft'), vertical='NAVD 88, in feet',
        notes=[f'Flow directions come from {m["cells"]:,} terrain cells of 10 m: hollows filled from the outside in (priority flood), then steepest descent. Streams start where {1e6 / MI2:.2f} mi² (1 km²) drain together.',
               'Each gauge sits on the stream cell within 1,000 ft whose drainage area is nearest to the published one.', 'Canals and tunnels that bring in or take out water are not part of these areas.'],
        sources=['Terrain: USGS 3D Elevation Program, 1/3 arc-second. Gauges: USGS National Water Information System. Lakes, roads, towns, peaks: © OpenStreetMap contributors.'], seal=False), box, 'HY-1 Provo River basin', paper='ANSI D (34 × 22 in)', scale=120000)
    y = b.bottom - b.spare + 1.5 * b.k; w = b.side - 8 * b.k; c, place = chart(b, 'Share of the basin above each height', y, 27, x_range=(0, 100), y_range=(4000, 12000), xname='Percent of the basin that is higher', yname='Feet', yticks=[(v, f'{v:,}') for v in range(4000, 12001, 2000)])
    c.area([(0, 4000), *above[::-1], (100, 4000)], '#d8cfc0').line(above, '#7a1f3d', 0.5).line([(50, 4000), (50, mid)], '#1a1a1a', 0.2, '1,1').dots([(50, mid)], '#1a1a1a').say(f'Half lies above {mid:,.0f} ft', 50, mid, dx=1.2, dy=-1.2); y = c.put(b, *place) + 2.5 * b.k
    y = table(b, 'Drainage areas, checked', ['No.', 'Gauge', 'USGS, mi²', 'Here, mi²', 'Difference'], [(q['n'], q['name'], f'{q["usgs"]:,.1f}', f'{q["mine"]:,.1f}', percent(100 * (q["mine"] / q["usgs"] - 1))) for q in m['gauges']], [0.07, 0.47, 0.16, 0.15, 0.15], y, 5.7); say('left in the panel, mm', round(b.bottom - y, 1))
    return done(b, prj, box, 'HY-1', 'provo-river-basin', out, say)


def travel(say, out):
    """HY-3. Speeds after Maidment, Olivera et al. (1996): v = 0.1 m/s times sqrt(slope x drainage area) over its mean, between 0.02 and 2 m/s."""
    from hydro import core
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Provo River travel time', EPSG); m, g, l = base(say); ink = lambda size, *a, **k: text(size * 1.35, *a, **k); inside, d = m['catch'] > 0, m['d']
    # each cell's own slope down to the next, on filled ground so that it never runs uphill
    filled, _ = core.flow(np.where(inside, m['z'], np.nan), CELL, CELL); cols = d.shape[1]; step = np.array([r * cols + c for r, c in core.STEP] + [0] * 248); long = np.array([core._length(k, CELL, CELL) for k in range(8)] + [CELL] * 248, np.float32)[d]
    cells = np.flatnonzero(inside); fall = np.maximum(filled.ravel()[cells] - np.nan_to_num(filled.ravel()[np.minimum(cells + step[d.ravel()[cells]], filled.size - 1)], nan=1e9), 0); own = np.sqrt(np.maximum(fall / long.ravel()[cells], 1e-4)) * np.sqrt(m['acc'].ravel()[cells] * CELL ** 2)
    speed = np.clip(0.1 * own / own.mean(), 0.02, 2.0); cost = np.zeros(d.shape, np.float32); cost.ravel()[cells] = long.ravel()[cells] / speed / 3600; way = d.copy(); way[~inside] = core.NONE; q = m['gauges'][-1]; way[q['row'], q['col']] = core.OUT
    hours = core.travel(way, cost); t = hours[inside]; last = float(np.nanpercentile(t, 99)); half = float(np.nanmedian(t)); say('hours', half, last, float(np.nanmax(t)), 'mean speed', float(speed.mean())); assert np.isfinite(t).all()
    small = halve(np.where(inside, hours, np.nan)); save_grid(H / 'provo_hours.tif', np.where(np.isfinite(small), small, -9999).astype(np.float32), m['x0'], m['y0'], 2 * CELL, -9999)
    each = next(v for v in (3, 6, 12, 24) if last / v <= 10); steps = [each * i for i in range(1, int(math.ceil(last / each)) + 1)]; ramp = ['#0b3c5d', '#1d6a96', '#3a97b7', '#76bfb0', '#b8d99a', '#f0e18c', '#f2b35e', '#dd7e42', '#b0472f', '#76202b']; pick = [ramp[round(i * (len(ramp) - 1) / max(len(steps) - 1, 1))] for i in range(len(steps))]
    time = QgsRasterLayer(str(H / 'provo_hours.tif'), 'Travel time'); classes(time, [(v if v != steps[-1] else float('inf'), c, f'{v - each} to {v} hours' if v != steps[-1] else f'Over {v - each} hours') for v, c in zip(steps, pick)], 0.8)
    flow = streams(g); rules(flow, [('Stream', '"order" <= 3', line('#ffffff', 0.22, casing=('#0b3c5d', 0.05))), ('River', '"order" > 3', line('#ffffff', 0.8, casing=('#0b3c5d', 0.2)))]); dot = numbers(g); load(prj, [dot, l['town'], l['edge'], l['road'], l['lake'], flow, l['outside'], time, l['shade']]); box = frame()
    # an inch of runoff from everywhere at once: what passes the canyon mouth in each hour
    width = max(round(last / 40), 1); edges = np.arange(0, math.ceil(float(t.max()) / width) * width + width, width); count, _ = np.histogram(t, edges); flow_ft = count * CELL ** 2 * 0.0254 / (width * 3600) * FT ** 3; top = int(flow_ft.argmax()); peak, when = float(flow_ft[top]), float(edges[top] + width / 2); volume = float((flow_ft * width * 3600).sum() / 43560)
    say('peak', peak, 'at', when, 'acre-feet', volume, 'should be', inside.sum() * CELL ** 2 / MI2 * 640 / 12)
    b = Builder(prj, Sheet(title='Travel Time to the Canyon', subtitle='How long water takes to reach the mouth of Provo Canyon, Utah', project=PROJECT, author=AUTHOR, date=DATE, number='HY-3', status='For information only',
        facts=[(f'{half:,.0f} h', 'half of the basin has arrived'), (f'{last:,.0f} h', '99% has arrived'), (f'{round(peak, -2):,.0f} ft³/s', 'peak for 1 inch of runoff')], legend=[(time, 'Travel time'), flow, dot, (l['edge'], 'Edge of the basin'), l['lake'], l['road']],
        notes=['Speed of each cell: 0.1 m/s times the root of slope × drainage area, over its mean, kept between 0.02 and 2 m/s (Maidment and others, 1996). The way down follows the steepest descent on a 10 m grid.',
               'The unit hydrograph adds up what arrives in each step when 1 inch runs off everywhere at once. It has no storage in it: real floods are lower and longer.', 'Jordanelle and Deer Creek dams are left out. They hold water for months.', 'Not calibrated to measured floods. Not for design.'],
        sources=['Terrain: USGS 3D Elevation Program, 1/3 arc-second. Method: Maidment, D.R., Olivera, F., and others, 1996, Hydrological Processes 10, 831-844. Lakes, roads, towns: © OpenStreetMap contributors. Gauges: USGS.'], seal=False), box, 'HY-3 Travel time', paper='ANSI D (34 × 22 in)', scale=120000)
    far = float(math.ceil(1.3 * last / 6) * 6); y = b.bottom - b.spare + 1.5 * b.k; high = next(n * 10 ** e for e in range(1, 7) for n in (1, 2, 3, 4, 5, 6, 8) if n * 10 ** e >= peak * 1.12); c, place = chart(b, 'Unit hydrograph at the canyon mouth, 1 inch of runoff', y, 56, x_range=(0, far), y_range=(0, high), xname='Hours after the runoff starts', yname='Flow, ft³/s', left=11)
    c.bars([(x, x + width, v) for x, v in zip(edges, flow_ft) if x + width <= far], '#1d6a96').say(f'{round(peak, -2):,.0f} ft³/s after {when:,.0f} h', when, peak, dx=2.5, dy=0.6); y = c.put(b, *place) + 2.5 * b.k
    total = np.cumsum(count) / count.sum(); c, place = chart(b, 'Share of the basin that has arrived', y, 44, x_range=(0, far), y_range=(0, 100), xname='Hours', yname='Percent', left=11); pts = [(0, 0), *((float(x), float(100 * v)) for x, v in zip(edges[1:], total) if x <= far)]
    c.line(pts, '#7a1f3d', 0.55).line([(0, 50), (half, 50), (half, 0)], '#1a1a1a', 0.2, '1,1').say(f'50% after {half:,.0f} h', half, 50, dx=1.5, dy=1.0); y = c.put(b, *place) + 2.5 * b.k
    rows = []
    for q in m['gauges']:
        if q['no'] in ('10153800', '10154200', '10155000', '10155500', '10157500', '10158500', '10161500'): h = float(hours[q['row'], q['col']]); rows.append((q['n'], q['name'], f'{q["mine"]:,.0f}', f'{h:,.1f}'))
    y = table(b, 'From a gauge to the canyon mouth', ['No.', 'Gauge', 'Basin, mi²', 'Hours'], rows, [0.08, 0.56, 0.2, 0.16], y); say('left in the panel, mm', round(b.bottom - y, 1))
    return done(b, prj, box, 'HY-3', 'provo-travel-time', out, say)
