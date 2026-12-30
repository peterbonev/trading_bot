"""Trend and scalping combined (shadow only, no order authority).

Trend: H1 and H4 moving averages (12 against 48) point the same way.
Scalp leg, only with the trend, three entries on M5: buy a dip or sell a rally
(RSI 70/30 against the trend), the same with a 2-sd band, or a 20-bar breakout
with the trend. Equal target and stop of 5, 10 or 15 bps, 60 bars at most.
Trend leg: enter with the trend, hold 1440 bars, no stop or target.
Each at any volatility, only in the middle and fourth fifths, or only when the
model calls the hour high. All 30 variants are fixed before the first run and
all are reported; none is chosen. Stop is checked before target.

Usage: python combo18.py <screen18.py data flags>
"""
import argparse
import itertools
import json

import numpy as np

import highvol18 as hv
import horizons18 as h
import risk18 as r
import risk18_walk as w
import screen18 as c
import shadow18 as s
import tight18 as t

ENTRIES = ("rsi_dip", "band_dip", "breakout")
TARGETS = (5, 10, 15)
GATES = ("any", "middle_fourth", "called_high")
YEARS = ("r22", "r23", "r24", "b26")


def bracket(ohlc, at, side, target_bps, max_bars, stop_bps=None):
    """(gross bps, bars held): target and stop (equal unless given) from the entry close."""
    entry = ohlc[at, 3]
    stop = entry * (1 - side * (target_bps if stop_bps is None else stop_bps) * 1e-4)
    target = entry * (1 + side * target_bps * 1e-4)
    last = min(at + max_bars, len(ohlc) - 1)
    for i in range(at + 1, last + 1):
        open_, high, low, close = ohlc[i]
        worst, best = (low, high) if side > 0 else (high, low)
        if side * (worst - stop) <= 0:
            price = stop if side * (open_ - stop) > 0 else open_
        elif side * (best - target) >= 0:
            price = target
        elif i == last:
            price = close
        else:
            continue
        return 1e4 * side * (price - entry) / entry, i - at
    raise ValueError("no bars after entry")


def scalp(rows, side, allowed, target_bps, max_bars=60, stop_bps=None):
    out, free = [], -1
    for k in np.flatnonzero((side != 0) & allowed):
        i = rows["at"][k]
        if i < free or i + max_bars >= len(rows["ohlc"]):
            continue
        gross, held = bracket(rows["ohlc"], i, side[k], target_bps, max_bars, stop_bps)
        out.append((gross, rows["day"][k]))
        free = i + held
    return np.array(out).reshape(-1, 2)


def summary(q):
    if not len(q):
        return {"trades": 0}
    return {"trades": len(q), "gross_bps": round(float(q[:, 0].mean()), 2), "t": round(c.day_t(q), 1),
            "win": round(float((q[:, 0] > 0).mean()), 3)}


def prepare(description):
    """Parse the data flags; {year: (rows, entry sides, gates, trend)} for the test years."""
    parser = argparse.ArgumentParser(description=description)
    for flag in ("ratios-bin", "vol-bin", "b2025", "b2026", "y2022", "y2023", "y2024",
                 "filled2022", "filled2023", "filled2024"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()
    none = np.array([], np.int64)
    raw = {}
    for key, path, name, filled in (("b25", a.b2025, "EURUSDT", none), ("b26", a.b2026, "EURUSDT", none),
                                    ("r22", a.y2022, "EURUSD", h.filled_minutes(a.filled2022)),
                                    ("r23", a.y2023, "EURUSD", h.filled_minutes(a.filled2023)),
                                    ("r24", a.y2024, "EURUSD", h.filled_minutes(a.filled2024))):
        z = np.load(path)
        data = s.table(a, path, name)
        if key == "b26":
            keep = w.month_of(data["day"]) != 2
            data = {k: ({n: q[keep] for n, q in x.items()} if k == "y" else x[keep]) for k, x in data.items()}
        raw[key] = h.at_horizon((data, {k: z[k] for k in ("bar_t", "bar_return_bps")}, filled), 60), \
            {k: z[k] for k in ("bar_t", "bar_return_bps", "bar_ohlc")}
    fit = raw["b25"][0]
    edges = {venue: np.quantile(t.forecast(fit, raw[source][0]), [.2, .4, .6, .8])
             for venue, source in (("real", "r23"), ("binance", "b25"))}
    out = {}
    for key in YEARS:
        data, bars = raw[key]
        at = np.searchsorted(bars["bar_t"], data["origin"])
        forecast = t.forecast(fit, data)
        fifth = np.searchsorted(edges["binance" if key == "b26" else "real"], forecast)
        line = np.log(hv.RATIO * hv.average_volatility(bars["bar_return_bps"], at) + r.FLOOR_BPS)
        gates = {"any": np.ones(len(at), bool), "middle_fourth": np.isin(fifth, (2, 3)), "called_high": forecast >= line}
        sig = {tf: c.signals(bars["bar_t"], bars["bar_ohlc"], data["origin"], tf) for tf in (5, 60, 240)}
        trend = np.where(sig[60]["ma_cross"] == sig[240]["ma_cross"], sig[60]["ma_cross"], 0)
        entries = {"rsi_dip": np.where(sig[5]["rsi_extreme"] == -trend, trend, 0),
                   "band_dip": np.where(sig[5]["band_break"] == -trend, trend, 0),
                   "breakout": np.where(sig[5]["range_break"] == trend, trend, 0)}
        out[key] = {"at": at, "day": data["day"], "ohlc": bars["bar_ohlc"]}, entries, gates, trend
    return out


def main():
    results = {}
    for key, (rows, entries, gates, trend) in prepare(__doc__.splitlines()[0]).items():
        for entry, target, gate in itertools.product(ENTRIES, TARGETS, GATES):
            results.setdefault(("scalp", entry, target, gate), {})[key] = scalp(rows, entries[entry], gates[gate], target)
        for gate in GATES:
            results.setdefault(("trend", "with_trend", 0, gate), {})[key] = c.run(
                rows["ohlc"][:, 3], rows["at"], trend, gates[gate], rows["day"], 1440)
    print(json.dumps([{"leg": k[0], "entry": k[1], "target": k[2], "gate": k[3],
                       "years": {y: summary(q) for y, q in v.items()}} for k, v in results.items()]))


if __name__ == "__main__":
    main()
