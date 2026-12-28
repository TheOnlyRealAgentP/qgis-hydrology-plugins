"""Sheet 1: how deep the 100-year flood stands at Gays Mills, Wisconsin."""
import csv

from maps.common import *
from qgis.core import QgsPointXY, QgsRectangle


SHEET = QgsRectangle(671435, 4796007, 677407, 4800748)          # what the map frame shows at 1:18,000


def make(say, out):
    from plugins.hand_modeler import model
    from plugins.hand_modeler.hydro import raster, style
    from plugins.map_sheet.sheet import Builder, Sheet
    prj = QgsProject.instance(); prj.clear(); prj.setTitle('Kickapoo River flood depth'); prj.setCrs(QgsCoordinateReferenceSystem('EPSG:26915'))
    dem = raster.read(DATA / 'dem_3m.tif'); dem.wkt = osr_wkt(26915)
    shade, cont = terrain(DATA / 'dem_3m.tif', 'gays_mills'); osm(DATA / 'osm.json', DATA / 'gays_mills.gpkg', 26915)
    # the flood: NOAA HAND for the whole watershed, then the map's part of it in feet
    flows = {int(r['feature_id']): float(r['discharge']) for r in csv.DictReader(open(DATA / 'RP100YR_07070006.csv'))}
    whole = DATA / 'depth100_whole.tif'; model.noaa_flood(HERE.parent / 'testdata/07070006', whole, flows, say=say)
    d = raster.match(raster.read(whole), dem.like(dem.array)); d.array *= np.float32(FT)
    raster.write(DATA / 'depth100_ft.tif', d, 'Depth (ft)')
    ds = ogr.Open(str(DATA / 'gays_mills.gpkg'), 1); b = ds.GetLayer('buildings')
    if b.FindFieldIndex('depth', 1) < 0:
        b.CreateField(ogr.FieldDefn('depth', ogr.OFTReal))
    wet = total = 0
    for i in [f.GetFID() for f in b]:
        f = b.GetFeature(i); g = f.GetGeometryRef(); e = g.GetEnvelope(); xs = np.linspace(e[0], e[1], 5); ys = np.linspace(e[2], e[3], 5)
        r, c = d.rowcol(*(v.ravel() for v in np.meshgrid(xs, ys))); ok = (r >= 0) & (c >= 0) & (r < d.shape[0]) & (c < d.shape[1])
        if not ok.any() or not SHEET.contains(QgsPointXY((e[0] + e[1]) / 2, (e[2] + e[3]) / 2)):
            continue
        v = d.array[r[ok], c[ok]]; deep = float(np.nanmax(v)) if np.isfinite(v).any() else 0.0
        f['depth'] = deep; b.SetFeature(f); wet += deep > 0; total += 1
    f = g = b = ds = None; say(wet, total)

    shade = hillshade(shade); contour = contours(cont); road = roads(DATA / 'gays_mills.gpkg')
    depth = QgsRasterLayer(str(DATA / 'depth100_ft.tif'), 'Flood depth')
    classes(depth, [(2, '#cce3fd', 'Up to 2 ft'), (4, '#84b9f3', '2 to 4 ft'), (8, '#338ced', '4 to 8 ft'), (12, '#1757ac', '8 to 12 ft'), (float('inf'), '#0b2f63', 'Over 12 ft')], 0.82)
    river = vector(DATA / 'gays_mills.gpkg', 'rivers', 'Rivers and streams')
    rules(river, [('River', "\"class\" = 'river'", line('#0b2f63', 0.55)), ('Stream', "\"class\" <> 'river'", line('#1757ac', 0.2))])
    label(river, "if(\"class\"='river', \"name\", NULL)", text(8, italic=True, color='#0b2f63', spacing=0.6), along='curved', distance=1.2, every=120)
    house = vector(DATA / 'gays_mills.gpkg', 'buildings', 'Buildings')
    rules(house, [('Building in the flood', '"depth" > 0', fill('#f47230', '#7c2d0c', 0.12)), ('Building outside it', '"depth" IS NULL OR "depth" <= 0', fill('#5b5b5b', '#2b2b2b', 0.08))])
    place = vector(DATA / 'gays_mills.gpkg', 'places', 'Places'); place.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({'size': '0', 'color': '0,0,0,0', 'outline_style': 'no'})))
    label(place, '"name"', text(12, True, width=1.1))
    around = DATA / 'kickapoo.gpkg'; around.unlink(missing_ok=True)                    # one small file, so the project can travel
    gdal.VectorTranslate(str(around), str(HERE.parent / 'testdata/07070006/wbd.gpkg'), format='GPKG', layerName='watershed').Close()
    gdal.VectorTranslate(str(around), str(HERE.parent / 'testdata/07070006/nwm_streams.gpkg'), format='GPKG', accessMode='update', layerName='streams', where='order_ >= 3').Close()
    basin = vector(around, 'watershed', 'Watershed'); basin.setRenderer(QgsSingleSymbolRenderer(fill('#ece7db', '#6b6b6b', 0.25)))
    main = vector(around, 'streams', 'Main streams'); rules(main, [('', '"order_" >= 3', line('#2370cd', 0.3))])
    layers = [place, road, house, river, contour, depth, shade]
    for l in reversed(layers + [main, basin]):
        prj.addMapLayer(l, False)
    root = prj.layerTreeRoot()
    for l in layers + [main, basin]:
        n = root.addLayer(l); n.setExpanded(False)
        if l in (main, basin):
            n.setItemVisibilityChecked(False)
    r0, c0 = d.rowcol(SHEET.xMinimum(), SHEET.yMaximum()); r1, c1 = d.rowcol(SHEET.xMaximum(), SHEET.yMinimum()); shown = d.array[r0:r1, c0:c1]
    area = float(np.isfinite(shown).sum() * 9 / 4046.8564224); deep = float(np.nanmax(shown)); q = flows[mainstem(dem, flows)]
    say('q', q, 'acres', area, 'deepest', deep)
    b = Builder(prj, Sheet(
        title='100-Year Flood Depth', subtitle='Kickapoo River at Gays Mills, Crawford County, Wisconsin', project='Kickapoo River HAND flood mapping', author='Harrison Stewart', date='23 December 2026',
        number='FL-1', status='For information only',
        facts=[(f'{q * 35.3147:,.0f} ft³/s'.replace(',', ',') if q < 283 else f'{round(q * 35.3147, -2):,.0f} ft³/s', 'river flow used'), (f'{round(area, -1):,.0f} acres', 'flooded on this sheet'), (f'{wet} of {total}', 'mapped buildings in the flood')],
        legend=[depth, house, (river, 'Rivers and streams'), road, contour], location=[main, basin],
        location_text=['Kickapoo River watershed, HUC8 07070006, southwest Wisconsin.', 'The box is this sheet.'],
        notes=['Depth is the water level of each stream reach less the height of the ground above it (HAND method), on a 10 m grid.',
               'The 100-year flow has a 1% chance of being reached or passed in any year.',
               'Levees, bridges, culverts and backwater are not modeled. Not a FEMA map; not for design, insurance or permits.',
               'A building counts as flooded where its outline touches water.'],
        vertical='NAVD 88, contours in feet',
        sources=['HAND: NOAA Office of Water Prediction, release 4.9.9.0. Flows: National Flood Map 1.0.0 (H. Stewart, 2026), from CIROH return periods. Terrain: USGS 3D Elevation Program. Roads, buildings, rivers: © OpenStreetMap contributors.'],
        revisions=[('0', '23 Dec 2026', 'First issue')]), SHEET, 'FL-1 Flood depth', scale=18000)
    say('spare mm', b.spare, 'frame', b.map.extent().toString(0)); prj.layoutManager().addLayout(b.layout)
    b.export(out / 'FL-1-flood-depth.png', 150)
    view(prj, SHEET); save(prj, DATA / 'FL-1 flood depth.qgz')
    return b


def osr_wkt(epsg):
    s = osr.SpatialReference(); s.ImportFromEPSG(epsg); return s.ExportToWkt()


def mainstem(dem, flows):
    """The biggest flow among the reaches on the sheet."""
    ds = ogr.Open(str(HERE.parent / 'testdata/07070006/nwm_streams.gpkg')); l = ds.GetLayer(0); s = l.GetSpatialRef(); s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    u = osr.SpatialReference(); u.ImportFromEPSG(26915); u.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER); t = osr.CoordinateTransformation(u, s)
    g = ogr.CreateGeometryFromWkt('POLYGON((672000 4796500,677000 4796500,677000 4800200,672000 4800200,672000 4796500))'); g.Transform(t); l.SetSpatialFilter(g)
    ids = [int(f['ID'] if l.FindFieldIndex('ID', 1) >= 0 else f['feature_id']) for f in l]
    return max((i for i in ids if i in flows), key=flows.get)
