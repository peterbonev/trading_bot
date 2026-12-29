import numpy as np

import inputs18 as n


def bars(length):
    rng = np.random.default_rng(2)
    close = 1.1 * np.exp(np.cumsum(rng.normal(0, 1e-4, length)))
    open_ = np.r_[1.1, close[:-1]]
    ohlc = np.column_stack([open_, np.maximum(open_, close) * 1.0001, np.minimum(open_, close) * 0.9999, close])
    return ohlc, np.r_[0.0, 1e4 * np.diff(np.log(close))]


def test_only_past_bars_are_read():
    ohlc, ret = bars(3000)
    index = np.array([50, 2000])
    later_ohlc, later_ret = ohlc.copy(), ret.copy()
    later_ohlc[2001:], later_ret[2001:] = 2.0, 50.0
    assert np.array_equal(n.range_group(ohlc, ret, index), n.range_group(later_ohlc, later_ret, index))
    assert np.array_equal(n.memory_group(ret, index), n.memory_group(later_ret, index))


def test_short_history_is_marked():
    out = n.memory_group(bars(3000)[1], np.array([719]))
    assert out[0, 1] == 0.5


if __name__ == "__main__":
    test_only_past_bars_are_read()
    test_short_history_is_marked()
    print("inputs18 tests passed")
