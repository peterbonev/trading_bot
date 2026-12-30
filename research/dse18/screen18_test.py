import numpy as np

import screen18 as c


def test_signals_use_only_completed_bars():
    bar_t = np.arange(1, 2001)
    close = 100 + np.cumsum(np.random.default_rng(5).normal(0, .01, 2000))
    ohlc = np.column_stack([close, close + .01, close - .01, close])
    origin = np.array([1502])
    before = c.signals(bar_t, ohlc, origin, 15)
    later = ohlc.copy()
    later[bar_t > 1500] = 500.0  # the bar ending at 1515 is not complete at 1502
    after = c.signals(bar_t, later, origin, 15)
    assert all(np.array_equal(before[k], after[k]) for k in before)


def test_one_position_at_a_time():
    close = np.linspace(100, 101, 50)
    at = np.arange(0, 40, 5)
    trades = c.run(close, at, np.ones(8, int), np.ones(8, bool), np.zeros(8), 10)
    assert len(trades) == 4 and np.all(trades[:, 0] > 0)


if __name__ == "__main__":
    test_signals_use_only_completed_bars()
    test_one_position_at_a_time()
    print("screen18 tests passed")
