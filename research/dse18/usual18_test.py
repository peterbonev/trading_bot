import numpy as np

import risk18 as r
import usual18 as u


def test_only_past_bars_are_read():
    bar_t = np.arange(1, 5 * 1440 + 1)
    returns = np.random.default_rng(1).normal(0, 1, len(bar_t))
    origin = np.array([4 * 1440 + 100])
    before = u.usual(bar_t, returns, origin)
    changed = returns.copy()
    changed[bar_t > origin[0] - 1440 + 60] = 99.0
    assert np.array_equal(before, u.usual(bar_t, changed, origin))


def test_value_and_missing_history():
    bar_t = np.arange(1, 3 * 1440 + 1)
    returns = np.full(len(bar_t), 2.0)
    out = u.usual(bar_t, returns, np.array([2 * 1440 + 100, 100]))
    assert np.allclose(out[0, :3], np.log(np.sqrt(240) + r.FLOOR_BPS))
    assert out[0, 3] == 2 / 60
    assert np.isnan(out[1, :3]).all() and out[1, 3] == 0


if __name__ == "__main__":
    test_only_past_bars_are_read()
    test_value_and_missing_history()
    print("usual18 tests passed")
