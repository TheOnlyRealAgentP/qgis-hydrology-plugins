"""Where NOAA's flood data comes from: watersheds, HAND files, and National Water Model flows.

The same public sources FIMserv uses, and only the ones that need no key or sign-in. Nothing here asks for one,
reads one, or sends one: every address below opens in a web browser.
"""
import csv
import datetime
import os
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np

from .hydro import net, stats
from .hydro.net import Stopped, Trouble

HAND = 'https://ciroh-owp-hand-fim.s3.amazonaws.com/'                         # NOAA OWP HAND, hosted by CIROH, open to everyone
RELEASES = {'4.9 (newest)': 'hand_fim_4_9_9_0', '4.8': 'hand_fim_4_8_7_2', '4.5': 'hand_fim_4_5_2_11'}
WATERSHEDS = 'https://hydro.nationalmap.gov/arcgis/rest/services/wbd/MapServer/4/query'
RIVERS = 'https://maps.water.noaa.gov/server/rest/services/reference/static_nwm_flowlines/MapServer/0/query'
FORECAST = 'https://storage.googleapis.com/national-water-model/'
PAST = 'https://noaa-nwm-retrospective-3-0-pds.s3.amazonaws.com/CONUS/netcdf/CHRTOUT/'
FIRST_DAY, LAST_DAY = datetime.date(1979, 2, 1), datetime.date(2023, 1, 31)   # what the look back in time covers
KNOWN = (2, 5, 10, 25, 50)                               # what NOAA publishes
YEARS = (1, *KNOWN, 100, 200, 500)                        # the others lie on the same curve
CFS = 0.028316846592
PARTS = re.compile(r'branches/\d+/(rem_zeroed_masked|gw_catchments_reaches_filtered_addedAttributes)_\d+\.tif$')
TABLES = re.compile(r'branches/\d+/hydroTable_\d+\.csv$')
EXTRA = ('branch_ids.csv', 'nwm_subset_streams.gpkg', 'wbd8_clp.gpkg')
utc = lambda: datetime.datetime.now(datetime.timezone.utc)                    # noqa: E731


def watershed(lon, lat, stop=lambda: False):
    """The 8-digit watershed at a point: (number, name)."""
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise Trouble('That spot is not on Earth. Check the coordinate system of the project.')
    d = net.get_json(WATERSHEDS, dict(geometry=f'{lon:.5f},{lat:.5f}', geometryType='esriGeometryPoint', inSR=4326, spatialRel='esriSpatialRelIntersects',
                                      outFields='huc8,name', returnGeometry='false', f='json'), stop)
    if not d.get('features'):
        raise Trouble('There is no US watershed at that spot. NOAA\'s flood data covers the United States only. Elsewhere, use your own elevation raster.')
    a = {k.lower(): v for k, v in d['features'][0]['attributes'].items()}
    return a['huc8'], a['name']


def check(huc):
    huc = str(huc).strip()
    if not re.fullmatch(r'\d{8}', huc):
        raise Trouble('A watershed number (HUC8) has exactly 8 digits, for example 07070006.')
    return huc


def can_read_parquet():
    from osgeo import gdal
    return gdal.GetDriverByName('Parquet') is not None


def listing(huc, release='hand_fim_4_9_9_0', small=None, stop=lambda: False):
    """The files a flood map needs, as [(name inside the watershed folder, bytes, md5)]."""
    huc, found, more = check(huc), {}, None
    small = can_read_parquet() if small is None else small
    while True:
        ask = {'list-type': 2, 'prefix': f'{release}/{huc}/'}
        if more:
            ask['continuation-token'] = more
        x = ET.fromstring(net.get(HAND, ask, stop)); space = x.tag[:x.tag.index('}') + 1]
        for c in x.iter(space + 'Contents'):
            tag = c.findtext(space + 'ETag', '').strip('"')
            found[c.findtext(space + 'Key').split('/', 2)[2]] = int(c.findtext(space + 'Size')), '' if '-' in tag else tag
        more = x.findtext(space + 'NextContinuationToken')
        if not more:
            break
    if not any(PARTS.search(k) for k in found):
        raise Trouble(f'NOAA has no flood data for watershed {huc} in this release.')
    small = small and 'hydrotable.parquet' in found                         # one small table instead of a large one in every branch
    return [(k, *found[k]) for k in sorted(found) if PARTS.search(k) or k in EXTRA or (k == 'hydrotable.parquet' if small else TABLES.search(k))]


