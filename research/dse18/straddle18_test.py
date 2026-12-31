"""Tests for straddle18.py."""
import numpy as np

import straddle18 as s


def bars(*rows):
    base = [[100.0] * 4] * 70
    out = np.array(base)
    for i, row in rows:
        out[i] = row
        out[i + 1:] = row[3]
    return out


def main():
    assert s.one(bars(), 1, 5, 10, 10) is None
    up = bars((1, [100.0, 100.2, 100.0, 100.2]))
    assert abs(s.one(up, 1, 5, 10, 10) - 10) < 1e-6  # entry 100.05, target 100.15005
    both = bars((1, [100.0, 100.1, 99.9, 100.0]))
    assert s.one(both, 1, 5, 10, "reference") == -5 and s.one(both, 1, 5, 10, 10) == -10
    fail = bars((1, [100.0, 100.06, 100.0, 100.06]), (2, [100.06, 100.06, 99.9, 99.9]))
    assert abs(s.one(fail, 1, 5, 10, "reference") + 5) < 1e-6
    assert s.one(up, 1, 5, 10, 10, 1.0) < 1e-6  # filled at the top of the trigger minute
    print("straddle18_test: ok")


if __name__ == "__main__":
    main()
