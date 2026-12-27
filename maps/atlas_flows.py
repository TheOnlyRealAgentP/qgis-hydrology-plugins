"""The flows of the atlas: NOAA's flood statistics for every river, scaled to the USGS gauges where there are some.

NOAA's numbers come from a model that knows no reservoirs' rules and misses many flash floods. A gauge with a long record is better, so each
gauged river takes the flood sizes of its gauge (Log-Pearson III through the yearly peaks, station skew weighted with a regional skew of zero,
low outliers taken out), weighted with NOAA's by how sure each is. NOAA's flows then say how they change along the river. Needs the internet, not QGIS.
"""
import datetime
import json
import math
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent)); D = Path(os.environ['ATLAS']) / 'data'; (D / 'web').mkdir(parents=True, exist_ok=True)
from hydro import net, stats                                                          # noqa: E402
from plugins.hand_modeler import noaa                                                 # noqa: E402

YEARS = (1, 2, 5, 10, 25, 50, 100, 200, 500)
MODEL = 0.30 ** 2                                                                     # variance of log10 of a model flow: spread() below gave 0.31 for the 100-year flood at 33 gauges


def get(name, url):
    f = D / 'web' / name
    if not f.exists():
        for turn in range(4):
            try:
                t = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'map-build-script/1.0'}), timeout=60).read(); break
            except urllib.error.HTTPError as e:
                if e.code in (400, 404): t = b''; break
            except OSError:
                pass
        else:
            raise SystemExit(f'no answer: {url}')
        f.write_bytes(t)
    return f.read_text(errors='replace')


def rdb(text):
    rows = [line.split('\t') for line in text.splitlines() if line and line[0] != '#']
    return [dict(zip(rows[0], r)) for r in rows[2:]] if rows else []


def rivers(huc6):
    """{feature_id: (name, [2, 5, 10, 25 and 50-year flow in cubic feet per second])}"""
    f = D / f'rivers-{huc6}.json'
    if not f.exists():
        out, at = {}, 0; fields = [f'rf_{y}_0_17c' for y in noaa.KNOWN]
        while True:
            d = net.get_json(noaa.RIVERS, dict(where=f"huc6='{huc6}'", outFields=','.join(['feature_id', 'name', *fields]), returnGeometry='false', orderByFields='feature_id', resultOffset=at, resultRecordCount=2000, f='json')); rows = d.get('features', []); at += len(rows)
            for r in rows: out[int(r['attributes']['feature_id'])] = (r['attributes']['name'], [r['attributes'][k] for k in fields])
            if not rows or not d.get('exceededTransferLimit'): break
        f.write_text(json.dumps(out))
    return {int(k): v for k, v in json.loads(f.read_text()).items()}


def gauge(site):
    """One gauge: where it is, on which river of the model, and its floods."""
    n = site['site_no']; peaks = {}; recent = False; vague = 0
    for r in rdb(get(f'peak-{n}.rdb', f'https://nwis.waterdata.usgs.gov/nwis/peak?site_no={n}&agency_cd=USGS&format=rdb')):
        code = set((r.get('peak_cd') or '').replace(' ', '').split(','))
        if code & {'4', '8'}: vague += 1; continue                                    # the true flow was smaller, or larger
        if not r.get('peak_va') or code & {'3', '7', 'O'}: continue                   # dam breaks, and floods noted only because they were large
        y, m = int(r['peak_dt'][:4]), int(r['peak_dt'][5:7] or 0); w = y + (m >= 10); peaks[w] = max(float(r['peak_va']), peaks.get(w, 0)); recent |= bool(code & {'5', '6', 'C'})
    if recent: peaks = {y: q for y, q in peaks.items() if y >= 1979}                  # dams or cities changed the river: only the time since counts
    if vague > len(peaks) / 20 or len(peaks) < 15 or max(peaks) < 1995 or sum(q > 0 for q in peaks.values()) < 12: return None
    where = get(f'nldi-{n}.json', f'https://api.water.usgs.gov/nldi/linked-data/nwissite/USGS-{n}?f=json')
    if not where: return None
    try: often, rare = (stats.Fit(list(peaks.values()), regional_skew=0.0, drop_low=d) for d in (True, 'many'))
    except ValueError: return None
    q = [often.flow(1.01 if t == 1 else t) if t <= 2 else rare.flow(t) for t in YEARS]      # years with hardly any flow say something about small floods, but not about rare ones
    return dict(no=n, name=site['station_nm'], id=int(json.loads(where)['features'][0]['properties']['comid'] or 0), years=len(peaks), first=min(peaks), last=max(peaks), low=rare.years - rare.used, top=max(peaks.values()), var=[often.error(1.01 if t == 1 else t) if t <= 2 else rare.error(t) for t in YEARS], q=[float(v) for v in np.maximum.accumulate(q)])


