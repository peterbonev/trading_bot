"""Does a scheduled release give a direction? (shadow only, no order authority).

Events: high-impact EUR and USD releases that carry a forecast. A release votes
+1 for EUR/USD up or -1 for down from the sign of actual minus forecast (a higher
EUR number is up, a higher USD number is down, unemployment reversed); releases
in the same minute add their votes and a tie is no trade.
Direction: "surprise" (the vote), "first_move" (sign of the release minute's
close against the minute before) or "agree" (only when both match).
Entry: the close of the 1st or 5th minute counted from the release minute.
Exit: target and stop of 10, 15 or 20 bps within 60 or 240 minutes, or time only.
One position at a time. All 48 variants are fixed before the first run and all
are reported. A variant passes discovery only with mean gross above 1 bps and a
day-t above 2 on 2022-2023 together; only those count on 2024.

Usage: python news18.py --news data/news/*.csv --y2022 F --y2023 F --y2024 F
"""
import argparse
import itertools
import json
import re

import numpy as np
import pandas as pd

from combo18 import bracket
from screen18 import day_t

WAYS = ("surprise", "first_move", "agree")
ENTRY_MINUTES = (1, 5)
EXITS = tuple((t, m) for t in (10, 15, 20, None) for m in (60, 240))


def number(text):
    """The leading number of a calendar value such as '199K', '-1.8%' or '<0.25%'."""
    match = re.search(r"-?\d+(\.\d+)?", str(text))
    return float(match.group()) if match else None


def vote(currency, event, actual, forecast):
    a, f = number(actual), number(forecast)
    if a is None or f is None or a == f:
        return 0
    way = 1 if a > f else -1
    if "Unemployment" in event:
        way = -way
    return way if currency == "EUR" else -way


def releases(calendar):
    """{release minute: summed vote} for releases that carry a forecast."""
    out = {}
    for row in calendar.itertuples(index=False):
        if number(row.Forecast) is None:
            continue
        at = np.datetime64(row.utc.replace(" ", "T"), "s")
        out[at] = out.get(at, 0) + vote(row.Currency, row.Event, row.Actual, row.Forecast)
    return out


def minutes(path):
    """(times, ohlc, real) of a filled M1 file; real is False on filled minutes."""
    f = pd.read_csv(path, header=None, names=["t", "o", "h", "l", "c", "filled"])
    f = f[pd.to_datetime(f["t"], errors="coerce").notna()]
    t = pd.to_datetime(f["t"]).values.astype("datetime64[s]")
    return t, f[["o", "h", "l", "c"]].to_numpy(float), f["filled"].astype(float).to_numpy() == 0


def trades(events, t, ohlc, real, way, entry_minute, target, hold):
    """Array of (gross bps, day) for one variant."""
    out, free = [], -1
    for when in sorted(events):
        i = np.searchsorted(t, when)
        at = i + entry_minute - 1
        if i == 0 or at + hold >= len(t) or t[i] != when or t[i - 1] != when - 60:
            continue
        if t[at] != when + 60 * (entry_minute - 1) or not (real[i - 1] and real[i] and real[at]) or at < free:
            continue
        surprise = int(np.sign(events[when]))
        first = int(np.sign(ohlc[i, 3] - ohlc[i - 1, 3]))
        side = {"surprise": surprise, "first_move": first,
                "agree": surprise if surprise == first else 0}[way]
        if side == 0:
            continue
        far = 1e6 if target is None else target  # time exit only: levels never reached
        gross, held = bracket(ohlc, at, side, far, hold, None if target else 5000)
        out.append((gross, when.astype("datetime64[D]").astype(int)))
        free = at + held
    return np.array(out, float).reshape(-1, 2)


def summary(q):
    return {"trades": len(q), "gross_bps": round(float(q[:, 0].mean()), 2) if len(q) else 0.0,
            "t": round(day_t(q), 1), "win": round(float((q[:, 0] > 0).mean()), 2) if len(q) else 0.0}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("news", "y2022", "y2023", "y2024"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()
    events = releases(pd.read_csv(a.news, dtype=str, keep_default_na=False))
    data = {y: minutes(path) for y, path in (("2022", a.y2022), ("2023", a.y2023), ("2024", a.y2024))}
    report = []
    for way, entry, (target, hold) in itertools.product(WAYS, ENTRY_MINUTES, EXITS):
        q = {y: trades(events, *d, way, entry, target, hold) for y, d in data.items()}
        found = summary(np.concatenate([q["2022"], q["2023"]]))
        report.append({"way": way, "entry_minute": entry, "target": target, "hold": hold,
                       "discovery": found, "passed": found["gross_bps"] > 1 and found["t"] > 2,
                       "years": {y: summary(x) for y, x in q.items()}})
    print(json.dumps(report))


if __name__ == "__main__":
    main()
