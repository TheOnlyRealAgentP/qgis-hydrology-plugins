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


def many_low(logs, draws=20000):
    """How many of the smallest peaks don't belong to the floods: the multiple Grubbs-Beck test of Bulletin 17C (Cohn and others, 2013).

    In dry country most yearly peaks are a trickle. They bend the curve so far that a rare flood comes out many times too large. logs: sorted.
    The odds come from random normal samples, the same ones every time, instead of the paper's integrals.
    """
    n = len(logs); half = n // 2; rng = np.random.default_rng(17); low = np.zeros(half)

    def tested(x):                                                                     # each peak against the mean and spread of all larger ones
        k = np.arange(n - 1, -1, -1); s = np.cumsum(x[..., ::-1], -1)[..., ::-1] - x; ss = np.cumsum((x ** 2)[..., ::-1], -1)[..., ::-1] - x ** 2
        s, ss, k = s[..., :half], ss[..., :half], k[:half]
        return (x[..., :half] - s / k) / np.sqrt(np.maximum((ss - s * s / k) / (k - 1), 1e-12))
    mine = tested(np.asarray(logs, float) - np.mean(logs))
    for _ in range(4): low += (tested(np.sort(rng.standard_normal((draws // 4, n)), 1)) <= mine).sum(0)
    p = low / draws; out = np.flatnonzero(p < 0.005); outward = out[-1] + 1 if len(out) else 0; inward = int(np.argmin(np.append(p < 0.10, False)))
    return int(max(outward, inward))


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
        # drop_low='many' uses the multiple test, for rivers that hardly flow in many years
        q = np.asarray(peaks, float)
        q = q[np.isfinite(q)]
        self.years, q = len(q), np.sort(q[q > 0])
        if len(q) < 10:
            raise ValueError(f'{len(q)} yearly peaks above zero. At least 10 are needed.')
        self.low = 0.0
        if drop_low == 'many':
            k = many_low(np.log10(q)); k = min(k, len(q) - 10)
            if k > 0: self.low, q = float(q[k]), q[k:]
        elif drop_low:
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

    def error(self, period):
        """The variance of the logarithm of a flow, from the length and spread of the record and the doubt in its skew."""
        p = self._p(period)
        if p is None: return math.inf
        k, z, own = frequency_factor(p, self.skew), _normal.inv_cdf(p), skew_error(self.station_skew, self.used)
        return self.std ** 2 * ((1 + k * k / 2) / self.used + ((z * z - 1) / 6) ** 2 * own * 0.302 / (own + 0.302))

    def plotting(self):
        """Each peak with the return period its rank suggests (Weibull)."""
        n = len(self.peaks)
        rank = np.arange(n, 0, -1)
        return (self.years + 1) / rank, self.peaks


def extend(known, period):
    """The flow with another return period on the curve through flows that are known for some, one row per river.

    known: {period: array of flows}, at least three periods. A Log-Pearson III curve has three unknowns, so five flows that come from one give
    it back: NOAA's 2 to 50-year flows do, within 0.1% for the typical river. The answer is tied to the nearest known flow, so it never falls
    out of line with it. A river that is dry in the smaller floods gets a straight line on probability paper through its two largest.
    A period of 1 year means 1.01: the flow that 99 years in 100 exceed. No flow is exceeded in every year for certain.
    """
    at = sorted(known); q = np.array([np.asarray(known[t], float) for t in at]).T; period = 1.01 if period == 1 else period
    near = 0 if period < at[0] else len(at) - 1
    if at[0] <= period <= at[-1]:
        raise ValueError('That period is between the known ones.')
    out = np.where(np.isfinite(q[:, near]), q[:, near], 0.0) if near else np.zeros(len(q)); full = np.isfinite(q).all(1) & (q > 0).all(1)
    if full.any():
        y = np.log10(q[full]).T; best = np.full(y.shape[1], np.inf); step = np.zeros(y.shape[1])
        for skew in np.linspace(-3, 3, 241):
            k = np.array([frequency_factor(1 - 1 / t, skew) for t in at]); a = np.c_[np.ones(len(at)), k]; c = np.linalg.lstsq(a, y, rcond=None)[0]
            miss = np.abs(a @ c - y).max(0); better = (miss < best) & (c[1] >= 0)
            best[better] = miss[better]; step[better] = (c[1] * (frequency_factor(1 - 1 / period, skew) - k[near]))[better]
        out[full] = 10 ** (y[near] + step)
    if near:
        a, b = q[:, -2], q[:, -1]; part = ~full & np.isfinite(a) & np.isfinite(b) & (a > 0) & (b >= a); z = [_normal.inv_cdf(1 - 1 / t) for t in (at[-2], at[-1], period)]
        out[part] = 10 ** (np.log10(b[part]) + (np.log10(b[part]) - np.log10(a[part])) / (z[1] - z[0]) * (z[2] - z[1]))
    return out
