"""Volatility oracle for an order step (shadow only, no order authority).

For 30 and 60 minutes it gives the forecast and the chance that price moves at
least 5, 10 or 20 bps from the current close, in either direction. It does not
say which direction. The forecast is fit on EUR/USDT 2025; the chances are
calibrated on real EUR/USD 2023 and checked on 2024 and EUR/USDT 2026. Added
after the first run: the same chances from the simple forecast, for comparison.
Declared before the first run: useful if the Brier error beats the constant
2023 rate, with the 95% range above zero, on both checks.

Usage: python oracle18.py --log <new jsonl> <data flags as ratio_diagnose.py>
"""
import argparse
import json

import numpy as np
from sklearn.isotonic import IsotonicRegression

import horizons18 as h
import risk18 as r
import risk18_walk as w
import shadow18 as s
import tight18 as t

HORIZONS = (30, 60)
MOVES_BPS = (5, 10, 20)


def excursion(bar_t, ohlc, origin, horizon):
    """Largest move in bps from the origin close over the next `horizon` bars (rows must be usable)."""
    at = np.searchsorted(bar_t, origin)
    step = at[:, None] + np.arange(1, horizon + 1)
    close = ohlc[at, 3]
    up = ohlc[:, 1][step].max(1) / close - 1
    down = 1 - ohlc[:, 2][step].min(1) / close
    return 1e4 * np.maximum(np.maximum(up, down), 0)


def calibrate(forecast, hit):
    return IsotonicRegression(y_min=0, y_max=1, out_of_bounds="clip").fit(forecast, hit.astype(float))


def check(chance, rate, hit, forecast, day):
    hit = hit.astype(float)
    gain = (rate - hit) ** 2 - (chance - hit) ** 2
    base = np.mean((rate - hit) ** 2)
    low, high = r.day_bootstrap(gain, day)
    fifth = np.searchsorted(np.quantile(forecast, [.2, .4, .6, .8]), forecast)
    used = [i for i in range(5) if np.any(fifth == i)]
    return {"brier_cut_pct": [round(float(100 * v / base), 1) for v in (gain.mean(), low, high)],
            "said_by_fifth": [round(float(chance[fifth == i].mean()), 2) for i in used],
            "happened_by_fifth": [round(float(hit[fifth == i].mean()), 2) for i in used]}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("log", "ratios-bin", "vol-bin", "b2025", "b2026", "y2023", "y2024", "filled2023", "filled2024"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()
    none = np.array([], np.int64)
    d = {}
    for key, path, name, filled in (("b25", a.b2025, "EURUSDT", none), ("b26", a.b2026, "EURUSDT", none),
                                    ("r23", a.y2023, "EURUSD", h.filled_minutes(a.filled2023)),
                                    ("r24", a.y2024, "EURUSD", h.filled_minutes(a.filled2024))):
        z = np.load(path)
        data = s.table(a, path, name)
        if key == "b26":  # February 2026 was used earlier; drop it, as everywhere else
            keep = w.month_of(data["day"]) != 2
            data = {k: ({n: q[keep] for n, q in x.items()} if k == "y" else x[keep]) for k, x in data.items()}
        d[key] = data, {k: z[k] for k in ("bar_t", "bar_return_bps", "bar_ohlc")}, filled
    report, logged = {}, {}
    for horizon in HORIZONS:
        rows = {k: h.at_horizon(x, horizon) for k, x in d.items()}
        forecast = {k: t.forecast(rows["b25"], rows[k]) for k in ("r23", "r24", "b26")}
        moved = {k: excursion(d[k][1]["bar_t"], d[k][1]["bar_ohlc"], rows[k]["origin"], horizon)
                 for k in forecast}
        simple = {k: w.trees(15).fit(rows["b25"]["simple"], rows["b25"]["y"]["volatility"]).predict(rows[k]["simple"])
                  for k in forecast}
        entry, chances = {}, {}
        for move in MOVES_BPS:
            hit = {k: x >= move for k, x in moved.items()}
            model, rate = calibrate(forecast["r23"], hit["r23"]), float(hit["r23"].mean())
            chances[move] = model.predict(forecast["b26"])
            other = calibrate(simple["r23"], hit["r23"])
            against = {}
            for k in ("r24", "b26"):
                base = (other.predict(simple[k]) - hit[k]) ** 2
                gain = base - (model.predict(forecast[k]) - hit[k]) ** 2
                low, high = r.day_bootstrap(gain, rows[k]["day"])
                against[k] = [round(float(100 * v / base.mean()), 1) for v in (gain.mean(), low, high)]
            entry[str(move)] = {"rate_2023": round(rate, 3), "brier_cut_vs_simple_pct": against, **{
                k: check(model.predict(forecast[k]), rate, hit[k], forecast[k], rows[k]["day"])
                for k in ("r24", "b26")}}
        entry["useful"] = bool(all(entry[str(m)][k]["brier_cut_pct"][1] > 0 for m in MOVES_BPS for k in ("r24", "b26")))
        report[str(horizon)] = entry
        for i, origin in enumerate(rows["b26"]["origin"].tolist()):
            logged.setdefault(origin, {"origin_minute": origin})[f"m{horizon}"] = {
                "forecast_bps": round(float(np.exp(forecast["b26"][i])), 3),
                "chance_of_move_bps": {str(m): round(float(chances[m][i]), 3) for m in MOVES_BPS}}
    s.write_log(a.log, [logged[k] for k in sorted(logged)])
    report["logged_records"] = len(s.read_log(a.log))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
