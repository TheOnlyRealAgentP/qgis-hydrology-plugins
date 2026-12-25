"""HY-4: where water gathers in Heber Valley: the topographic wetness index, and the hollows that have no way out."""
import math

from maps.common import *
from maps.hydro_basin import AUTHOR, CELL, DATE, EPSG, H, MI2, PROJECT, done, measure, polygons, save_grid, tint, to_map
from maps.parts import chart, table
from qgis.core import QgsRectangle

BOX, ACRE, LEAST = QgsRectangle(463000, 4484000, 463000, 4484000).buffered(5500), 4046.8564224, 0.3        # hollows shallower than 30 cm are within the error of the terrain


def wet(say, out):
    from hydro import core
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = start('Wet ground in Heber Valley', EPSG); m = measure(say); ink = lambda size, *a, **k: text(size * 1.35, *a, **k); pad = 3500
    c0, c1 = int((BOX.center().x() - 8300 - pad - m['x0']) / CELL), int((BOX.center().x() + 8300 + pad - m['x0']) / CELL); r0, r1 = int((m['y0'] - BOX.center().y() - 6400 - pad) / CELL), int((m['y0'] - BOX.center().y() + 6400 + pad) / CELL); part = (slice(max(r0, 0), r1), slice(max(c0, 0), c1)); x0, y0 = m['x0'] + max(c0, 0) * CELL, m['y0'] - max(r0, 0) * CELL
    z, acc, inside = m['z'][part], m['acc'][part], m['catch'][part] > 0; hollow = core.flow(m['z'], CELL, CELL)[0][part] - z; slope = np.maximum(core.terrain_slope(z, CELL, CELL), 0.001)
    index = np.log(acc * CELL / slope).astype(np.float32); index[~np.isfinite(z)] = np.nan; view_part = (slice(int(pad / CELL), z.shape[0] - int(pad / CELL)), slice(int(pad / CELL), z.shape[1] - int(pad / CELL)))
    save_grid(H / 'heber_index.tif', np.nan_to_num(index, nan=-9999), x0, y0, CELL, -9999); save_grid(H / 'heber_ft.tif', np.nan_to_num(z * np.float32(FT), nan=-9999), x0, y0, CELL, -9999)
    # hollows: connected cells deeper than LEAST, 1,000 m² and up. The two reservoirs are not hollows in the ground.
    deep = hollow >= LEAST; _, srs = to_map(); ds = gdal.GetDriverByName('MEM').Create('', z.shape[1], z.shape[0], 1, gdal.GDT_Int32); ds.SetGeoTransform((x0, CELL, 0, y0, 0, -CELL)); ds.SetProjection(srs.ExportToWkt()); band = ds.GetRasterBand(1)
    lakes = ds.GetDriver().CreateCopy('', ds); osm_ds = ogr.Open(str(H / 'provo_osm.gpkg')); water = osm_ds.GetLayer('water'); gdal.RasterizeLayer(lakes, [1], water, burn_values=[1], options=['ALL_TOUCHED=TRUE']); lake = lakes.ReadAsArray() == 1; big = ogr.Geometry(ogr.wkbMultiPolygon)
    for f in water:                                                 # the dry shore of a reservoir lies below its dam, but it is no hollow
        g = f.GetGeometryRef()
        if g.GetArea() > 1e6: big = big.Union(g.Buffer(80))
    band.WriteArray((deep & ~lake).astype(np.int32)); t = gdal.GetDriverByName('MEM').Create('', 0, 0, 0, gdal.GDT_Unknown); l = t.CreateLayer('p', srs, ogr.wkbPolygon); l.CreateField(ogr.FieldDefn('on', ogr.OFTInteger)); gdal.Polygonize(band, band, l, 0, ['8CONNECTED=8']); path = H / 'heber.gpkg'; path.unlink(missing_ok=True); o = ogr.GetDriverByName('GPKG').CreateDataSource(str(path)); o.StartTransaction(); q = o.CreateLayer('hollows', srs, ogr.wkbPolygon)
    for k, kind in (('name', ogr.OFTString), ('acres', ogr.OFTReal), ('feet', ogr.OFTReal), ('acre_feet', ogr.OFTReal)): q.CreateField(ogr.FieldDefn(k, kind))
    every = []
    for f in l:
        g = f.GetGeometryRef()
        if g.GetArea() < 1000 or g.Intersects(big): continue
        a, b, c, d = g.GetEnvelope(); rr, cc = slice(int((y0 - d) / CELL + 0.5), int((y0 - c) / CELL + 0.5)), slice(int((a - x0) / CELL + 0.5), int((b - x0) / CELL + 0.5)); one = gdal.GetDriverByName('MEM').Create('', cc.stop - cc.start, rr.stop - rr.start, 1, gdal.GDT_Byte); one.SetGeoTransform((x0 + cc.start * CELL, CELL, 0, y0 - rr.start * CELL, 0, -CELL)); one.SetProjection(srs.ExportToWkt())
        s = gdal.GetDriverByName('MEM').Create('', 0, 0, 0, gdal.GDT_Unknown); sl = s.CreateLayer('s', srs, ogr.wkbPolygon); sf = ogr.Feature(sl.GetLayerDefn()); sf.SetGeometry(g); sl.CreateFeature(sf); gdal.RasterizeLayer(one, [1], sl, burn_values=[1]); on = one.ReadAsArray() == 1; h = hollow[rr, cc][on]; p = g.PointOnSurface()
        every.append((float(h.sum() * CELL ** 2 / ACRE * FT), float(h.max() * FT), float(on.sum() * CELL ** 2 / ACRE), p.GetX(), p.GetY(), g.Clone())); sf = sl = s = one = None
    seen = QgsRectangle(BOX.center().x() - 8280, BOX.center().y() - 6390, BOX.center().x() + 8280, BOX.center().y() + 6390); on_sheet = sorted((e for e in every if seen.contains(e[3], e[4])), key=lambda e: -e[0]); names = {id(e): f'H{i}' for i, e in enumerate(on_sheet[:16], 1)}
    for e in every:
        f = ogr.Feature(q.GetLayerDefn()); f['name'], f['acre_feet'], f['feet'], f['acres'] = names.get(id(e)), e[0], e[1], e[2]; f.SetGeometry(e[5].SimplifyPreserveTopology(4)); q.CreateFeature(f)
    f = q = None; o.CommitTransaction(); o = l = t = None; shade, lines = terrain(H / 'heber_ft.tif', 'heber', contour_ft=20, unit=1.0, z=0.7)
    v = index[view_part][inside[view_part] & ~lake[view_part]]; v = v[np.isfinite(v)]; share = float((v >= 12).mean()); acres = float((v >= 12).sum() * CELL ** 2 / ACRE); store = sum(e[0] for e in on_sheet); size = sum(e[2] for e in on_sheet); say('index', np.percentile(v, [1, 10, 25, 50, 75, 90, 99]).round(1).tolist(), 'wet share', share, 'hollows', len(on_sheet), round(store), round(size))
    tone = QgsRasterLayer(str(H / 'heber_index.tif'), 'Wetness index'); classes(tone, [(6, '#f6ecd2', 'Under 6 (dry slopes)'), (8, '#e4e3bd', '6 to 8'), (10, '#b9d7b4', '8 to 10'), (12, '#74bcb0', '10 to 12'), (15, '#2f8fa8', '12 to 15'), (float('inf'), '#0c4c86', 'Over 15 (wet or a stream)')], 0.85)
    pit = vector(path, 'hollows', 'Closed hollow, 1 ft or deeper'); pit.setRenderer(QgsSingleSymbolRenderer(fill('192,57,120,170', '#6d1440', 0.3))); label(pit, '"name"', ink(6.6, True, '#6d1440', width=1.0), priority=9); s = pit.labeling().settings(); s.placement = Qgis.LabelPlacement.OutsidePolygons; s.dist = 0.8; pit.setLabeling(QgsVectorLayerSimpleLabeling(s))
    o = H / 'provo_osm.gpkg'; pond = vector(o, 'water', 'Lakes and reservoirs'); pond.setRenderer(QgsSingleSymbolRenderer(fill('#a9d3ec', '#2f7fb5', 0.2))); label(pond, "if($area > 1000000, \"name\", NULL)", ink(8, italic=True, color='#14507a'))
    road = vector(o, 'roads', 'Main roads'); rules(road, [('Highway', "\"class\" IN ('motorway','trunk','primary')", line('#fbd38d', 0.8, casing=('#7a5a24', 0.18))), ('Secondary road', "\"class\" = 'secondary'", line('#ffffff', 0.55, casing=('#7a5a24', 0.14)))]); label(road, "coalesce(\"name\", \"ref\")", ink(5.6, color='#5c4520'), along=True, distance=0.6, every=150)
    town = points(o, 'Towns', "\"class\" IN ('city','town','village')", {'name': 'square', 'size': '2.2', 'color': '#1a1a1a', 'outline_color': 'white', 'outline_width': '0.25'}, '"name"', ink(9, True, width=1.2)); cont = contours(lines, index=100, small=20)
    rules(cont, [('Index contour (100 ft)', '"ft" % 100 = 0', line('#8a5a2b', 0.24)), ('Contour (20 ft)', '"ft" % 100 <> 0', line('#b08a5e', 0.09))]); label(cont, 'if("ft" % 200 = 0, to_string("ft"), NULL)', ink(4.6, color='#6d4420', width=0.6), along='curved', every=160)
    out_l = vector(H / 'provo_basin.gpkg', 'outside', 'Outside the basin'); out_l.setRenderer(QgsSingleSymbolRenderer(fill('255,255,255,170'))); load(prj, [town, road, pit, pond, out_l, cont, tone, hillshade(shade, opacity=0.8)])
    b = Builder(prj, Sheet(title='Wet Ground in Heber Valley', subtitle='Where water gathers and where it can\'t get out, Wasatch County, Utah', project=PROJECT, author=AUTHOR, date=DATE, number='HY-4', status='For information only',
        facts=[(f'{round(acres, -2):,.0f} acres', 'with an index of 12 or more'), (f'{len(on_sheet)}', 'closed hollows'), (f'{round(store, -1 if store < 1000 else -2):,.0f} ac-ft', 'held before they spill')], legend=[(tone, 'Wetness index'), pit, pond, road, (cont, 'Contours')],
        notes=['The wetness index is ln(a / tan b): a is the area that drains through a cell per meter of its width, b the slope of the ground (Beven and Kirkby, 1979). High values are flat ground below a large area: wetlands, high groundwater, soggy fields.',
               f'A closed hollow fills before water can leave it. Shown are hollows of at least 1 ft and 0.25 acre outside mapped lakes and their shores. Many are gravel pits or ground behind a road: a culvert that the terrain model can\'t see would drain them.', 'Soil, springs and irrigation are not part of the index. Not a wetland delineation.'],
        vertical='NAVD 88, contours in feet', sources=['Terrain: USGS 3D Elevation Program, 1/3 arc-second, 10 m cells. Lakes, roads, towns: © OpenStreetMap contributors.'], seal=False), BOX, 'HY-4 Wet ground', paper='ANSI D (34 × 22 in)', scale=24000)
    y = b.bottom - b.spare + 1.5 * b.k; count, edges = np.histogram(v, np.arange(3, 23, 1)); part_ = 100 * count / len(v); c, place = chart(b, 'Share of the valley by wetness index', y, 48, x_range=(3, 22), y_range=(0, math.ceil(part_.max() / 5) * 5), xname='Wetness index', yname='Percent of the ground')
    for a, p in zip(edges, part_): c.bars([(a, a + 1, p)], next(col for lim, col in ((6, '#d9c99a'), (8, '#cfcf9a'), (10, '#9cc898'), (12, '#74bcb0'), (15, '#2f8fa8'), (99, '#0c4c86')) if a < lim))
    y = c.put(b, *place) + 2.5 * b.k; y = table(b, 'The largest closed hollows', ['No.', 'Holds, acre-ft', 'Depth, ft', 'Area, acres', 'Easting, m', 'Northing, m'], [(names[id(e)], f'{e[0]:,.0f}', f'{e[1]:,.1f}', f'{e[2]:,.1f}', f'{e[3]:,.0f}', f'{e[4]:,.0f}') for e in on_sheet[:16]], [0.1, 0.2, 0.15, 0.17, 0.18, 0.2], y, 5.7); say('left in the panel, mm', round(b.bottom - y, 1))
    return done(b, prj, BOX, 'HY-4', 'heber-valley-wet-ground', out, say)
