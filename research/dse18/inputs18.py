"""Development checks of further input groups from the implementation plan.

range: range estimators, jump share and up/down variance over 60 and 240 bars.
memory: realized volatility over the last 1, 5 and 22 days of bars.
Each group is added alone to the tighter model, with the usual18 keep rule.

Usage: python inputs18.py <range|memory> <same arguments as ratio_diagnose.py>
"""
import sys

import numpy as np

import risk18 as r
import usual18 as u

WINDOWS = (60, 240)
DAYS = (1, 5, 22)


def trailing(values, index, window):
    """Mean of the last `window` values up to and including each index, and the count used."""
    total = np.r_[0.0, np.cumsum(values)]
    first = np.maximum(index + 1 - window, 0)
    count = index + 1 - first
    return (total[index + 1] - total[first]) / count, count


def level(variance):
    """Per-minute variance in bps² as log volatility over 60 minutes."""
    return np.log(np.sqrt(np.maximum(variance, 0) * 60) + r.FLOOR_BPS)


def range_group(ohlc, returns, index):
    o, h, l, c = np.log(ohlc.astype(np.float64)).T * 1.0
    previous = np.r_[c[0], c[:-1]]
    hl, co, overnight = (h - l) * 1e4, (c - o) * 1e4, (o - previous) * 1e4
    rs = 1e8 * ((h - c) * (h - o) + (l - c) * (l - o))
    ret = returns.astype(np.float64)
    pair = (np.pi / 2) * np.abs(ret) * np.abs(np.r_[0.0, ret[:-1]])
    columns = []
    for w in WINDOWS:
        mean = lambda v: trailing(v, index, w)[0]
        yang = (mean(overnight ** 2) - mean(overnight) ** 2 + 0.34 / 1.34 * (mean(co ** 2) - mean(co) ** 2)
                + (1 - 0.34 / 1.34) * mean(rs))
        square = mean(ret ** 2)
        columns += [level(mean(hl ** 2) / (4 * np.log(2))),
                    level(mean(0.5 * hl ** 2 - (2 * np.log(2) - 1) * co ** 2)),
                    level(mean(rs)), level(yang),
                    np.maximum(square - mean(pair), 0) / (square + 1e-12),
                    level(mean(np.where(ret > 0, ret, 0) ** 2)), level(mean(np.where(ret < 0, ret, 0) ** 2))]
    return np.column_stack(columns)


def memory_group(returns, index):
    square = returns.astype(np.float64) ** 2
    columns = []
    for days in DAYS:
        mean, count = trailing(square, index, 1440 * days)
        columns += [level(mean), count / (1440 * days)]
    return np.column_stack(columns)


def add(group):
    def adder(data, path):
        z = np.load(path)
        at = np.searchsorted(z["bar_t"], data["origin"])
        assert np.array_equal(z["bar_t"][at], data["origin"])
        if group == "range":
            ohlc = z["bar_ohlc"]
            assert np.all(ohlc[:, 1] >= ohlc[:, [0, 3]].max(1)) and np.all(ohlc[:, 2] <= ohlc[:, [0, 3]].min(1))
            return dict(data, new=range_group(ohlc, z["bar_return_bps"], at))
        return dict(data, new=memory_group(z["bar_return_bps"], at))
    return adder


if __name__ == "__main__":
    group = sys.argv.pop(1)
    u.compare(add({"range": "range", "memory": "memory"}[group]), f"{group} inputs")
