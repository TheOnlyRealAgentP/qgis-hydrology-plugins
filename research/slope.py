"""Step 10 of the HAND study: rivers whose bed slope in NOAA's tables is the smallest value allowed (0.00001), and rivers whose flow is beyond the end of their curve."""
import numpy as np

from correlate import load, pooled

R = load(); s = np.array([x['slope'] for x in R]); now = np.array([x['stage'][1] for x in R]); best = np.array([x['best'] for x in R]); q = np.array([x['q'][1] for x in R]); top = np.array([x['st'].max() for x in R]); km = np.array([x['one'].sum() * x['cell'] for x in R]) / 1e6
for name, k in (('slope at the floor', s <= 1.05e-5), ('other slopes', s > 1.05e-5)):
    for size, j in (('large (1% flow over 500 m3/s)', q >= 500), ('small', q < 500)):
        i = k & j; print(f'{name:20} {size:32} {i.sum():4} reaches  FEMA/HAND height {np.median(best[i] / now[i]):.2f}  HAND {np.median(now[i]) * 3.281:.0f} ft, fits FEMA {np.median(best[i]) * 3.281:.0f} ft  too high: {(best[i] < now[i]).mean():.0%}  curve ends: {(now[i] >= top[i] - 0.02).sum()}')
# What slope would make NOAA's curve pass through the FEMA level? Flow goes with the root of the slope.
i = (s <= 1.05e-5) & (q >= 500) & (now < top - 0.02); m = np.array([q[j] / np.interp(best[j], R[j]['st'], R[j]['qs']) for j in np.flatnonzero(i)]); print('slope that fits FEMA on large rivers at the floor: median', '%.6f' % (1e-5 * np.median(m) ** 2), 'middle half', *('%.6f' % (1e-5 * np.percentile(m, p) ** 2) for p in (25, 75)), i.sum())
