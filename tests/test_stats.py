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
