"""Tests for ticks18.py."""
import numpy as np

import ticks18 as k


def main():
    t = np.arange(0, 4000.0)
    mid = np.full(4000, 100.0)
    mid[200:] = 100.08  # gap through a 5 bps stop
    mid[300:] = 100.40
    bid, ask = mid - .001, mid + .001
    net, slip = k.one(t, bid, ask, 200, 5, 20, 0.0)
    assert net == 20 and abs(slip - 3.1) < 1e-6  # filled at the ask after the gap
    assert k.one(t, bid, ask, 200, 50, 20, 0.0) is None
    keep = (t < 50) | (t >= 150)  # nothing recorded in the minute before the orders
    assert k.one(t[keep], bid[keep], ask[keep], 200, 5, 20, 0.0) is None
    print("ticks18_test: ok")


if __name__ == "__main__":
    main()
