"""Data preparation and cartography shared by the showcase maps. Runs inside QGIS."""
import json
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, osr
from qgis.core import (Qgis, QgsCategorizedSymbolRenderer, QgsColorRampLegendNodeSettings, QgsColorRampShader, QgsCoordinateReferenceSystem, QgsFillSymbol, QgsGradientColorRamp, QgsGradientStop, QgsLineString, QgsLineSymbol, QgsMarkerSymbol, QgsPoint,
                       QgsPalLayerSettings, QgsProject, QgsRasterLayer, QgsReferencedRectangle, QgsRasterShader, QgsRendererCategory, QgsRuleBasedRenderer,
                       QgsSingleBandPseudoColorRenderer, QgsSingleBandGrayRenderer, QgsSingleSymbolRenderer, QgsContrastEnhancement, QgsTextBufferSettings, QgsTextFormat, QgsVectorLayer,
                       QgsVectorLayerSimpleLabeling, QgsSymbolLayer, QgsProperty)
from qgis.PyQt.QtGui import QColor, QFont, QPainter

gdal.UseExceptions(); ogr.UseExceptions()
HERE = Path(__file__).resolve().parent
DATA = HERE / 'data'
FT = 1 / 0.3048
FONT = 'Open Sans'
AREAS = {('amenity', 'parking'): 'parking', ('landuse', 'grass'): 'lawn', ('leisure', 'garden'): 'lawn', ('leisure', 'pitch'): 'field', ('leisure', 'track'): 'field', ('natural', 'wood'): 'wood'}


def osm(path, out, epsg):
    """Overpass JSON to a GeoPackage in the map's own coordinates."""
    to, ll = osr.SpatialReference(), osr.SpatialReference()
    to.ImportFromEPSG(epsg); ll.ImportFromEPSG(4326); ll.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER); to.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    t = osr.CoordinateTransformation(ll, to)
    Path(out).unlink(missing_ok=True)
    ds = ogr.GetDriverByName('GPKG').CreateDataSource(str(out)); layers = {}; ds.StartTransaction()                 # one save at the end: saving every feature takes minutes on a tablet
    for name, kind in (('roads', ogr.wkbLineString), ('buildings', ogr.wkbPolygon), ('rivers', ogr.wkbLineString), ('water', ogr.wkbPolygon), ('places', ogr.wkbPoint), ('parks', ogr.wkbPolygon), ('rails', ogr.wkbLineString), ('areas', ogr.wkbPolygon)):
        layers[name] = ds.CreateLayer(name, to, kind)
        for f in ('class', 'name', 'ref', 'ele', 'short'):
            layers[name].CreateField(ogr.FieldDefn(f, ogr.OFTString))
    for e in json.load(open(path))['elements']:
        tag = e.get('tags', {})
        if e['type'] == 'relation':                                        # a lake too big for one way, or a building with a courtyard: join the edges
            edges = ogr.Geometry(ogr.wkbGeometryCollection); house = 'building' in tag
            for m in e.get('members', []):
                if (m.get('role') == 'outer' or house) and m.get('geometry'):
                    l = ogr.Geometry(ogr.wkbLineString)
                    for p in m['geometry']:
                        l.AddPoint_2D(p['lon'], p['lat'])
                    edges.AddGeometry(l)
            try:
                g = ogr.BuildPolygonFromEdges(edges, 1, 1)
            except RuntimeError:
                continue
            where, cls = ('buildings', tag['building']) if house else ('water', 'water')
        elif e['type'] == 'node':
            where, cls = 'places', tag.get('place') or tag.get('natural') or tag.get('amenity') or tag.get('tourism') or tag.get('waterway'); g = ogr.Geometry(ogr.wkbPoint); g.AddPoint_2D(e['lon'], e['lat'])
        else:
            pts = [(p['lon'], p['lat']) for p in e.get('geometry', []) if p]
            closed = len(pts) > 3 and pts[0] == pts[-1]
            where, cls = (('buildings', tag['building']) if 'building' in tag and closed else ('roads', tag['highway']) if 'highway' in tag else
                          ('water', 'water') if tag.get('natural') == 'water' and closed else ('rivers', tag['waterway']) if 'waterway' in tag else
                          ('parks', 'park') if tag.get('leisure') == 'park' and closed else ('rails', 'rail') if 'railway' in tag else
                          ('areas', AREAS[k]) if closed and (k := next((k for k in AREAS if tag.get(k[0]) == k[1]), None)) else (None, None))
            if not where or len(pts) < 2:
                continue
            line = ogr.Geometry(ogr.wkbLinearRing if where in ('buildings', 'water', 'parks', 'areas') else ogr.wkbLineString)
            for p in pts:
                line.AddPoint_2D(*p)
            g = line
            if where in ('buildings', 'water', 'parks', 'areas'):
                g = ogr.Geometry(ogr.wkbPolygon); g.AddGeometry(line)
        if not cls:
            continue
        g.Transform(t); f = ogr.Feature(layers[where].GetLayerDefn()); f['class'], f['name'], f['ref'], f['ele'], f['short'] = cls, tag.get('name'), tag.get('ref'), tag.get('ele'), tag.get('short_name'); f.SetGeometry(g); layers[where].CreateFeature(f)
    f = g = layers = None; ds.CommitTransaction(); ds = None