def missing(files, folder):
    return sum(n for k, n, _ in files if not net.have(os.path.join(folder, k), n))


def download(huc, folder, release='hand_fim_4_9_9_0', files=None, say=lambda s: None, progress=lambda f: None, stop=lambda: False):
    """Get a watershed into a folder laid out as NOAA (and FIMserv) lay it out. What is there already is kept."""
    files = files or listing(huc, release, stop=stop); total = sum(n for _, n, _ in files); left = missing(files, folder)
    if not left:
        progress(1); return folder
    net.room(folder, left); got = [0]

    def add(n):
        got[0] += n; progress(got[0] / total); say(f'Downloading the watershed: {net.size(got[0])} of {net.size(total)}')
    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(net.save, f'{HAND}{release}/{huc}/{k}', os.path.join(folder, k), n, md5, add, stop) for k, n, md5 in files]
        try:
            for j in as_completed(jobs):
                j.result()
        except BaseException:
            for j in jobs:
                j.cancel()
            raise
    return folder


def orders(folder):
    """{feature_id: stream order}, from the river lines NOAA includes."""
    from osgeo import ogr
    path = os.path.join(folder, 'nwm_subset_streams.gpkg')
    if not os.path.exists(path):
        raise Trouble('The river lines of this watershed are missing, so small streams cannot be left out. Download it again.')
    ds = ogr.Open(path); layer = ds.GetLayer(0); names = {f.GetName().lower(): f.GetName() for f in layer.schema}
    return {int(f[names['id']]): int(f[names['order_']]) for f in layer}


# Flows. National Water Model files hold every river in the country, 14 to 45 MB for one hour. Only the flow part is read, about 2 MB.

def _open(url, what):
    from osgeo import gdal
    ds = gdal.Open(f'HDF5:"/vsicurl/{url}"://{what}'); b = ds.GetRasterBand(1)
    return ds.ReadAsArray().ravel(), b.GetScale()


