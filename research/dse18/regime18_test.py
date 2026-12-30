import numpy as np

import regime18 as g


def test_target_follows_the_regime():
    close = np.r_[100.0, np.full(300, 100.12), np.full(300, 100.25)]
    rows = {"ohlc": np.column_stack([close] * 4), "at": np.array([0, 0]), "day": np.array([1, 1])}
    side = np.ones(2, int)
    mid = g.run(rows, side, np.array([True, False]), np.array([False, False]), (10, 20), 1.0)
    assert np.allclose(mid, [[10, 1, 0]])
    high = g.run(rows, side, np.array([False, False]), np.array([True, False]), (10, 20), 1.0)
    assert np.allclose(high, [[12, 1, 1]])  # 12 bps does not reach the 20 target in 240 bars


if __name__ == "__main__":
    test_target_follows_the_regime()
    print("regime18 tests passed")