def terrain(dem, stem, contour_ft=20, unit=FT, z=1.6):
    """Soft hillshade from several directions, and contours in feet."""
    smooth = f'/vsimem/{stem}.tif'
    src = gdal.Open(str(dem)); g = src.ReadAsArray().astype(np.float32)
    for _ in range(3):                                                     # lidar noise makes nervous contours
        p = np.pad(g, 1, 'edge'); g = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:] + 2 * p[1:-1, 1:-1] + 0.7 * (p[:-2, :-2] + p[2:, 2:] + p[:-2, 2:] + p[2:, :-2])) / 8.8
    d = gdal.GetDriverByName('GTiff').Create(smooth, src.RasterXSize, src.RasterYSize, 1, gdal.GDT_Float32)          # not a copy: that would keep the old statistics
    d.SetGeoTransform(src.GetGeoTransform()); d.SetProjection(src.GetProjection()); d.GetRasterBand(1).WriteArray(g * np.float32(unit)); d = None
    shade, lines = DATA / f'{stem}_shade.tif', DATA / f'{stem}_contours.gpkg'
    gdal.DEMProcessing(str(shade), str(dem), 'hillshade', multiDirectional=True, zFactor=z, creationOptions=['COMPRESS=DEFLATE', 'TILED=YES'])
    lines.unlink(missing_ok=True); s = gdal.Open(smooth); srs = osr.SpatialReference(); srs.ImportFromWkt(s.GetProjection())
    mem = gdal.GetDriverByName('MEM').Create('', 0, 0, 0, gdal.GDT_Unknown); l = mem.CreateLayer('contours', srs, ogr.wkbLineString)
    l.CreateField(ogr.FieldDefn('id', ogr.OFTInteger)); l.CreateField(ogr.FieldDefn('ft', ogr.OFTReal))
    gdal.ContourGenerateEx(s.GetRasterBand(1), l, options=[f'LEVEL_INTERVAL={contour_ft}', 'ID_FIELD=0', 'ELEV_FIELD=1'])
    shortest = 40 * abs(src.GetGeoTransform()[1])                          # tiny rings are only noise
    gdal.VectorTranslate(str(lines), mem, format='GPKG', layerName='contours', SQLStatement=f'SELECT ft, geometry FROM contours WHERE ST_Length(geometry) > {shortest}', SQLDialect='SQLite').Close()
    return shade, lines


def text(size, bold=False, color='#1a1a1a', halo='white', width=0.8, italic=False, spacing=0):
    f = QgsTextFormat(); q = QFont(FONT); q.setBold(bold); q.setItalic(italic); q.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    f.setFont(q); f.setSize(size); f.setColor(QColor(color))
    b = QgsTextBufferSettings(); b.setEnabled(bool(halo)); b.setSize(width); b.setColor(QColor(halo or 'white')); b.setOpacity(0.85); f.setBuffer(b)
    return f


