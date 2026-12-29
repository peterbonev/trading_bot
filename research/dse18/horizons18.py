"""Every system timeframe as a forecast horizon, with and without volume ratios.

For 1, 5, 15, 30, 60 and 240 minutes: the same recipes are refit on that
horizon's volatility and compared on the four train/test pairs. An origin is
scored only if its label minutes are consecutive and none is filled.

Usage: same flags as volume18.py
"""
import argparse
import csv
import datetime as dt
import gzip
import json

import numpy as np

import risk18 as r
import risk18_walk as w
import shadow18 as s
import tight18 as t
import usual18 as u
import volume18 as v

HORIZONS = (1, 5, 15, 30, 60, 240)


def filled_minutes(path):
    with gzip.open(path, "rt") as source:
        return np.sort(np.array([int(dt.datetime.fromisoformat(row[0]).replace(tzinfo=dt.timezone.utc).timestamp())
                                 // 60 + 1 for row in csv.reader(source) if row[5] == "1"], np.int64))


def labels(bar_t, returns, origin, horizon, filled):
    """(target, usable) for one horizon. The 0.5 bps floor of the hour scales with its square root."""
    at = np.searchsorted(bar_t, origin)
    end = at + horizon
    usable = end < len(bar_t)
    usable[usable] = bar_t[end[usable]] - origin[usable] == horizon
    usable &= np.searchsorted(filled, origin + horizon, "right") == np.searchsorted(filled, origin, "right")
    square = np.r_[0.0, np.cumsum(returns.astype(np.float64) ** 2)]
    total = square[np.minimum(end, len(bar_t) - 1) + 1] - square[at + 1]
    return np.log(np.sqrt(np.maximum(total, 0)) + r.FLOOR_BPS * np.sqrt(horizon / 60)), usable


def at_horizon(entry, horizon):
    data, z, filled = entry
    y, keep = labels(z["bar_t"], z["bar_return_bps"], data["origin"], horizon, filled)
    out = {k: x[keep] for k, x in data.items() if k != "y"}
    out["y"] = {"volatility": y[keep]}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("raw2023", "raw2024", "zips2025", "zips2026", "ratios-bin", "vol-bin", "b2025", "b2026",
                 "y2023", "y2024", "filled2023", "filled2024"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()

    def load(path, name, series, filled):
        data, z = s.table(a, path, name), np.load(path)
        data["new"] = np.nan_to_num(v.ratios(*series, data["origin"]), nan=0.0)
        if name == "EURUSDT":  # February 2026 was used earlier; drop it, as everywhere else
            keep = ~((data["origin"] >= 29498400) & (data["origin"] < 29538720))
            data = {k: ({n: q[keep] for n, q in x.items()} if k == "y" else x[keep]) for k, x in data.items()}
        return data, {"bar_t": z["bar_t"], "bar_return_bps": z["bar_return_bps"]}, filled

    none = np.array([], np.int64)
    d = {"b25": load(a.b2025, "EURUSDT", v.binance_volume(a.zips2025), none),
         "b26": load(a.b2026, "EURUSDT", v.binance_volume(a.zips2026), none),
         "r23": load(a.y2023, "EURUSD", v.real_volume(a.raw2023), filled_minutes(a.filled2023)),
         "r24": load(a.y2024, "EURUSD", v.real_volume(a.raw2024), filled_minutes(a.filled2024))}
    report = {}
    for horizon in HORIZONS:
        rows = {k: at_horizon(x, horizon) for k, x in d.items()}
        entry = {}
        for train, test in (("b25", "r23"), ("b25", "r24"), ("r23", "r24"), ("b25", "b26")):
            fit, check = rows[train], rows[test]
            truth = check["y"]["volatility"]
            simple = w.trees(15).fit(fit["simple"], fit["y"]["volatility"]).predict(check["simple"])
            errors = {"simple": (simple - truth) ** 2, "current": (t.forecast(fit, check) - truth) ** 2,
                      "volume": (u.forecast(fit, check, "new") - truth) ** 2}
            low, high = r.day_bootstrap(errors["current"] - errors["volume"], check["day"])
            base = errors["current"].mean()
            entry[f"{train}_to_{test}"] = {
                "samples": len(truth),
                "r2": {k: round(float(1 - e.mean() / truth.var()), 3) for k, e in errors.items()},
                "volume_cut_pct": [round(float(100 * q / base), 2)
                                   for q in (base - errors["volume"].mean(), low, high)]}
        entry["keep_volume"] = bool(all(p["volume_cut_pct"][1] > 0 for p in entry.values()))
        report[str(horizon)] = entry
        print(horizon, json.dumps(entry), flush=True)


if __name__ == "__main__":
    main()
