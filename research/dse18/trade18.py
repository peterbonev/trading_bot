"""The owner's volatility rule, tried on past data (shadow only, no order authority).

Rule as read from the owner (2026-12-30): direction from the technicals; enter
only when the 60-minute forecast is in the middle or fourth fifth (so never in
the lowest); take profit when the forecast reaches the top fifth while the trade
is ahead. Assumed here: the technicals are the DSE.17 reference direction (sign
of the last 120 one-minute returns), stop 0.5 ATR, 60 minutes at most, one trade
at a time, entry at the bar close, 4 bps round-trip cost (DSE.17).

Usage: python trade18.py <data flags as ratio_diagnose.py>
"""
import argparse
import json

import numpy as np

import horizons18 as h
import risk18_walk as w
import shadow18 as s
import tight18 as t
from build_corpus18r import ASSUMED_COST_BPS

STOP, TARGET, MAX_BARS = 0.5, 1.0, 60
ENTRY_FIFTHS = (2, 3)  # middle and fourth, counting from 0
EXIT_FIFTH = 4


def trade(ohlc, at, side, atr, fifth_at_bar, mode):
    """(gross bps, bars held) for one trade entered at the close of bar `at`.

    mode "fixed": stop or 1 ATR target. mode "vol": stop, or close when the
    forecast is in the top fifth and the trade is ahead. Stop is checked first.
    """
    entry = ohlc[at, 3]
    stop = entry * (1 - side * STOP * atr * 1e-4)
    target = entry * (1 + side * TARGET * atr * 1e-4)
    last = min(at + MAX_BARS, len(ohlc) - 1)
    for i in range(at + 1, last + 1):
        open_, high, low, close = ohlc[i]
        worst, best = (low, high) if side > 0 else (high, low)
        if side * (worst - stop) <= 0:
            price = stop if side * (open_ - stop) > 0 else open_
        elif mode == "fixed" and side * (best - target) >= 0:
            price = target
        elif mode == "vol" and fifth_at_bar.get(i) == EXIT_FIFTH and side * (close - entry) > 0:
            price = close
        elif i == last:
            price = close
        else:
            continue
        return 1e4 * side * (price - entry) / entry, i - at
    raise ValueError("no bars after entry")


def run(rows, mode, gated):
    """Walk the origins in order, one position at a time."""
    out, free = [], -1
    for k in range(len(rows["at"])):
        at = rows["at"][k]
        if at < free or (gated and rows["fifth"][k] not in ENTRY_FIFTHS):
            continue
        gross, held = trade(rows["ohlc"], at, rows["side"][k], rows["atr"][k], rows["fifth_at_bar"], mode)
        out.append((gross, rows["day"][k]))
        free = at + held
    return np.array(out)


def day_range(a, b=None, draws=2000):
    """Mean of a (or mean a - mean b) with a 95% range from resampling days."""
    days = np.unique(np.r_[a[:, 1], [] if b is None else b[:, 1]])

    def per_day(x):
        at = np.searchsorted(days, x[:, 1])
        return np.bincount(at, x[:, 0], len(days)), np.bincount(at, minlength=len(days))

    pick = np.random.default_rng(18).integers(0, len(days), (draws, len(days)))
    total, count = per_day(a)
    value = total[pick].sum(1) / count[pick].sum(1)
    mean = a[:, 0].mean()
    if b is not None:
        total, count = per_day(b)
        value, mean = value - total[pick].sum(1) / count[pick].sum(1), mean - b[:, 0].mean()
    return [round(float(v), 2) for v in (mean, *np.quantile(value, [.025, .975]))]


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
        data["atr"] = z["atr"][np.searchsorted(z["origin"], data["origin"])].astype(np.float64)
        if key == "b26":  # February 2026 was used earlier; drop it, as everywhere else
            keep = w.month_of(data["day"]) != 2
            data = {k: ({n: q[keep] for n, q in x.items()} if k == "y" else x[keep]) for k, x in data.items()}
        bars = {k: z[k] for k in ("bar_t", "bar_return_bps", "bar_ohlc")}
        d[key] = h.at_horizon((data, bars, filled), MAX_BARS), bars
    fit = d["b25"][0]
    report = {}
    # Fifth edges come from earlier data on the same venue.
    for test, calibration in (("r24", "r23"), ("b26", "b25")):
        rows, bars = d[test]
        edges = np.quantile(t.forecast(fit, d[calibration][0]), [.2, .4, .6, .8])
        fifth = np.searchsorted(edges, t.forecast(fit, rows))
        at = np.searchsorted(bars["bar_t"], rows["origin"])
        total = np.r_[0.0, np.cumsum(bars["bar_return_bps"].astype(np.float64))]
        side = np.where(total[at + 1] - total[np.maximum(at + 1 - 120, 0)] < 0, -1, 1)
        rows = {"at": at, "side": side, "atr": rows["atr"], "day": rows["day"], "fifth": fifth,
                "ohlc": bars["bar_ohlc"], "fifth_at_bar": dict(zip(at.tolist(), fifth.tolist()))}
        results = {"every_entry": run(rows, "fixed", False), "middle_and_fourth_only": run(rows, "fixed", True),
                   "your_rule": run(rows, "vol", True)}
        entry = {name: {"trades": len(x), "gross_bps": day_range(x),
                        "net_bps": round(float(x[:, 0].mean() - ASSUMED_COST_BPS), 2),
                        "winning_share": round(float((x[:, 0] > ASSUMED_COST_BPS).mean()), 3),
                        "total_net_bps": round(float((x[:, 0] - ASSUMED_COST_BPS).sum()))}
                 for name, x in results.items()}
        entry["your_rule_minus_every_entry_bps"] = day_range(results["your_rule"], results["every_entry"])
        # Every origin on its own, to see whether any fifth has an edge.
        each = np.array([trade(rows["ohlc"], i, sd, atr, {}, "fixed")[0]
                         for i, sd, atr in zip(at, side, rows["atr"])])
        entry["gross_bps_by_entry_fifth"] = [day_range(np.column_stack([each, rows["day"]])[fifth == i])
                                             for i in range(5)]
        report[test] = entry
    print(json.dumps(report))


if __name__ == "__main__":
    main()
