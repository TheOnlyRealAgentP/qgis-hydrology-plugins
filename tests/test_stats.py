"""Flood frequency against scipy."""
import sys
from pathlib import Path

import numpy as np
from scipy import stats as ref

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hydro import stats      # noqa: E402


def test_factor():
    for skew in (-2.5, -1.2, -0.4, -0.02, 0.0, 0.0005, 0.05, 0.3, 0.9, 2.0, 4.0):
        for p in (0.001, 0.02, 0.5, 0.8, 0.9, 0.96, 0.99, 0.998):
            assert abs(stats.frequency_factor(p, skew) - ref.pearson3.ppf(p, skew)) < 2e-6, (skew, p)


def test_same_as_scipy_fit():
    """With the switches set the way FIM_Return_Periods' frequency_analysis.py works, the flows are the same."""
    q = np.random.default_rng(3).lognormal(4, 0.7, 44); logs = np.log10(q)
    skew = float(np.clip(ref.skew(logs), -2, 2)); fit = stats.Fit(q, drop_low=False, unbiased=False, skew_limit=2)
    for t in stats.PERIODS:
        want = 10 ** ref.pearson3.ppf(1 - 1 / t, skew, loc=logs.mean(), scale=logs.std(ddof=1))
        assert abs(fit.flow(t) / want - 1) < 1e-6


def test_curve_through_known_floods():
    """Five floods of a Log-Pearson III curve give back the rest of it. NOAA's are rounded, and some rivers are dry in the small ones."""
    known = (2, 5, 10, 25, 50); rows = [(3, 0.3, 0.4), (2, 0.5, -1.2), (4, 0.1, 0.0), (1, 0.8, 1.9)]
    flow = lambda t, m, s, g: 10 ** ref.pearson3.ppf(1 - 1 / t, g, loc=m, scale=s)             # noqa: E731
    q = {t: np.array([round(flow(t, *r), 2) for r in rows] + [0.0, np.nan]) for t in known}; q[25][4], q[50][4] = 10, 20
    for t in (1.01, 100, 200, 500):
        got = stats.extend(q, t); want = [flow(t, *r) for r in rows]
        assert np.allclose(got[:4], want, rtol=0.02), (t, got, want)
        assert (got[:4] > q[50][:4]).all() if t > 50 else (got[:4] < q[2][:4]).all()
        assert (got[4] > 20 if t > 50 else got[4] == 0) and got[5] == 0
    assert (stats.extend(q, 1) == stats.extend(q, 1.01)).all()


def test_many_low_outliers():
    r = np.random.default_rng(3); clean = [stats.many_low(np.sort(r.normal(3, 0.3, 50))) for _ in range(40)]; assert np.mean([c > 0 for c in clean]) < 0.25      # the test is allowed to be wrong now and then
    floods = 10 ** r.normal(4, 0.25, 40); true = 10 ** (4 + 0.25 * stats.frequency_factor(1 - 1 / 100 * 60 / 40, 0)); dry = 10 ** r.normal(1.5, 0.4, 20); q = np.r_[floods, dry]      # 40 years with a flood, 20 with a trickle
    many, old = stats.Fit(q, regional_skew=0, drop_low='many'), stats.Fit(q, regional_skew=0); assert 18 <= many.years - many.used <= 24, many.years - many.used
    assert abs(np.log10(many.flow(100) / true)) < 0.15 < abs(np.log10(old.flow(100) / true)), (many.flow(100), old.flow(100), true); assert many.error(100) > many.error(10) > 0


def test_zero_years_and_limits():
    q = np.random.default_rng(5).lognormal(3, 0.5, 40)
    wet, dry = stats.Fit(q, drop_low=False), stats.Fit(np.r_[q, np.zeros(10)], drop_low=False)
    assert dry.flow(100) < wet.flow(100) and dry.flow(100 * 50 / 40) - wet.flow(100) < 1e-6
    low, high = wet.limits(100); assert low < wet.flow(100) < high
    assert stats.Fit(np.r_[q, 0.01]).used == 40                     # one tiny year is set aside


if __name__ == '__main__':
    for name, f in list(globals().items()):
        if name.startswith('test_'):
            f(); print('ok', name)
