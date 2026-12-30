"""Screen several strategy types against volatility levels (shadow only).

Seven signals on five timeframes, held 60, 240 or 1440 bars, taken at any
volatility level or only in the middle and fourth fifths. One position at a
time per configuration. A negative result means trading against the signal.
Declared before the first run: select on real 2023 only (at least 100 trades,
over 1 bps gross per trade, |t| over 2 across days), then score the frozen
choices on 2022, 2024 and EUR/USDT 2026. All years have been seen by earlier
work, so this is a development screen.

Usage: python screen18.py --y2022 <npz> --filled2022 <csv.gz> <ratio_diagnose.py data flags>
"""
import argparse
import itertools
import json

import numpy as np
import pandas as pd

import horizons18 as h
import risk18_walk as w
import shadow18 as s
import tight18 as t

TIMEFRAMES = (5, 15, 30, 60, 240)
SIGNALS = ("momentum", "ma_cross", "macd", "rsi_extreme", "band_break", "range_break", "last_bar")
HOLDS = (60, 240, 1440)
GATES = {"any": (0, 1, 2, 3, 4), "middle_fourth": (2, 3)}
COSTS = (1.0, 4.0)


def signals(bar_t, ohlc, origin, timeframe):
    """{name: -1, 0 or 1 at each origin} from timeframe bars completed by the origin."""
    frame = pd.DataFrame({"b": (bar_t - 1) // timeframe, "h": ohlc[:, 1], "l": ohlc[:, 2], "c": ohlc[:, 3]})
    bars = frame.groupby("b").agg(h=("h", "max"), l=("l", "min"), c=("c", "last"))
    c = bars.c
    ema = lambda x, n: x.ewm(span=n, adjust=False).mean()
    move = c.diff()
    gain = move.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-move).clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    rsi = 100 * gain / (gain + loss + 1e-12)
    macd = ema(c, 12) - ema(c, 26)
    mid, sd = c.rolling(20).mean(), c.rolling(20).std()
    top, bottom = bars.h.rolling(20).max().shift(), bars.l.rolling(20).min().shift()
    side = lambda up, down: up.astype(int) - down.astype(int)
    table = {"momentum": np.sign(c - c.shift(12)), "ma_cross": np.sign(ema(c, 12) - ema(c, 48)),
             "macd": np.sign(macd - ema(macd, 9)), "rsi_extreme": side(rsi > 70, rsi < 30),
             "band_break": side(c > mid + 2 * sd, c < mid - 2 * sd), "range_break": side(c > top, c < bottom),
             "last_bar": np.sign(move)}
    done = np.searchsorted((bars.index.to_numpy() + 1) * timeframe, origin, "right") - 1
    return {name: np.where(done >= 60, np.nan_to_num(np.asarray(x, float))[np.maximum(done, 0)], 0).astype(int)
            for name, x in table.items()}


def run(close, at, side, allowed, day, hold):
    """(gross bps, day) per trade, one position at a time."""
    out, free = [], -1
    for k in np.flatnonzero((side != 0) & allowed):
        i = at[k]
        if i < free or i + hold >= len(close):
            continue
        out.append((1e4 * side[k] * (close[i + hold] / close[i] - 1), day[k]))
        free = i + hold
    return np.array(out).reshape(-1, 2)


def day_t(trades):
    """t statistic of the mean trade, treating days as the independent unit."""
    if len(trades) < 2:
        return 0.0
    days, inverse = np.unique(trades[:, 1], return_inverse=True)
    mean = trades[:, 0].mean()
    residual = np.bincount(inverse, trades[:, 0] - mean)
    spread = np.sqrt((residual ** 2).sum()) / len(trades)
    return float(mean / spread) if spread > 0 else 0.0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("ratios-bin", "vol-bin", "b2025", "b2026", "y2022", "y2023", "y2024",
                 "filled2022", "filled2023", "filled2024"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()
    none = np.array([], np.int64)
    d = {}
    for key, path, name, filled in (("b25", a.b2025, "EURUSDT", none), ("b26", a.b2026, "EURUSDT", none),
                                    ("r22", a.y2022, "EURUSD", h.filled_minutes(a.filled2022)),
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
    edges = {venue: np.quantile(t.forecast(fit, d[source][0]), [.2, .4, .6, .8])
             for venue, source in (("real", "r23"), ("binance", "b25"))}
    results = {}
    for key in ("r23", "r22", "r24", "b26"):
        rows, bars = d[key]
        fifth = np.searchsorted(edges["binance" if key == "b26" else "real"], t.forecast(fit, rows))
        at = np.searchsorted(bars["bar_t"], rows["origin"])
        close = bars["bar_ohlc"][:, 3]
        for timeframe in TIMEFRAMES:
            table = signals(bars["bar_t"], bars["bar_ohlc"], rows["origin"], timeframe)
            for (name, side), (gate, fifths), hold in itertools.product(table.items(), GATES.items(), HOLDS):
                results.setdefault((name, timeframe, gate, hold), {})[key] = run(
                    close, at, side, np.isin(fifth, fifths), rows["day"], hold)
    chosen = []
    for config, x in results.items():
        trades = x["r23"]
        if len(trades) >= 100 and abs(trades[:, 0].mean()) > 1 and abs(day_t(trades)) > 2:
            chosen.append((config, float(np.sign(trades[:, 0].mean()))))
    report = {"configurations": len(results), "selected_on_2023": len(chosen), "choices": []}
    for (name, timeframe, gate, hold), way in chosen:
        x = results[(name, timeframe, gate, hold)]
        report["choices"].append({
            "signal": name, "timeframe": timeframe, "gate": gate, "hold": hold,
            "direction": "follow" if way > 0 else "fade",
            "years": {k: {"trades": len(q), "gross_bps": round(float(way * q[:, 0].mean()), 2),
                          "t": round(way * day_t(q), 1)} for k, q in x.items() if len(q)}})
    pooled = {}
    for key in ("r23", "r22", "r24", "b26"):
        parts = [np.column_stack([way * results[c][key][:, 0], results[c][key][:, 1]])
                 for c, way in chosen if len(results[c][key])]
        if parts:
            q = np.concatenate(parts)
            pooled[key] = {"trades": len(q), "gross_bps": round(float(q[:, 0].mean()), 2), "t": round(day_t(q), 1),
                           **{f"net_at_{c:g}bps": round(float(q[:, 0].mean() - c), 2) for c in COSTS}}
    report["all_choices_together"] = pooled
    print(json.dumps(report))


if __name__ == "__main__":
    main()
