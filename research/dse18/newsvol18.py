"""Does the release schedule improve the volatility forecast? (shadow only)

Only what is published in advance is used: when a high-impact release is due,
its currency and name; never its actual value. Added inputs per origin: USD,
EUR and major (rate decision, CPI, non-farm payrolls, FOMC, ECB press
conference) releases due in the next hour, the count due, minutes to the next
and since the last. Same rule as usual18: keep only if the 95% range of the
error cut is above zero on all pairs. The calendar ends in January 2026, so the
Binance 2026 pair is scored on January only and is not part of the rule. The
high-volatility score (highvol18) is reported with and without the inputs.

Usage: python newsvol18.py --news CSV <highvol18.py flags>
"""
import argparse
import json
import re

import numpy as np
import pandas as pd

import highvol18 as hv
import horizons18 as h
import oracle18 as o
import risk18 as r
import risk18_walk as w
import shadow18 as s
import tight18 as t
import usual18 as u

MAJOR = re.compile(r"Federal Funds Rate|Main Refinancing Rate|CPI|Non-Farm Employment Change|FOMC|ECB Press")


def schedule(calendar):
    """Sorted epoch minutes of releases, per group."""
    minute = (pd.to_datetime(calendar["utc"]).values.astype("datetime64[m]")).astype(np.int64)
    groups = {"usd": calendar["Currency"] == "USD", "eur": calendar["Currency"] == "EUR",
              "major": calendar["Event"].str.contains(MAJOR), "all": calendar["Currency"] != ""}
    return {k: np.sort(minute[m.to_numpy()]) for k, m in groups.items()}


def inputs(times, origin):
    """A release in minute m moves the bar that closes at m + 1, so the hour holds [origin, origin + 60)."""
    count = lambda x: np.searchsorted(x, origin + 60) - np.searchsorted(x, origin)
    every = times["all"]
    nxt = np.searchsorted(every, origin)
    ahead = np.where(nxt < len(every), every[np.minimum(nxt, len(every) - 1)] - origin, 10 ** 6)
    behind = np.where(nxt > 0, origin - every[np.maximum(nxt - 1, 0)], 10 ** 6)
    return np.column_stack([count(times["usd"]) > 0, count(times["eur"]) > 0, count(times["major"]) > 0,
                            count(every), np.log1p(np.minimum(ahead, 10 ** 4)),
                            np.log1p(np.minimum(behind, 10 ** 4))]).astype(float)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("news", "ratios-bin", "vol-bin", "b2025", "b2026", "y2023", "y2024", "filled2023", "filled2024"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()
    times = schedule(pd.read_csv(a.news, dtype=str, keep_default_na=False))
    none = np.array([], np.int64)
    d, bars = {}, {}
    for key, path, name, filled in (("b25", a.b2025, "EURUSDT", none), ("b26", a.b2026, "EURUSDT", none),
                                    ("r23", a.y2023, "EURUSD", h.filled_minutes(a.filled2023)),
                                    ("r24", a.y2024, "EURUSD", h.filled_minutes(a.filled2024))):
        z = np.load(path)
        data = s.table(a, path, name)
        if key == "b26":
            keep = w.month_of(data["day"]) == 1
            data = {k: ({n: q[keep] for n, q in x.items()} if k == "y" else x[keep]) for k, x in data.items()}
        bars[key] = {k: z[k] for k in ("bar_t", "bar_return_bps", "bar_ohlc")}
        data = h.at_horizon((data, bars[key], filled), 60)
        d[key] = dict(data, new=inputs(times, data["origin"]))
    report = {"error": {}, "high": {}}
    for train, test in (("b25", "r23"), ("b25", "r24"), ("r23", "r24"), ("b25", "b26")):
        truth = d[test]["y"]["volatility"]
        old, new = t.forecast(d[train], d[test]), u.forecast(d[train], d[test])
        base, with_input = (old - truth) ** 2, (new - truth) ** 2
        low, high = r.day_bootstrap(base - with_input, d[test]["day"])
        report["error"][f"{train}_to_{test}"] = {
            "r2_current": round(float(1 - base.mean() / truth.var()), 4),
            "r2_with_news": round(float(1 - with_input.mean() / truth.var()), 4),
            "error_cut_pct": [round(float(100 * v / base.mean()), 2) for v in (np.mean(base - with_input), low, high)]}
        if train != "b25":
            continue
        at = np.searchsorted(bars[test]["bar_t"], d[test]["origin"])
        average = hv.average_volatility(bars[test]["bar_return_bps"], at)
        ok = np.isfinite(average)
        line = np.log(hv.RATIO * average[ok] + r.FLOOR_BPS)
        is_high = truth[ok] >= line
        move = o.excursion(bars[test]["bar_t"], bars[test]["bar_ohlc"], d[test]["origin"][ok], 60)
        report["high"][test] = {}
        for key, f in (("current", old[ok]), ("with_news", new[ok])):
            called = f >= line
            report["high"][test][key] = {**hv.score(called, is_high),
                                         **{f"moved_{m}": round(float((move[called] >= m).mean()), 3) for m in (10, 15, 20)}}
    report["keep"] = bool(all(report["error"][k]["error_cut_pct"][1] > 0 for k in ("b25_to_r23", "b25_to_r24", "r23_to_r24")))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
