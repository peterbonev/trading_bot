"""Causality contracts for risk18: features see the past, targets the future.

Usage: python risk18_test.py <ratios18_extract>
"""
import sys

import numpy as np

import risk18 as r
from build_corpus18r import sessions


def main():
    rng = np.random.default_rng(18)
    opens = sessions("fx", 29_000_000, 29_000_000 + 30 * 1440)
    t = np.concatenate([np.arange(a + 1, b + 1) for a, b in opens])
    close = np.exp(np.cumsum(rng.normal(0, 1e-4, len(t))))
    open_ = np.r_[close[0], close[:-1]]
    bars = np.column_stack([open_, np.maximum(open_, close) * 1.00005, np.minimum(open_, close) * .99995, close])
    full = {"bar_t": t, "bar_ohlc": bars}
    origin, x = r.ratios(sys.argv[1], full, "EURUSD")
    assert len(origin) and x.shape[1] == 6 * 55
    cut = len(t) // 4 * 3
    early, y = r.ratios(sys.argv[1], {"bar_t": t[:cut], "bar_ohlc": bars[:cut]}, "EURUSD")
    assert len(early) and np.array_equal(early, origin[:len(early)])
    assert np.array_equal(y, x[:len(early)], equal_nan=True)

    returns = rng.normal(0, 1, 4000)
    index, at = np.array([2000]), np.array([29_000_000])
    changed = returns.copy()
    changed[2001:] += 5
    assert np.array_equal(r.simple_features(returns, index, at), r.simple_features(changed, index, at))
    changed = returns.copy()
    changed[:1800] += 5
    for name in r.TARGETS:
        assert r.targets(returns, index)[name] == r.targets(changed, index)[name]
    print("PASS risk18")


if __name__ == "__main__":
    main()
