"""HY-2: every long flood record in Utah, what causes the floods, and how large the 100-year flood is."""
import datetime
import math
from statistics import NormalDist

from maps.common import *
from maps.hydro_basin import AUTHOR, DATE, H, PROJECT, done, rdb, to_map
from maps.parts import Chart, chart, table
from qgis.core import QgsPointXY, QgsRectangle

EPSG = 26912
LEFT_OUT = {'1', '3', '4', '6', '7', '8', 'C', 'O'}            # daily means, dam breaks, "less than", regulated, historic, "more than", changed basins, chance visits


def records(say):
    """The yearly peaks of every station that has at least 20 natural ones, with a Log-Pearson III curve through them."""
    from hydro.stats import Fit
    site = {r['site_no']: r for r in rdb(H / 'sites.rdb')}; move, _ = to_map(); out, read, used = [], 0, 0
    for path in sorted((H / 'peaks').glob('*.rdb')):
        s = site.get(path.stem); year = {}
        if not s: continue
        area = float(s['contrib_drain_area_va'] or s['drain_area_va'] or 0)
        for r in rdb(path):
            read += 1
            if not r.get('peak_va') or LEFT_OUT & set((r.get('peak_cd') or '').replace(' ', '').split(',')): continue
            y, m, d = (int(v or 0) for v in r['peak_dt'].split('-')); w = y + (m >= 10); q = float(r['peak_va'])
            if w not in year or q > year[w][0]: year[w] = (q, m)
        if len(year) < 20 or area <= 0: continue
        used += len(year)
        try: fit = Fit([q for q, _ in year.values()])
        except ValueError: continue
        x, y, _ = move.TransformPoint(float(s['dec_long_va']), float(s['dec_lat_va'])); months = [m for _, m in year.values() if m]
        storm = 100 * sum(7 <= m <= 10 for m in months) / len(months); q100 = fit.flow(100)
        out.append(dict(no=path.stem, name=s['station_nm'], x=x, y=y, area=area, years=len(year), first=min(year), last=max(year), q2=fit.flow(2), q100=q100, low=fit.limits(100)[0], high=fit.limits(100)[1], storm=storm, unit=q100 / area, skew=fit.skew, top=max(q for q, _ in year.values()), fit=fit))
    say(len(out), 'stations,', read, 'peaks read,', used, 'used'); return out, read, used


CAUSE = [(20, '#1f5fa8', 'Under 20% (snowmelt)'), (40, '#6fa3d3', '20 to 40%'), (60, '#a99a8c', '40 to 60%'), (80, '#e08a4a', '60 to 80%'), (101, '#b5451b', 'Over 80% (summer storms)')]
SIZE = [(10, 2.0, 'Under 10'), (30, 3.2, '10 to 30'), (100, 4.8, '30 to 100'), (1e9, 7.0, 'Over 100')]
SNOW = [('10109000', 'Logan River near Logan'), ('10128500', 'Weber River near Oakley'), ('09299500', 'Whiterocks River near Whiterocks')]
STORM = [('09330500', 'Muddy Creek near Emery'), ('09337500', 'Escalante River near Escalante'), ('09408195', 'Fort Pearce Wash near St. George')]
LIST = {'10109000': 'Logan River near Logan', '10128500': 'Weber River near Oakley', '10172200': 'Red Butte Creek, Salt Lake City', '10164500': 'American Fork near American Fork', '10152500': 'Hobble Creek near Springville', '10153800': 'North Fork Provo River',
        '09299500': 'Whiterocks River', '09266500': 'Ashley Creek near Vernal', '09315000': 'Green River at Green River', '09330500': 'Muddy Creek near Emery', '10234500': 'Beaver River near Beaver', '10242000': 'Coal Creek near Cedar City', '09337500': 'Escalante River near Escalante',
        '09405500': 'North Fork Virgin River, Springdale', '09406000': 'Virgin River at Virgin', '09408195': 'Fort Pearce Wash near St. George', '09379500': 'San Juan River at Mexican Hat'}
