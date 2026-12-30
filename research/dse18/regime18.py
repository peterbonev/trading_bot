"""Profit target set by the volatility regime (shadow only, no order authority).

Owner rule: in high-volatility hours chase 20+ bps, in mid volatility 10-15.
High: the model forecasts 1.5 times the 20-day average or more. Mid: middle or
fourth fifth and not high. Otherwise no entry. Entries follow the H1/H4 trend
(combo18). Mid target 10 or 15, high target 20 or 30, stop 0.5, 1 or 2 times the
target, 240 bars at most, one position at a time: 36 variants fixed before the
run. A variant counts only if it makes money after cost in all four years.

Usage: same flags as combo18.py
"""
import itertools
import json

import numpy as np

import combo18 as m

MID, HIGH = (10, 15), (20, 30)
STOPS = (0.5, 1.0, 2.0)
MAX_BARS = 240


def run(rows, side, mid, high, targets, stop_ratio):
    """(gross bps, day, is_high) per trade; `targets` is (mid, high) in bps."""
    out, free = [], -1
    for k in np.flatnonzero((side != 0) & (mid | high)):
        i = rows["at"][k]
        if i < free or i + MAX_BARS >= len(rows["ohlc"]):
            continue
        target = targets[1] if high[k] else targets[0]
        gross, held = m.bracket(rows["ohlc"], i, side[k], target, MAX_BARS, stop_ratio * target)
        out.append((gross, rows["day"][k], float(high[k])))
        free = i + held
    return np.array(out).reshape(-1, 3)


def main():
    data = m.prepare(__doc__.splitlines()[0])
    report = []
    for entry, low_target, high_target, stop in itertools.product(m.ENTRIES, MID, HIGH, STOPS):
        years = {}
        for key, (rows, entries, gates, _) in data.items():
            high = gates["called_high"]
            q = run(rows, entries[entry], gates["middle_fourth"] & ~high, high, (low_target, high_target), stop)
            years[key] = {"all": m.summary(q), "mid": m.summary(q[q[:, 2] == 0]), "high": m.summary(q[q[:, 2] == 1])}
        report.append({"entry": entry, "targets": [low_target, high_target], "stop_ratio": stop, "years": years})
    print(json.dumps(report))


if __name__ == "__main__":
    main()
