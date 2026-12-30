import numpy as np

import combo18 as m


def test_bracket_checks_the_stop_first():
    ohlc = np.array([[100] * 4, [100, 100.2, 99.8, 100], [100, 100.2, 100, 100]], float)
    assert np.allclose(m.bracket(ohlc, 0, 1, 10, 60), (-10, 1))
    assert np.allclose(m.bracket(ohlc, 1, 1, 10, 60), (10, 1))
    assert np.allclose(m.bracket(ohlc, 0, -1, 10, 60), (-10, 1))
    assert np.allclose(m.bracket(ohlc, 0, 1, 10, 60, stop_bps=30), (10, 1))  # wider stop survives the dip


if __name__ == "__main__":
    test_bracket_checks_the_stop_first()
    print("combo18 tests passed")
