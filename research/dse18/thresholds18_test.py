import numpy as np

import thresholds18 as th


def test_thresholds_and_masks():
    x = np.column_stack([np.linspace(0, 1, 2000), np.tile([-1.0, 0.0, 1.0, np.nan], 500)])
    cuts = th.thresholds(x)
    mask = th.conditions(x, cuts)
    assert [c[1] for c in cuts] == ["<=", "<=", ">=", ">=", ">=", "<="]
    assert mask[:, 0].mean() == 0.1 and mask[:, 4].sum() == 500 and not mask[3, 4:].any()


def test_day_stats_treats_days_as_units():
    day = np.repeat(np.arange(4), 100)
    outcome = np.repeat([1.0, 3.0, 1.0, 3.0], 100)
    n, days, mean, t = th.day_stats(np.ones((400, 1), bool), outcome, day)
    assert n[0] == 400 and days[0] == 4 and mean[0] == 2 and np.isclose(t[0], 4)


if __name__ == "__main__":
    test_thresholds_and_masks()
    test_day_stats_treats_days_as_units()
    print("thresholds18 tests passed")
