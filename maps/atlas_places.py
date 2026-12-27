"""The places of the flood atlas. A file places.json in the folder ATLAS adds places or replaces them (see research/metro.py)."""
import json
import os
from collections import namedtuple

from osgeo import osr

Place = namedtuple('Place', 'city state what lon lat km hucs epsg style lake cell of code note', defaults=['', 5, '', '', '']); YEARS = (1, 2, 5, 10, 25, 50, 100, 200, 500)
PLACES = {
    'provo': Place('Provo', 'Utah', 'Provo River and Utah Lake tributaries', -111.665, 40.245, 13, ('16020203', '16020201'), 26912, 'Topographic', 'Utah Lake'),
    'saltlake': Place('Salt Lake City', 'Utah', 'Jordan River and its canyon creeks', -111.915, 40.7, 15, ('16020204',), 26912, 'Night operations'),
    'stgeorge': Place('St. George', 'Utah', 'Virgin River and Santa Clara River', -113.575, 37.085, 13, ('15010008', '15010009', '15010010'), 26912, 'Model output'),
    'ogden': Place('Ogden', 'Utah', 'Weber River and Ogden River', -112.005, 41.225, 13, ('16020102',), 26912, 'Blueprint'),
    'logan': Place('Logan', 'Utah', 'Logan River and Little Bear River', -111.865, 41.725, 13, ('16010203', '16010202'), 26912, 'Report figure'),
    'kerrville': Place('Kerrville', 'Texas', 'Guadalupe River', -99.135, 30.04, 12, ('12100201',), 26914, 'Classic'),
    'braunfels': Place('New Braunfels', 'Texas', 'Guadalupe River and Comal River', -98.11, 29.7, 12, ('12100202',), 26914, 'Flood study'),
    'houston': Place('Houston', 'Texas', 'Buffalo Bayou, White Oak Bayou and Brays Bayou', -95.375, 29.745, 15, ('12040104',), 26915, 'Night operations'),
    'dallas': Place('Dallas', 'Texas', 'Trinity River', -96.79, 32.745, 16, ('12030105', '12030102', '12030103'), 26914, 'Blueprint'),
    'austin': Place('Austin', 'Texas', 'Colorado River, Onion Creek and Williamson Creek', -97.735, 30.205, 16, ('12090205', '12090301'), 26914, 'Model output'),
    'tuscaloosa': Place('Tuscaloosa', 'Alabama', 'Black Warrior River', -87.575, 33.2, 15, ('03160112', '03160113'), 26916, 'Topographic'),
    'montgomery': Place('Montgomery', 'Alabama', 'Catoma Creek and streams of the city', -86.33, 32.385, 17, ('03150201',), 26916, 'Plan sheet'),
    'selma': Place('Selma', 'Alabama', 'Alabama River', -87.02, 32.405, 14, ('03150201', '03150202'), 26916, 'Report figure'),
    'elba': Place('Elba', 'Alabama', 'Pea River and Whitewater Creek', -86.075, 31.415, 12, ('03140202',), 26916, 'Plan sheet'),
    'huntsville': Place('Huntsville', 'Alabama', 'Huntsville Spring Branch and Indian Creek', -86.625, 34.65, 18, ('06030002',), 26916, 'Flood study'),
}
# cell: meters of the grid its maps are counted on. of: the larger place it is cut from. code: its sheet number. note: what its maps leave out.
if os.path.exists(more := os.path.join(os.environ.get('ATLAS', ''), 'places.json')): PLACES |= {k: Place(**{**v, 'hucs': tuple(v['hucs'])}) for k, v in json.load(open(more)).items()}
# NOAA's HAND data has no reservoirs, not even those that look like a river. Their own floods are missing, and the sheets say so.
POOL = {'montgomery': 'the Alabama River', 'huntsville': 'the Tennessee River (Wheeler Lake)', 'austin': 'the Colorado River above Longhorn Dam', 'logan': 'the Bear River in Cutler Reservoir'}


def missing(key): return PLACES[key].note.split('|') if PLACES[key].note else [f'Not on this map: floods of {POOL[key]}. It is a reservoir here, and NOAA leaves reservoirs out of HAND. Land beside it can flood much more than shown.'] if key in POOL else []


def root(key):
    """The larger place a sheet is cut from, or the place itself: the study and the line work are kept there."""
    return PLACES[key].of or key


def middle(p):
    a, b = osr.SpatialReference(), osr.SpatialReference(); a.ImportFromEPSG(4326); b.ImportFromEPSG(p.epsg)
    for s in (a, b):
        s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return osr.CoordinateTransformation(a, b).TransformPoint(p.lon, p.lat)[:2]


def box(p):
    """The square the data covers: (west, south, east, north) in the map's own coordinates."""
    x, y = middle(p); w = p.km * 600
    return [x - w, y - w, x + w, y + w]


def frame(p, wide, high, scales):
    """What fits on a map of so many millimeters at the smallest usual scale the data still fills: (box, scale)."""
    x, y = middle(p); s = max(s for s in scales if max(wide, high) * s / 1000 <= p.km * 1200); w, h = wide * s / 2000, high * s / 2000
    return [x - w, y - h, x + w, y + h], s
