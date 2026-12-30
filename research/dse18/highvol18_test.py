import numpy as np

import highvol18 as hv


def test_average_and_score():
    average = hv.average_volatility(np.full(3000, 2.0), np.array([2999, 100]))
    assert np.isclose(average[0], np.sqrt(240)) and np.isnan(average[1])
    out = hv.score(np.array([True, True, False, False]), np.array([True, False, True, False]))
    assert out == {"called_share": 0.5, "right_when_called": 0.5, "high_hours_caught": 0.5}


if __name__ == "__main__":
    test_average_and_score()
    print("highvol18 tests passed")
