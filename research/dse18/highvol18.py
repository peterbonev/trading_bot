"""Owner requirement (2026-12-30): predict volatility 50% or more above average.

An hour is "high" when its realized volatility is at least 1.5 times the mean
hourly volatility of the previous 20 days of bars. A model calls it high when
its forecast passes the same line. Reports how many calls are right, how many
high hours are caught, and how often price then moves over 10 and 15 bps.

Usage: python highvol18.py <screen18.py data flags without 2022>
"""
import argparse
import json

import numpy as np
import pandas as pd

import horizons18 as h
import oracle18 as o
import risk18 as r
import risk18_walk as w
import shadow18 as s
import tight18 as t

RATIO, DAYS = 1.5, 20


def average_volatility(returns, at):
    """Mean volatility (bps) of the 60-bar windows ending in the previous 20 days of bars."""
    hour = np.sqrt(pd.Series(returns.astype(np.float64) ** 2).rolling(60).sum())
    return hour.rolling(DAYS * 1440, min_periods=1440).mean().to_numpy()[at]


def score(called, high):
    return {"called_share": round(float(called.mean()), 3),
            "right_when_called": round(float(high[called].mean()), 3) if called.any() else None,
            "high_hours_caught": round(float(called[high].mean()), 3)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("ratios-bin", "vol-bin", "b2025", "b2026", "y2023", "y2024", "filled2023", "filled2024"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()
    none = np.array([], np.int64)
    d = {}
    for key, path, name, filled in (("b25", a.b2025, "EURUSDT", none), ("b26", a.b2026, "EURUSDT", none),
                                    ("r23", a.y2023, "EURUSD", h.filled_minutes(a.filled2023)),
                                    ("r24", a.y2024, "EURUSD", h.filled_minutes(a.filled2024))):
        z = np.load(path)
        data = s.table(a, path, name)
        if key == "b26":
            keep = w.month_of(data["day"]) != 2
            data = {k: ({n: q[keep] for n, q in x.items()} if k == "y" else x[keep]) for k, x in data.items()}
        bars = {k: z[k] for k in ("bar_t", "bar_return_bps", "bar_ohlc")}
        d[key] = h.at_horizon((data, bars, filled), 60), bars
    fit = d["b25"][0]
    simple = w.trees(15).fit(fit["simple"], fit["y"]["volatility"])
    report = {}
    for key in ("r23", "r24", "b26"):
        rows, bars = d[key]
        at = np.searchsorted(bars["bar_t"], rows["origin"])
        average = average_volatility(bars["bar_return_bps"], at)
        ok = np.isfinite(average)
        line = np.log(RATIO * average[ok] + r.FLOOR_BPS)
        high = rows["y"]["volatility"][ok] >= line
        forecasts = {"current": t.forecast(fit, rows)[ok], "simple": simple.predict(rows["simple"])[ok]}
        move = o.excursion(bars["bar_t"], bars["bar_ohlc"], rows["origin"][ok], 60)
        entry = {"hours_scored": int(ok.sum()), "high_share": round(float(high.mean()), 3),
                 **{k: score(f >= line, high) for k, f in forecasts.items()}}
        called = forecasts["current"] >= line
        entry["move_over"] = {str(m): {"all": round(float((move >= m).mean()), 3),
                                       "when_called": round(float((move[called] >= m).mean()), 3)} for m in (10, 15)}
        report[key] = entry
    print(json.dumps(report))


if __name__ == "__main__":
    main()
