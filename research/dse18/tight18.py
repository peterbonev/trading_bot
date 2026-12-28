"""The tighter volatility forecast (log_size_linear_plus_trees), frozen
2026-12-28 and tested once on real EUR/USD 2022.

Ridge on the simple features and the logs of ATR, band width, bar range and
volatility change on six frames; trees on the simple features plus the six
move-size fields correct what is left. Predicts log(volatility in bps + floor).
"""
import numpy as np

import risk18_walk as w

NAME = "log_size_linear_plus_trees"
SIZE_FIELDS = [2, 3, 51, 52, 53, 54]  # ATR, band width, range, velocity, acceleration, vol change
LOG_FIELDS = [2, 3, 51, 54]


def columns(fields):
    return [frame * 55 + i for frame in range(6) for i in fields]


def logs(data):
    """Positive size ratios on a log scale, so a linear model can follow them down."""
    x = data["ratios"][:, columns(LOG_FIELDS)].astype(np.float64)
    x = np.log(np.where(x > 0, x, np.nan) + 1e-9)
    return np.nan_to_num(x, nan=-12.0)


def forecast(train, test):
    """Fit on train only; test targets are never read."""
    y = train["y"]["volatility"]
    design = lambda d: np.column_stack([d["simple"], logs(d)])
    x = design(train)
    mean, sd = x.mean(0), x.std(0) + 1e-12
    linear = w.Ridge(alpha=100.0).fit((x - mean) / sd, y)
    inner, outer = linear.predict((x - mean) / sd), linear.predict((design(test) - mean) / sd)
    x = lambda d: np.column_stack([d["simple"], d["ratios"][:, columns(SIZE_FIELDS)]])
    return outer + w.trees(7).fit(x(train), y - inner).predict(x(test))