def plain(name):
    """A name to compare rivers by; empty for the many streams that are all called "Unnamed Stream"."""
    n = re.sub(r'[^a-z ]', '', (name or '').lower()).strip()
    return '' if n.startswith('unnamed') else n


def weighted(g, m):
    """log10 of what to multiply the model's flows with: the gauge counts the more, the surer it is (Bulletin 17C, weighting of independent estimates)."""
    with np.errstate(divide='ignore', invalid='ignore'): r = np.where((m > 0) & (np.array(g['q']) > 0), np.log10(np.array(g['q']) / m), np.nan)
    return r * MODEL / (MODEL + np.array(g['var']))


def spread(pairs):
    """The model's own error, in log10: how far it is from the gauges, less what the gauges are unsure of. pairs: (log ratio, variance of the gauge)"""
    r, v = np.array(pairs).T; return math.sqrt(max(np.median((r - np.median(r)) ** 2) / 0.455 - np.median(v), 0)), 10 ** np.median(r)


def flows(place, hucs, lon, lat, say=print, km=0):
    """{feature_id: flows in m3/s for YEARS}, and what was scaled to which gauge."""
    river = {}
    for h in {h[:6] for h in hucs}: river |= rivers(h)
    ids = list(river); q = np.array([[np.nan if v is None else v for v in river[i][1]] for i in ids], float); known = dict(zip(noaa.KNOWN, q.T))
    full = np.array([known[t] if t in known else stats.extend(known, t) for t in YEARS]).T; row = {i: k for k, i in enumerate(ids)}
    e, n = max(.3, (km * .6 + 10) / 111 / math.cos(math.radians(lat))), max(.25, (km * .6 + 10) / 111); box = f'{lon - e:.4f},{lat - n:.4f},{lon + e:.4f},{lat + n:.4f}'
    sites = rdb(get(f'sites-{place}.rdb', f'https://waterservices.usgs.gov/nwis/site/?format=rdb&bBox={box}&hasDataTypeCd=pk&siteType=ST'))
    with ThreadPoolExecutor(3) as ex: found = [g for g in ex.map(gauge, sites) if g and g['id'] in row]
    use = {}
    for g in found:
        name = plain(river[g['id']][0]); m = full[row[g['id']]]
        if name and m[5] > 0: use.setdefault(name, []).append((g, m))
    out, told = full.copy(), {}
    for i, k in row.items():
        many = use.get(plain(river[i][0]))
        if not many or not full[k][5] > 0: continue
        far = [abs(math.log(full[k][5] / m[5])) for _, m in many]; j = int(np.argmin(far)); g, m = many[j]
        if far[j] > math.log(3): continue                                              # the same name, but another size of river
        f = 10 ** weighted(g, m)
        f = np.where(np.isfinite(f), f, np.nanmedian(f)); out[k] = np.maximum.accumulate(full[k] * f); told[g['no']] = dict(g, river=river[i][0], model=[round(float(v)) for v in m], q=[round(v) for v in g['q']], used=[round(float(v)) for v in m * f])
    say(place, len(ids), 'rivers,', len(sites), 'gauges,', len(told), 'used')
    for g in told.values(): say(f"   {g['no']} {g['name'][:42]:42} {g['years']:3} years, 2/10/100-year gauge {g['q'][1]:>8,} {g['q'][3]:>8,} {g['q'][6]:>8,}   model {g['model'][1]:>8,} {g['model'][3]:>8,} {g['model'][6]:>8,}   used {g['used'][1]:>8,} {g['used'][3]:>8,} {g['used'][6]:>8,}")
    (D / f'gauges-{place}.json').write_text(json.dumps(list(told.values()))); return {i: [float(v) * noaa.CFS for v in out[k]] for i, k in row.items() if np.isfinite(out[k]).all()}


if __name__ == '__main__':
    import types; sys.modules['osgeo'] = types.ModuleType('osgeo'); sys.modules['osgeo'].osr = None
    from maps.atlas_places import PLACES
    for k in sys.argv[1:] or PLACES:
        p = PLACES[k]; f = D / f'flows-{k}.json'; new = json.dumps(flows(k, p.hucs, p.lon, p.lat, km=p.km))
        if not f.exists() or f.read_text() != new: f.write_text(new)                  # its date tells atlas_floods.py what to do again