def _tuned():
    from osgeo import gdal
    for k, v in dict(GDAL_HTTP_CONNECTTIMEOUT='20', GDAL_HTTP_TIMEOUT='90', GDAL_HTTP_MAX_RETRY='4', GDAL_HTTP_RETRY_DELAY='2', GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR').items():
        gdal.SetThreadLocalConfigOption(k, v)


def _read(url, what):
    try:
        return _open(url, what)
    except RuntimeError as e:
        raise Trouble('The National Water Model flows could not be read. Check the internet connection and try again.') from e


def flows(urls, ids, how='highest', say=lambda s: None, progress=lambda f: None, stop=lambda: False):
    """{feature_id: m3/s} over all the hours given: the highest, average or lowest. Rivers the model doesn't have are left out."""
    ids = np.unique([i for i in ids if i > 0]); say('Reading National Water Model flows'); _tuned()
    known, _ = _read(urls[0], 'feature_id'); order = np.argsort(known, kind='stable')
    at = np.clip(np.searchsorted(known, ids, sorter=order), 0, known.size - 1); at = order[at]; ok = known[at] == ids; ids, at = ids[ok], at[ok]
    if not ids.size:
        raise Trouble('None of the rivers here are in the National Water Model.')
    best, count = np.full(ids.size, np.nan), np.zeros(ids.size)

    def one(url):
        if stop():
            raise Stopped()
        _tuned(); q, scale = _read(url, 'streamflow')
        if q.size != known.size:
            raise Trouble('The National Water Model changed its list of rivers in the middle of these hours. Choose other hours.')
        v = q[at].astype(float); v[v < 0] = np.nan                           # missing is a large negative number
        return v * (scale or 0.01)
    with ThreadPoolExecutor(4) as pool:
        for k, v in enumerate(pool.map(one, urls), 1):
            if how == 'average':
                best = np.where(np.isnan(best), v, best + np.nan_to_num(v)); count += np.isfinite(v)
            else:
                best = (np.fmax if how == 'highest' else np.fmin)(best, v)
            say(f'Reading river flows: hour {k} of {len(urls)}'); progress(k / len(urls))
    if how == 'average':
        best = best / np.maximum(count, 1)
    return {int(i): float(q) for i, q in zip(ids, best) if np.isfinite(q)}


SHORT, LONG, NOW = 'short', 'long', 'now'
KINDS = {SHORT: ('short_range', 'nwm.t{:02d}z.short_range.channel_rt.f{:03d}.conus.nc', range(1, 19)),
         LONG: ('medium_range_mem1', 'nwm.t{:02d}z.medium_range.channel_rt_1.f{:03d}.conus.nc', range(6, 241, 6)),
         NOW: ('analysis_assim', 'nwm.t{:02d}z.analysis_assim.channel_rt.tm{:02d}.conus.nc', range(0, 1))}


def lower48(huc):
    if check(huc)[:2] > '18':
        raise Trouble('National Water Model flows are set up here for the lower 48 states only. For this watershed, use a file of flows or a water level.')


def forecast(kind=SHORT, stop=lambda: False):
    """The files of the newest forecast that is complete, and when it was made (UTC)."""
    folder, name, hours = KINDS[kind]
    for back in range(3):
        day = utc() - datetime.timedelta(days=back); start = f'nwm.{day:%Y%m%d}/{folder}/'
        d = net.get_json('https://storage.googleapis.com/storage/v1/b/national-water-model/o', dict(prefix=start, maxResults=5000, fields='items(name)'), stop)
        there = {i['name'][len(start):] for i in d.get('items', ())}
        for cycle in range(23, -1, -1):
            want = [name.format(cycle, h) for h in hours]
            if there.issuperset(want):
                return [FORECAST + start + w for w in want], day.replace(hour=cycle, minute=0, second=0, microsecond=0)
    raise Trouble('There is no complete National Water Model forecast right now. Try again in an hour.')


def past(day, hour=None):
    """The files of one day (or one hour of it, UTC) from the model's run over the past."""
    if not FIRST_DAY <= day <= LAST_DAY:
        raise Trouble('Past flows go from February 1, 1979 to January 31, 2023.')
    return [f'{PAST}{day:%Y}/{day:%Y%m%d}{h:02d}00.CHRTOUT_DOMAIN1' for h in (range(24) if hour is None else [hour])]


def rare(huc, years, say=lambda s: None, stop=lambda: False):
    """{feature_id: m3/s} of the flood each river passes once in so many years on average, from NOAA's river lines.

    NOAA gives 2 to 50 years (Log-Pearson III, after Bulletin 17C). The 1, 100, 200 and 500-year floods are read off the same curve; the
    model behind it has 44 years of flows, so the largest ones are rough.
    """
    if years not in YEARS:
        raise Trouble(f'Choose {", ".join(map(str, YEARS[:-1]))} or {YEARS[-1]} years.')
    say(f'Looking up the {years}-year flood of every river'); rows = _rivers(check(huc)[:6], (years,) if years in KNOWN else KNOWN, stop)
    if years in KNOWN:
        out = {i: q[0] * CFS for i, q in rows.items() if q[0] is not None and q[0] >= 0}
    else:
        ids = list(rows); q = np.array([[np.nan if v is None else v for v in rows[i]] for i in ids], float).reshape(-1, len(KNOWN)); some = np.isfinite(q).any(1)
        flow = stats.extend(dict(zip(KNOWN, q.T)), years); out = {i: float(f) * CFS for i, f, s in zip(ids, flow, some) if s}
    if not out:
        raise Trouble('NOAA has no flood sizes for the rivers here.')
    return out


def _rivers(huc6, years, stop):
    """{feature_id: [cubic feet per second for each period]}"""
    out, at, fields = {}, 0, [f'rf_{y}_0_17c' for y in years]
    while True:
        d = net.get_json(RIVERS, dict(where=f"huc6='{huc6}'", outFields=','.join(['feature_id', *fields]), returnGeometry='false', orderByFields='feature_id', resultOffset=at, resultRecordCount=2000, f='json'), stop)
        rows = d.get('features', []); at += len(rows)
        for r in rows:
            out[int(r['attributes']['feature_id'])] = [r['attributes'].get(f) for f in fields]
        if not rows or not d.get('exceededTransferLimit'):
            return out


def write_flows(path, flows):
    """The CSV that FIMserv reads and writes."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f); w.writerow(['feature_id', 'discharge']); w.writerows((i, f'{q:.4f}') for i, q in sorted(flows.items()))
    return path