def label(layer, field, fmt, along=False, distance=0.0, rule=None, priority=5, every=0):
    s = QgsPalLayerSettings(); s.fieldName = field; s.isExpression = True; s.setFormat(fmt); s.priority = priority
    if along:
        s.placement = Qgis.LabelPlacement.Curved if along == 'curved' else Qgis.LabelPlacement.Line
        ls = s.lineSettings(); ls.setPlacementFlags(Qgis.LabelLinePlacementFlag.OnLine if distance == 0 else Qgis.LabelLinePlacementFlag.AboveLine); ls.setMergeLines(True); s.setLineSettings(ls); s.dist = distance
    if every:
        s.repeatDistance = every
    layer.setLabeling(QgsVectorLayerSimpleLabeling(s)); layer.setLabelsEnabled(True)


def vector(path, table, name):
    v = QgsVectorLayer(f'{path}|layername={table}', name, 'ogr'); assert v.isValid(), (path, table)
    return v


def rules(layer, items):
    """items: (name, expression, symbol)"""
    root = QgsRuleBasedRenderer.Rule(None)
    for name, expr, symbol in items:
        root.appendChild(QgsRuleBasedRenderer.Rule(symbol, 0, 0, expr, name))
    layer.setRenderer(QgsRuleBasedRenderer(root))


def line(color, width, dash=None, casing=None, cap='round'):
    s = QgsLineSymbol.createSimple({'color': color, 'width': str(width), 'capstyle': cap, 'joinstyle': 'round', **({'use_custom_dash': '1', 'customdash': dash} if dash else {})})
    if casing:
        under = QgsLineSymbol.createSimple({'color': casing[0], 'width': str(width + 2 * casing[1]), 'capstyle': cap, 'joinstyle': 'round'})
        s.insertSymbolLayer(0, under.symbolLayer(0).clone())
    return s


def fill(color, outline=None, width=0.1):
    return QgsFillSymbol.createSimple({'color': color, 'outline_color': outline or color, 'outline_width': str(width), 'outline_style': 'solid' if outline else 'no'})


def hillshade(path, name='Hillshade', opacity=0.42):
    r = QgsRasterLayer(str(path), name); g = QgsSingleBandGrayRenderer(r.dataProvider(), 1)
    c = QgsContrastEnhancement(r.dataProvider().dataType(1)); c.setMinimumValue(40); c.setMaximumValue(225); c.setContrastEnhancementAlgorithm(QgsContrastEnhancement.ContrastEnhancementAlgorithm.StretchToMinimumMaximum)
    g.setContrastEnhancement(c); g.setOpacity(opacity); r.setRenderer(g)
    return r


def colors(layer, items, low, opacity=1.0, steps=False):
    """items: (value, color, name). Range and ramp are stored as well: without them QGIS makes up new classes when the layer's properties are opened."""
    kind = QgsColorRampShader.Type.Discrete if steps else QgsColorRampShader.Type.Interpolated; high = max(v for v, _, _ in items if v < float('inf'))
    ramp = QgsGradientColorRamp(QColor(items[0][1]), QColor(items[-1][1]), False, [QgsGradientStop((v - low) / (high - low), QColor(c)) for v, c, _ in items[1:-1]])
    s = QgsColorRampShader(low, high, ramp, kind); s.setColorRampItemList([QgsColorRampShader.ColorRampItem(v, QColor(c), n) for v, c, n in items])
    named = QgsColorRampLegendNodeSettings(); named.setUseContinuousLegend(False); s.setLegendSettings(named)        # name the steps, not just the two ends
    shader = QgsRasterShader(low, high); shader.setRasterShaderFunction(s); r = QgsSingleBandPseudoColorRenderer(layer.dataProvider(), 1, shader)
    r.setClassificationMin(low); r.setClassificationMax(high); r.setOpacity(opacity); layer.setRenderer(r)