STATE = QgsRectangle(66000, 4080000, 710000, 4668000)


def color_of(share): return next(c for v, c, _ in CAUSE if share < v)


def three(v):
    """Three figures are as many as a flood estimate deserves."""
    d = 10 ** max(math.floor(math.log10(v)) - 2, 0); return f'{round(v / d) * d:,.0f}'


def frequency(b, s, name, x, y, w, h):
    """One river's own frequency curve: every peak, the fitted line and its 90% limits."""
    k = b.k; z = lambda t: NormalDist().inv_cdf(1 - 1 / t); f = s['fit']; years = [1.01, 1.02, 1.05, 1.1, 1.2, 1.5, 2, 3, 5, 10, 20, 35, 50, 75, 100, 150, 200]; back, peaks = f.plotting()
    dots = [(z(t), q) for t, q in zip(back, peaks) if t > 1.012]; least = min(q for _, q in dots) * 0.6; years = [t for t in years if f.flow(t) > least]      # with low outliers set aside the curve ends where they begin
    curve = [(z(t), f.flow(t)) for t in years]; lim = [f.limits(t) for t in years]; every = [q for _, q in dots] + [v for a in lim for v in a if v > 0] + [q for _, q in curve]; lo, hi = 10 ** math.floor(math.log10(max(min(every), max(every) / 1e4))), 10 ** math.ceil(math.log10(max(every)))
    b.box(x, y, w, h, 0.25, '#ffffff'); b.text(name, x + 2 * k, y + 1.4 * k, w - 4 * k, 4 * k, 6.6, True); b.text(f'{s["area"]:,.0f} mi², {s["years"]} yearly peaks. {s["storm"]:.0f}% came in July to October.', x + 2 * k, y + 5 * k, w - 4 * k, 3 * k, 5.4, color='#555555')
    c = Chart(w - 3 * k, h - 9.5 * k, (z(1.01), z(200)), (lo, hi), ylog=True, unit=k, xticks=[(z(t), f'{t}') for t in (1.05, 1.25, 2, 5, 10, 25, 100)], xname='Return period, years', yname='Peak flow, ft³/s', left=11); tone = color_of(s['storm'])
    c.area([(z(t), a) for t, (a, _) in zip(years, lim)] + [(z(t), v) for t, (_, v) in list(zip(years, lim))[::-1]], tone, 0.16).dots(dots, tone, 0.6, 0.85).line(curve, tone, 0.55).line([(z(100), lo), (z(100), s['q100'])], '#1a1a1a', 0.18, '1,1').say(three(s['q100']), z(100), lo, dx=-1.0, dy=-1.4, anchor='end', bold=True); c.put(b, x + 1.5 * k, y + 8.2 * k)


