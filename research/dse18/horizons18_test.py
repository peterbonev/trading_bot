import numpy as np

import horizons18 as h
import risk18 as r


def test_labels_skip_gaps_and_filled_minutes():
    bar_t = np.r_[np.arange(1, 101), np.arange(201, 301)]
    returns = np.full(len(bar_t), 3.0)
    origin = np.array([10, 98, 250, 299])
    y, usable = h.labels(bar_t, returns, origin, 5, np.array([253]))
    assert usable.tolist() == [True, False, False, False]
    assert np.isclose(y[0], np.log(np.sqrt(45) + r.FLOOR_BPS * np.sqrt(5 / 60)))


if __name__ == "__main__":
    test_labels_skip_gaps_and_filled_minutes()
    print("horizons18 tests passed")
