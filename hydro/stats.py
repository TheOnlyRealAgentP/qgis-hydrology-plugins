"""Flood frequency: Log-Pearson Type III by the method of moments, after USGS Bulletin 17B and 17C.

Written without scipy, which phones and tablets don't have. tests/test_stats.py checks it against scipy.
"""
import math
from statistics import NormalDist

import numpy as np

PERIODS = (2, 5, 10, 25, 50, 100, 200, 500)
_normal = NormalDist()


def _gamma_cdf(a, x):
    """The regularized lower incomplete gamma function."""
    if x <= 0:
        return 0.0
    front = math.exp(a * math.log(x) - x - math.lgamma(a))
    if x < a + 1:
        term = total = 1 / a
        n = a
        while abs(term) > abs(total) * 1e-15:
            n += 1; term *= x / n; total += term
        return front * total
    b = x + 1 - a; c = 1e300; d = 1 / b; h = d              # Lentz's continued fraction for the upper part
    for i in range(1, 100000):
        an = -i * (i - a); b += 2
        d = 1 / ((an * d + b) or 1e-300); c = (b + an / c) or 1e-300
        h *= d * c
        if abs(d * c - 1) < 1e-15:
            break
    return 1 - front * h


def frequency_factor(p, skew):
    """How many standard deviations above the mean the flow with non-exceedance probability p lies (K)."""
    z = _normal.inv_cdf(p)
    if abs(skew) < 1e-3:
        return z + (z * z - 1) * skew / 6
    a, q = 4 / skew ** 2, p if skew > 0 else 1 - p
    x = a * max(1 - 1 / (9 * a) + _normal.inv_cdf(q) / (3 * math.sqrt(a)), 1e-4) ** 3      # Wilson and Hilferty
    low, high = 0.0, max(x * 4, a + 40 * math.sqrt(a) + 40)
    for _ in range(200):
        f = _gamma_cdf(a, x) - q
        low, high = (x, high) if f < 0 else (low, x)
        slope = math.exp((a - 1) * math.log(x) - x - math.lgamma(a)) if x > 0 else 0
        new = x - f / slope if slope else (low + high) / 2
        new = new if low < new < high else (low + high) / 2
        if abs(new - x) <= 1e-13 * max(x, 1e-300):
            break
        x = new
    k = (x - a) / math.sqrt(a)
    return k if skew > 0 else -k


def station_skew(logs, unbiased=True):
    n, d = len(logs), logs - logs.mean()
    if n < 3 or not d.any():
        return 0.0
    g = (d ** 3).mean() / (d ** 2).mean() ** 1.5
    return g * math.sqrt(n * (n - 1)) / (n - 2) if unbiased else g


def low_outlier(logs):
    """Grubbs-Beck: a peak below this one is too small to belong with the rest (10% level)."""
    n = len(logs)
    k = -0.9043 + 3.345 * math.sqrt(math.log10(n)) - 0.4046 * math.log10(n)
    return logs.mean() - k * logs.std(ddof=1)


def skew_error(skew, n):
    """The mean square error of a station skew (Bulletin 17B, equation 6)."""
    g = abs(skew)
    a = -0.33 + 0.08 * g if g <= 0.9 else -0.52 + 0.30 * g
    b = 0.94 - 0.26 * g if g <= 1.5 else 0.55
    return 10 ** (a - b * math.log10(n / 10))


class Fit:
    """A Log-Pearson III curve through yearly peak flows.

    Years without flow, and low outliers if asked, are set aside and the odds corrected for them.
    """

    def __init__(self, peaks, regional_skew=None, regional_error=0.302, drop_low=True, unbiased=True, skew_limit=None):
        q = np.asarray(peaks, float)
        q = q[np.isfinite(q)]
        self.years, q = len(q), np.sort(q[q > 0])
        if len(q) < 10:
            raise ValueError(f'{len(q)} yearly peaks above zero. At least 10 are needed.')
        self.low = 0.0
        if drop_low:
            limit = 10 ** low_outlier(np.log10(q))
            if (q >= limit).sum() >= 10 and q[0] < limit:
                self.low, q = limit, q[q >= limit]
        logs = np.log10(q)
        self.used, self.mean, self.std = len(q), float(logs.mean()), float(logs.std(ddof=1))
        self.station_skew = self.skew = station_skew(logs, unbiased)
        if regional_skew is not None:
            own = skew_error(self.station_skew, len(q))
            self.skew = (regional_error * self.station_skew + own * regional_skew) / (regional_error + own)
        if skew_limit:
            self.skew = min(max(self.skew, -skew_limit), skew_limit)
        self.peaks = q

    def _p(self, period):
        chance = self.years / period / self.used                # of the years that were kept
        return 1 - chance if chance < 1 else None

    def flow(self, period):
        p = self._p(period)
        return 0.0 if p is None else 10 ** (self.mean + frequency_factor(p, self.skew) * self.std)

    def limits(self, period, sure=0.90):
        """The range the true flow is in with this confidence (Bulletin 17B, appendix 9)."""
        p = self._p(period)
        if p is None:
            return 0.0, 0.0
        z, n, k = _normal.inv_cdf((1 + sure) / 2), self.used, frequency_factor(p, self.skew)
        a, b = 1 - z * z / (2 * (n - 1)), k * k - z * z / n
        root = math.sqrt(max(k * k - a * b, 0))
        return tuple(10 ** (self.mean + self.std * (k + s * root) / a) for s in (-1, 1))

    def plotting(self):
        """Each peak with the return period its rank suggests (Weibull)."""
        n = len(self.peaks)
        rank = np.arange(n, 0, -1)
        return (self.years + 1) / rank, self.peaks