def floods(say, out):
    from plugins.map_sheet.sheet import Builder, Sheet
    from qgis.core import QgsProperty
    got, read, used = records(say); got = [s for s in got if not any(w in s['name'] for w in ('CANAL', 'DITCH ', 'TAILRACE')) and s['area'] >= 1]; site = {s['no']: s for s in got}; prj = start('What makes Utah flood', EPSG); ink = lambda size, *a, **k: text(size * 1.35, *a, **k)
    path = H / 'floods.gpkg'; path.unlink(missing_ok=True); _, srs = to_map(); ds = ogr.GetDriverByName('GPKG').CreateDataSource(str(path)); l = ds.CreateLayer('stations', srs, ogr.wkbPoint); ds.StartTransaction()
    keys = [('no', ogr.OFTString), ('name', ogr.OFTString), ('area', ogr.OFTReal), ('years', ogr.OFTInteger), ('first', ogr.OFTInteger), ('last', ogr.OFTInteger), ('q2', ogr.OFTReal), ('q100', ogr.OFTReal), ('low', ogr.OFTReal), ('high', ogr.OFTReal), ('storm', ogr.OFTReal), ('unit', ogr.OFTReal), ('skew', ogr.OFTReal)]
    for k, t in keys: l.CreateField(ogr.FieldDefn(k, t))
    for s in sorted(got, key=lambda s: -s['unit']):                                  # large signs first, so the small ones lie on top
        f = ogr.Feature(l.GetLayerDefn()); [f.SetField(k, s[k]) for k, _ in keys]; p = ogr.Geometry(ogr.wkbPoint); p.AddPoint_2D(s['x'], s['y']); f.SetGeometry(p); l.CreateFeature(f)
    f = l = None; ds.CommitTransaction(); ds = None
    ds = gdal.VectorTranslate(str(path), f'/vsizip/{DATA / "hydrorivers_na.zip"}/HydroRIVERS_v10_na_shp/HydroRIVERS_v10_na.shp', format='GPKG', accessMode='update', layerName='rivers', dstSRS=f'EPSG:{EPSG}', spatFilter=[-114.8, 36.5, -108.2, 42.6], where='DIS_AV_CMS >= 0.4', selectFields=['DIS_AV_CMS', 'ORD_STRA'], geometryType='PROMOTE_TO_MULTI'); ds = None
    station = vector(path, 'stations', 'Yearly peaks in July to October'); marks = []
    circle = lambda color, size: QgsMarkerSymbol.createSimple({'name': 'circle', 'size': str(size), 'color': color, 'outline_color': '#ffffff', 'outline_width': '0.35'}); from qgis.core import QgsRendererRange, QgsGraduatedSymbolRenderer
    grow = QgsProperty.fromExpression('CASE ' + ' '.join(f'WHEN "unit" < {v} THEN {s * 1.25}' for v, s, _ in SIZE) + ' END'); low = 0
    for v, color, name in CAUSE: s = circle(color, 4); s.setDataDefinedSize(grow); marks.append(QgsRendererRange(low, v, s, name)); low = v
    station.setRenderer(QgsGraduatedSymbolRenderer('storm', marks)); river = vector(path, 'rivers', 'Rivers'); rules(river, [('Mean flow under 100 ft³/s', '"DIS_AV_CMS" < 3', line('#8fb6d6', 0.18)), ('100 to 700 ft³/s', '"DIS_AV_CMS" >= 3 AND "DIS_AV_CMS" < 20', line('#6d9fc9', 0.4)), ('Over 700 ft³/s', '"DIS_AV_CMS" >= 20', line('#4f88b8', 0.9))])
    size = QgsVectorLayer('Point?crs=EPSG:26912&field=s:string', 'Size: 100-year flood per square mile', 'memory'); size.setRenderer(QgsCategorizedSymbolRenderer('s', [QgsRendererCategory(n, circle('#9a9a9a', s * 1.25), n + ' ft³/s') for _, s, n in SIZE]))
    g = H / 'floods_states.gpkg'; counties(g, EPSG, "STATEFP IN ('49','16','56','08','32','04','35')"); edge = vector(g, 'borders', 'State line'); edge.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#4a4a4a', 'outline_width': '0.5'})))
    label(edge, "if(\"name\" <> 'Utah', upper(\"name\"), NULL)", ink(8, color='#8a8478', halo='white', spacing=1.2)); others = vector(g, 'borders', 'Other states'); others.setSubsetString("\"STATEFP\" <> '49'"); others.setRenderer(QgsSingleSymbolRenderer(fill('255,255,255,150')))
    county = vector(g, 'counties', 'County line'); county.setSubsetString("\"STATEFP\" = '49'"); county.setRenderer(QgsSingleSymbolRenderer(QgsFillSymbol.createSimple({'style': 'no', 'outline_color': '#a39c8f', 'outline_width': '0.15'}))); label(county, '"NAME"', ink(5.6, color='#7d766a', width=0.7), priority=1)
    chosen = vector(path, 'stations', 'Rivers in the table'); chosen.setSubsetString('"no" IN (%s)' % ','.join(f"'{n}'" for n in LIST)); chosen.setRenderer(QgsSingleSymbolRenderer(circle('255,255,255,0', 0.1))); name = 'CASE ' + ' '.join(f"WHEN \"no\" = '{n}' THEN '{t.split(' near ')[0].split(' at ')[0].split(',')[0]}'" for n, t in LIST.items()) + ' END'
    label(chosen, name, ink(6.4, True, color='#1a1a1a', width=1.0), priority=10); s = chosen.labeling().settings(); s.placement = Qgis.LabelPlacement.OrderedPositionsAroundPoint; s.dist = 3; chosen.setLabeling(QgsVectorLayerSimpleLabeling(s))
    load(prj, [chosen, station, edge, county, river, others, hillshade(H / 'utah_wide_shade.tif', opacity=0.5)], [size]); snow = sum(s['storm'] < 20 for s in got); wild = sum(s['storm'] >= 60 for s in got); big = max(got, key=lambda s: s['q100']); say(len(got), snow, wild, big['name'], big['q100'])
    box = QgsRectangle(451000, 4374000, 451000, 4374000).buffered(279000)
    b = Builder(prj, Sheet(title='What Makes Utah Flood', subtitle='Flood season and 100-year flood at stream gauges with 20 or more natural yearly peaks', project=PROJECT, author=AUTHOR, date=DATE, number='HY-2', status='For information only',
        facts=[(f'{len(got)}', 'gauges with long records'), (f'{snow}', 'flood with the snowmelt'), (f'{wild}', 'flood in summer storms')], legend=[station, size, (river, 'Rivers')],
        notes=[f'The 100-year flood has a 1% chance of being reached or passed in any year. It comes from a Log-Pearson III curve through the yearly peaks, with the station\'s own skew and low outliers set aside. {used:,} of {read:,} peaks were used.',
               'Left out: peaks that USGS marks as changed by dams, diversions or cities, dam breaks, historic peaks and daily means.', 'Colored band: 90% confidence limits. A short record makes them wide.', 'Not for design. Utah has regional equations for that (USGS StreamStats).'],
        sources=['Yearly peaks: USGS National Water Information System, December 2026. Method: after USGS Bulletins 17B and 17C. Rivers: HydroRIVERS 1.0 (Lehner and Grill, 2013). Terrain: USGS. Outlines: U.S. Census Bureau.'], seal=False), box, 'HY-2 Floods of Utah', paper='ANSI D (34 × 22 in)', scale=1100000)
    y = b.bottom - b.spare + 1.5 * b.k; dots = {c: [(s['area'], s['q100']) for s in got if color_of(s['storm']) == c] for _, c, _ in CAUSE}
    c, place = chart(b, '100-year flood and size of the basin', y, 46, x_range=(1, 100000), y_range=(10, 200000), xlog=True, ylog=True, xname='Drainage area, mi²', yname='100-year flood, ft³/s', left=12)
    for tone, pts in dots.items(): c.dots(pts, tone, 0.75, 0.9)
    y = c.put(b, *place) + 2.5 * b.k
    rows = [(LIST[n], site[n]['years'], f'{site[n]["area"]:,.0f}', three(site[n]['q2']), three(site[n]['q100']), f'{three(site[n]["low"])} to {three(site[n]["high"])}') for n in LIST if n in site]; y = table(b, 'Floods of 17 rivers, ft³/s', ['River', 'Peaks', 'Area, mi²', '2-year', '100-year', '90% limits'], rows, [0.37, 0.085, 0.115, 0.1, 0.11, 0.22], y, 5.2); say('left in the panel, mm', round(b.bottom - y, 1))
    w, h = 86 * b.k, 56 * b.k
    for side, x in ((SNOW, b.m + 4 * b.k), (STORM, b.x - w - 4 * b.k)):
        for i, (no, name) in enumerate(side): frequency(b, site[no], name, x, b.m + 5 * b.k + i * (h + 4 * b.k), w, h)
    return done(b, prj, box, 'HY-2', 'floods-of-utah', out, say)