def classes(layer, items, opacity=0.85):
    """items: (upper limit, color, name)"""
    colors(layer, items, 0, opacity, steps=True)


def contours(path, index=100, small=20, unit='ft', dark='#8a5a2b', light='#b08a5e', ink='#6d4420', where='1'):
    v = vector(path, 'contours', 'Contours')
    rules(v, [(f'Index contour ({index:,} {unit})', f'{where} AND "ft" % {index} = 0', line(dark, 0.26)), (f'Contour ({small} {unit})', f'{where} AND "ft" % {index} <> 0', line(light, 0.1))])
    f = text(5.2, color=ink, width=0.6); label(v, f'if("ft" % {index} = 0, to_string("ft"), NULL)', f, along='curved', every=60)
    return v


def roads(path):
    v = vector(path, 'roads', 'Roads')
    rules(v, [('Highway', "\"class\" IN ('motorway','trunk','primary','secondary')", line('#fbd38d', 0.75, casing=('#7a5a24', 0.16))),
              ('Local road', "\"class\" IN ('tertiary','residential','unclassified','service','living_street')", line('#ffffff', 0.38, casing=('#8f8f8f', 0.11))),
              ('Track or path', "\"class\" IN ('track','path','footway','cycleway')", line('#8b7355', 0.16, dash='1;0.7'))])
    label(v, "CASE WHEN \"class\" IN ('primary','secondary','trunk') THEN coalesce(regexp_replace(\"ref\", ';.*', ''), \"name\") WHEN \"class\" IN ('tertiary','residential','unclassified') THEN \"name\" END",
          text(5.4, color='#3a3a3a', width=0.7), along=True, distance=0.5, every=80)
    return v


def tint(path, stops, name, opacity=1.0, unit='ft', legend=None):
    """Elevation colors, smooth between the stops. legend: the values worth naming."""
    r = QgsRasterLayer(str(path), name); colors(r, [(v, c, f'{v:,.0f} {unit}') for v, c in stops], stops[0][0], opacity)
    return r


def scaled(src, out, factor):
    d = gdal.Open(str(src)); a = d.ReadAsArray().astype(np.float32) * np.float32(factor); Path(out).unlink(missing_ok=True); Path(str(out) + '.aux.xml').unlink(missing_ok=True)
    o = gdal.GetDriverByName('GTiff').Create(str(out), d.RasterXSize, d.RasterYSize, 1, gdal.GDT_Float32, ['COMPRESS=DEFLATE', 'PREDICTOR=3', 'TILED=YES'])
    o.SetGeoTransform(d.GetGeoTransform()); o.SetProjection(d.GetProjection()); o.GetRasterBand(1).WriteArray(a); o = None
    return out


def points(path, name, where, symbol, expr, fmt, distance=1.2):
    v = vector(path, 'places', name); v.setSubsetString(where); v.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple(symbol)))
    s = QgsPalLayerSettings(); s.fieldName = expr; s.isExpression = True; s.setFormat(fmt); s.placement = Qgis.LabelPlacement.OrderedPositionsAroundPoint; s.dist = distance; s.priority = 9
    v.setLabeling(QgsVectorLayerSimpleLabeling(s)); v.setLabelsEnabled(True)
    return v


def start(title, epsg):
    p = QgsProject.instance(); p.clear(); p.setTitle(title); p.setCrs(QgsCoordinateReferenceSystem(f'EPSG:{epsg}')); m = p.metadata(); m.setAuthor('Harrison Stewart'); p.setMetadata(m); return p


def load(prj, layers, hidden=()):
    for l in [*layers, *hidden]:
        prj.addMapLayer(l, False); n = prj.layerTreeRoot().addLayer(l); n.setExpanded(False); n.setItemVisibilityChecked(l not in hidden)


