"""Comparison sheets: where it floods all the time against how far, and how deep, the large floods reach.

    atlas_compare.py PLACES...
Two maps a place. Each has two answers in one color, and its legend is the table of both, with the square miles in every combination:
  often   the smallest flood that reaches a spot  x  the depth there in the 500-year flood
  seen    how often satellites saw water come back (1984 to 2021)  x  the smallest modeled flood that reaches it
The modeled floods come from atlas_floods.py, the satellite record from the European Commission's Global Surface Water. Runs in QGIS's Python.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); W = Path(os.environ['ATLAS']); D = W / 'data'
import numpy as np                                                                    # noqa: E402
from osgeo import gdal                                                                # noqa: E402

from maps import atlas                                                                # noqa: E402
from maps.atlas_places import PLACES, YEARS, box, frame, missing                               # noqa: E402

gdal.UseExceptions(); STYLE = {'montgomery': 'Report figure'}; ORDER = ('dallas', 'montgomery', 'logan', 'saltlake')
# Two scales mixed: to the right it turns blue-green, upward purple, and where both are high dark blue (after Joshua Stevens).
MIX = (('#cfcfd6', '#8fd3d6', '#2fa9ad'), ('#d493c4', '#8d8fc4', '#3a86ad'), ('#b8429c', '#77489c', '#262f78'))
SEEN = 'https://storage.googleapis.com/global-surface-water/downloads2021/recurrence/recurrence_{w}W_{n}Nv1_4_2021.tif'


def seen(key):
    """In how many of 100 years water came back, as the satellites saw it. 0: never."""
    p = PLACES[key]; out = D / f'{key}-seen.tif'
    if not out.exists():
        url = SEEN.format(w=int(-(p.lon // 10) * 10), n=int((p.lat // 10 + 1) * 10)); part = str(out) + '.part'
        gdal.Warp(part, '/vsicurl/' + url, format='GTiff', dstSRS=f'EPSG:{p.epsg}', outputBounds=box(p), xRes=5, yRes=5, resampleAlg='near', creationOptions=['COMPRESS=DEFLATE', 'TILED=YES']).Close(); os.rename(part, out)
    d = gdal.Open(str(out)); a = d.GetRasterBand(1).ReadAsArray(); d = None
    a = np.where(a > 100, 0, a); lake = atlas.lake(key, (gdal.Open(str(out)).GetGeoTransform(), gdal.Open(str(out)).GetProjection()), a.shape)
    if lake is not None: a[lake] = 0
    return a


def sheet(key, kind, number, out):
    from qgis.core import QgsPalettedRasterRenderer, QgsRasterLayer, QgsRectangle
    from qgis.PyQt.QtGui import QColor
    from maps.common import extras, start, states
    from plugins.map_sheet.sheet import FEET_SCALES, STYLES, Builder, Sheet
    p, style = PLACES[key], STYLE.get(key, 'Flood study'); made = W / 'made'; made.mkdir(exist_ok=True); prj = start(f'{p.city} comparison', p.epsg)
    view, scale = frame(p, 317.8 if not STYLES[style].border else 323.8, 263.4, FEET_SCALES)
    first = None                                                                       # 1 to 9: the smallest flood that reaches a spot
    for i, y in reversed(list(enumerate(YEARS, 1))):
        d, at = atlas.depth(key, y); deep = d if y == 500 else deep; first = np.zeros(d.shape, np.uint8) if first is None else first; first[d > 0] = i
    wet = first > 0; part = (first > 0).astype(int) * (1 + (first <= 5) + (first <= 2))         # 1: 50 to 500 years, 2: 5 to 25, 3: 1 or 2
    if kind == 'often':
        up = np.where(wet, np.digitize(deep, [3, 10]), 0); code = np.where(wet, up * 3 + part, 0)
        across, side = (('50 to 500', '5 to 25', '1 or 2'), 'Smallest flood that reaches it, years'), (('Under 3 ft', '3 to 10 ft', 'Over 10 ft'), 'Depth in the 500-year flood')
    else:
        s = seen(key); up = np.digitize(s, [1, 50]); right = np.where(part == 3, 2, np.where(part > 0, 1, 0)); code = up * 3 + right + 1; code[(up == 0) & (right == 0)] = 0
        across, side = (('Not reached', '5 to 500', '1 or 2'), 'Smallest modeled flood that reaches it, years'), (('Never', 'Under half\nthe years', 'Half the years\nor more'), 'Satellites saw water in')
    area = {c: atlas.covered(np.where(code == c, 1.0, 0.0), at, view) for c in range(1, 10)}; total = sum(area.values())
    back = QgsRasterLayer(str(D / f'{key}-base.tif'), 'USGS base map'); lay = QgsRasterLayer(str(atlas.write(made / f'{key}-{kind}.tif', code.astype(np.uint8), at)), 'Comparison')
    lay.setRenderer(QgsPalettedRasterRenderer(lay.dataProvider(), 1, [QgsPalettedRasterRenderer.Class(c, QColor(MIX[(c - 1) // 3][(c - 1) % 3]), str(c)) for c in range(1, 10)])); lay.setOpacity(0.92)
    where = made / f'{key}-state.gpkg'
    if not where.exists(): extras(where, p.epsg, states=[p.state])
    loc = states(where); prj.addMapLayers([lay, back, loc])
    if kind == 'often':
        title, always = 'How often against how deep', area[3] + area[6] + area[9]
        facts = [(atlas.miles(always), 'flood every year or two'), (atlas.miles(total), 'reached by the 500-year flood'), (f'{100 * always / total:.0f}%', 'of the reach floods often')]
        how = ['Dark blue: floods often, and a rare flood gets over 10 ft deep. Green: often but shallow. Magenta: seldom, but then deep. Gray: seldom and shallow.', atlas.followed(key)]
        more = []
    else:
        saw = sum(area[c] for c in range(4, 10)); both = sum(area[c] for c in (5, 6, 8, 9)); title = 'Seen from space against modeled'
        facts = [(f'{100 * both / saw:.0f}%', 'of the water seen is in the modeled reach'), (atlas.miles(both), 'overlap'), (atlas.miles(area[1] + area[2] + area[3]), 'modeled, never seen')]
        how = ['Dark blue is where both agree that water comes at least every second year: a 2-year flood has a 50% chance in any year. Magenta: seen, but not modeled: mostly lakes, ponds and marshes that no modeled river fills, and some dark roofs. Green: modeled, but never seen.',
               'Satellites pass every 8 to 16 days and cannot see through trees or clouds. They miss short floods: "never seen" is not "never flooded".', atlas.followed(key)]
        more = ['Water seen from space: Global Surface Water 1984 to 2021 (recurrence), European Commission JRC and Google.']
    s = Sheet(title=title, subtitle=f'{p.what}, {p.city}, {p.state}', project=f'{p.state} flood atlas: {p.city}', author='Harrison Stewart', date='25 December 2026', number=number, status='For information only',
              notes=['A screening map from terrain (HAND) and estimated flows. Not for design, insurance or permits, and not a FEMA map.', *missing(key), *how], sources=['Terrain: NOAA Office of Water Prediction, HAND 4.9, hosted by CIROH. Flows: USGS stream gauges and NOAA National Water Model statistics. Base map: USGS The National Map.', *more],
              revisions=[('0', '25 Dec 2026', 'First issue')], facts=facts, location=[loc] if kind == 'often' else [])

    class Table(Builder):
        """The legend is the table of both answers, so a color can be looked up from either side, with its square miles."""
        def _legend(self, left, y, inner):
            k = self.k; head = 21 * k; cell = (inner - head) / 3; high = 11.5 * k; self.text(side[1], left, y, head + cell, 6.5 * k, 6.2, True); y += 4.5 * k
            for row in (2, 1, 0):
                self.text(side[0][row], left, y + (3.9 if '\n' not in side[0][row] else 2.6) * k, head - 1.5 * k, 7.5 * k, 6.2)
                for col in range(3):
                    c = row * 3 + col + 1; x = left + head + col * cell; none = kind == 'seen' and c == 1
                    if none: self.text('dry', x, y + 3.9 * k, cell, 4 * k, 6.2, color='#555555', center=True); continue
                    self.box(x, y, cell - 0.6 * k, high - 0.6 * k, 0, MIX[row][col]); self.text(atlas.miles(area[c]), x, y + 3.6 * k, cell - 0.6 * k, 4 * k, 7, True, '#fefefe' if c in (6, 7, 8, 9) else '#111111', center=True)
                y += high
            for col in range(3): self.text(across[0][col], left + head + col * cell, y + 0.6 * k, cell, 3.5 * k, 6.2, center=True)
            self.text(across[1], left + head, y + 4.2 * k, inner - head, 3.5 * k, 6.2, True, center=True); return y + 8 * k
    b = Table(prj, s, QgsRectangle(*view), title, 'ANSI B (17 × 11 in)', scale, layers=[lay, back], style=style)
    r = b.export(out, 170); print(key, kind, {c: round(a, 2) for c, a in area.items()}, 'spare %.0f mm' % b.spare, r, flush=True); assert b.spare >= 0, 'the panel is too full'


def main():
    from qgis.core import QgsApplication
    QgsApplication.setPrefixPath(os.environ.get('QGIS_PREFIX', '/app'), True); app = QgsApplication([], True); app.initQgis(); (W / 'pdf').mkdir(exist_ok=True)
    for key in sys.argv[1:] or ORDER:
        atlas.base(key)
        for i, kind in enumerate(('often', 'seen'), 1): sheet(key, kind, f'CM-{ORDER.index(key) + 1 if key in ORDER else 9}.{i}', W / 'pdf' / f'compare-{key}-{i}.{os.environ.get("KIND", "pdf")}')
    sys.stdout.flush(); os._exit(0)


if __name__ == '__main__':
    main()
