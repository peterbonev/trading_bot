import numpy as np

import trade18 as tr


def bars(closes):
    return np.array([[c, c, c, c] for c in closes], float)


def test_stop_target_and_volatility_exit():
    up = bars([100, 100.02, 100.2, 100.3])
    assert np.isclose(tr.trade(up, 0, 1, 10, {}, "fixed")[0], 10)          # 1 ATR target
    assert np.allclose(tr.trade(up, 0, 1, 10, {1: 4}, "vol"), (2, 1))      # top fifth while ahead
    assert np.allclose(tr.trade(up, 0, 1, 10, {}, "vol"), (30, 3))         # held to the end
    assert np.allclose(tr.trade(up, 0, -1, 10, {}, "fixed"), (-20, 2))     # gap past stop fills at the open
    down = bars([100, 99.98, 99.96])
    assert np.allclose(tr.trade(down, 0, 1, 10, {1: 4}, "vol"), (-4, 2))   # behind: no profit taking


if __name__ == "__main__":
    test_stop_target_and_volatility_exit()
    print("trade18 tests passed")