def extras(path, epsg, section=None, spots=(), states=()):
    """The section line, named spots and the state outlines for the location map, in one file."""
    Path(path).unlink(missing_ok=True); to = osr.SpatialReference(); to.ImportFromEPSG(epsg); to.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ds = ogr.GetDriverByName('GPKG').CreateDataSource(str(path))
    if section:
        l = ds.CreateLayer('section', to, ogr.wkbLineString); l.CreateField(ogr.FieldDefn('name', ogr.OFTString)); g = ogr.Geometry(ogr.wkbLineString)
        for q in section:
            g.AddPoint_2D(*q)
        f = ogr.Feature(l.GetLayerDefn()); f['name'] = 'A'; f.SetGeometry(g); l.CreateFeature(f); f = None
        l = ds.CreateLayer('ends', to, ogr.wkbPoint); l.CreateField(ogr.FieldDefn('name', ogr.OFTString))
        for name, q in (('A', section[0]), ("A'", section[-1])):
            g = ogr.Geometry(ogr.wkbPoint); g.AddPoint_2D(*q); f = ogr.Feature(l.GetLayerDefn()); f['name'] = name; f.SetGeometry(g); l.CreateFeature(f); f = None
    if spots:
        l = ds.CreateLayer('spots', to, ogr.wkbPoint); l.CreateField(ogr.FieldDefn('name', ogr.OFTString)); l.CreateField(ogr.FieldDefn('ft', ogr.OFTReal))
        for name, x, y, ft in spots:
            g = ogr.Geometry(ogr.wkbPoint); g.AddPoint_2D(x, y); f = ogr.Feature(l.GetLayerDefn()); f['name'], f['ft'] = name, ft; f.SetGeometry(g); l.CreateFeature(f); f = None
    if states:                                                             # Natural Earth, public domain, ships with QGIS
        from qgis.core import QgsApplication
        w = gdal.OpenEx(QgsApplication.pkgDataPath() + '/resources/data/world_map.gpkg'); s = w.GetLayer('states_provinces').GetSpatialRef(); s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
        t = osr.CoordinateTransformation(s, to); l = ds.CreateLayer('states', to, ogr.wkbMultiPolygon); l.CreateField(ogr.FieldDefn('name', ogr.OFTString)); src = w.GetLayer('states_provinces')
        src.SetAttributeFilter("name IN (%s) AND iso_a2 = 'US'" % ','.join(f"'{n}'" for n in states))
        for q in src:
            g = q.GetGeometryRef().Clone(); g.Transform(t); f = ogr.Feature(l.GetLayerDefn()); f['name'] = q['name']; f.SetGeometry(ogr.ForceToMultiPolygon(g)); l.CreateFeature(f); f = None
        q = None
    l = ds = None


def section_layers(path):
    v = vector(path, 'section', 'Section line'); v.setRenderer(QgsSingleSymbolRenderer(line('#b3123a', 0.45, casing=('#ffffff', 0.2), dash=None)))
    e = vector(path, 'ends', 'Section ends'); e.setRenderer(QgsSingleSymbolRenderer(QgsMarkerSymbol.createSimple({'name': 'circle', 'size': '4.6', 'color': '#ffffff', 'outline_color': '#b3123a', 'outline_width': '0.45'})))
    s = QgsPalLayerSettings(); s.fieldName = 'name'; s.setFormat(text(7, True, '#b3123a', None)); s.placement = Qgis.LabelPlacement.OverPoint; s.priority = 10
    o = s.placementSettings(); o.setOverlapHandling(Qgis.LabelOverlapHandling.AllowOverlapIfRequired); s.setPlacementSettings(o)
    e.setLabeling(QgsVectorLayerSimpleLabeling(s)); e.setLabelsEnabled(True)
    f = next(v.getFeatures()); g = f.geometry(); points = g.asPolyline() if not g.isMultipart() else g.asMultiPolyline()[0]
    return v, e, QgsLineString([QgsPoint(q) for q in points])


def states(path):
    v = vector(path, 'states', 'States'); v.setRenderer(QgsSingleSymbolRenderer(fill('#e4dfd3', '#7a7466', 0.2)))
    label(v, '"name"', text(6, color='#555555', halo='#e4dfd3')); return v


def counties(out, epsg, where='1=1'):
    """County outlines from the Census Bureau, with what the caller wants of them, in the map's coordinates."""
    Path(out).unlink(missing_ok=True)
    gdal.VectorTranslate(str(out), f'/vsizip/{DATA / "counties.zip"}', format='GPKG', layerName='counties', dstSRS=f'EPSG:{epsg}', where=where, geometryType='PROMOTE_TO_MULTI').Close()
    gdal.VectorTranslate(str(out), str(out), format='GPKG', accessMode='update', layerName='borders', geometryType='MULTIPOLYGON', SQLDialect='SQLite',
                         SQLStatement='SELECT "STATEFP", "STATE_NAME" AS name, ST_Union(geom) AS geom FROM counties GROUP BY "STATEFP"').Close()
    return out


def sheet_done(b, prj, box, number, title, out, say):
    say(number, 'spare', b.spare, b.map.extent().toString(0)); prj.layoutManager().addLayout(b.layout)
    b.export(out / f'{number}-{title}.png', 150); view(prj, box); save(prj, DATA / f'{number} {title.replace("-", " ")}.qgz')
    return b


def view(prj, box):
    """What the project shows when it opens."""
    from qgis.utils import iface
    v = prj.viewSettings(); area = QgsReferencedRectangle(box, prj.crs()); v.setDefaultViewExtent(area); v.setPresetFullExtent(area)
    c = iface.mapCanvas(); c.setDestinationCrs(prj.crs()); c.setExtent(box); c.refresh()     # the canvas is stored too, and QGIS 3 only looks at that
    # QGIS 3 asks how to convert each layer while it opens a project. The usual conversion is right for these maps.
    how = prj.transformContext(); world = QgsCoordinateReferenceSystem('EPSG:4326')
    for crs in {l.crs().authid(): l.crs() for l in prj.mapLayers().values()}.values():
        for other in (world, prj.crs()):
            if crs != other:
                how.addCoordinateOperation(crs, other, '')
    prj.setTransformContext(how)


def for_both(xml):
    """QGIS 4 writes <properties name="X">, QGIS 3 only knows <X> and would lose the coordinate system. QGIS 4 reads both, so write the older way."""
    import re
    a = xml.index(b'<properties name="properties">'); end = b'\n  </properties>\n'; b = xml.index(end, a) + len(end); stack = []

    def tag(m):
        if m[0].startswith(b'</'):
            return b'</' + stack.pop() + b'>'
        name = m[1]; assert re.fullmatch(rb'[A-Za-z_][\w.-]*', name), name
        if not m[0].endswith(b'/>'):
            stack.append(name)
        return b'<' + name + m[2]
    new = re.sub(rb'<properties name="([^"]*)"([^>]*>)|</properties>', tag, xml[a:b]); assert not stack
    return re.sub(rb'(<qgis [^>]*?version=")[^"]*', rb'\g<1>3.44.17-Solothurn', xml[:a] + new + xml[b:], count=1)


def save(prj, path):
    """The project beside its data, with relative paths, so the folder can be moved."""
    import re, shutil, zipfile
    prj.setFilePathStorage(Qgis.FilePathType.Relative); assert prj.write(str(path)), (path, prj.error())
    # layouts keep full paths for some layers, and the file names who saved it on which computer: neither belongs in a shared project
    new = str(path) + '.new'
    with zipfile.ZipFile(path) as a, zipfile.ZipFile(new, 'w', zipfile.ZIP_DEFLATED) as b:
        for n in a.namelist():
            d = a.read(n)
            if n.endswith('.qgs'):
                d = d.replace(str(Path(path).parent).encode() + b'/', b'./'); d = for_both(re.sub(rb' saveUser="[^"]*"', b'', d, count=1))
            b.writestr(n, d)
    shutil.move(new, path)
