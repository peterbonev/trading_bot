"""Traded-volume ratios as a volatility accelerator (development check).

All ratios are scale free, so venues with different volume units compare:
volume against its usual level at the same clock time (surprise), short over
long volume (acceleration) and the largest recent minute. Only minutes ended
by the forecast origin are read; missing and filled minutes have no volume.

Usage: python volume18.py --raw2023 <csv.gz> --raw2024 <csv.gz> \\
    --zips2025 <dir> --zips2026 <dir> <same data flags as ratio_diagnose.py>
"""
import argparse
import calendar
import csv
import gzip
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

import risk18 as r
import risk18_walk as w
import shadow18 as s
import tight18 as t
import usual18 as u
from risk18_real import unfilled

SURPRISE = (1, 5, 15, 60, 240)
SPEED = ((5, 60), (15, 240), (60, 960))
USUAL_DAYS = 20


def real_volume(path):
    """(minute of bar close, volume) from an owner EUR/USD file."""
    with gzip.open(path, "rt") as source:
        rows = [row for row in csv.reader(source) if row[0][:1].isdigit()]
    minute = np.array([calendar.timegm(pd.Timestamp(row[0]).timetuple()) // 60 + 1 for row in rows], np.int64)
    return minute, np.array([float(row[5]) for row in rows])


def binance_volume(directory):
    minute, volume = [], []
    for path in sorted(Path(directory).glob("*.zip")):
        with zipfile.ZipFile(path) as archive, archive.open(archive.namelist()[0]) as member:
            for row in csv.reader(io.TextIOWrapper(member)):
                if row[0].isdigit():
                    stamp = int(row[0])
                    stamp //= 1_000_000 if stamp > 10 ** 14 else 1_000  # microseconds since 2025
                    minute.append(stamp // 60 + 1)
                    volume.append(float(row[5]))
    order = np.argsort(minute)
    return np.array(minute, np.int64)[order], np.array(volume)[order]


def ratios(minute, volume, origin):
    """[N, 10] volume ratios at each origin; NaN where there are no minutes to use."""
    first = min(minute[0], origin.min()) - 1440
    grid = np.full(int(max(minute[-1], origin.max()) - first) + 1, np.nan)
    grid[minute - first] = volume
    series = pd.Series(grid)
    at = origin - first
    mean = {n: series.rolling(n, min_periods=max(1, n // 2)).mean().to_numpy()
            for n in sorted(set(SURPRISE) | {x for pair in SPEED for x in pair})}
    log = lambda a, b: np.log((a + 1e-9) / (b + 1e-9))
    columns, surprise = [], {}
    for n in SURPRISE:
        past = np.stack([np.where(at - 1440 * d >= 0, mean[n][np.maximum(at - 1440 * d, 0)], np.nan)
                         for d in range(1, 3 * USUAL_DAYS + 1)], 1)
        have = np.isfinite(past)
        have &= np.cumsum(have, 1) <= USUAL_DAYS  # the latest usable days only
        count = have.sum(1)
        usual = np.where(count > 0, np.where(have, past, 0).sum(1) / np.maximum(count, 1), np.nan)
        surprise[n] = log(mean[n][at], usual)
        columns.append(surprise[n])
    columns += [log(mean[a][at], mean[b][at]) for a, b in SPEED]
    peak = series.rolling(60, min_periods=30).max().to_numpy()
    columns += [log(peak[at], mean[960][at]), surprise[5] - surprise[60]]
    return np.column_stack(columns)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("raw2023", "raw2024", "zips2025", "zips2026", "ratios-bin", "vol-bin", "b2025", "b2026",
                 "y2023", "y2024", "filled2023", "filled2024"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()

    def load(path, name, series):
        data = s.table(a, path, name)
        x = ratios(*series, data["origin"])
        missing = float(np.mean(~np.isfinite(x).all(1)))
        return dict(data, new=np.nan_to_num(x, nan=0.0)), missing

    select = lambda d, keep: {k: ({n: v[keep] for n, v in x.items()} if k == "y" else x[keep]) for k, x in d.items()}
    d, missing = {}, {}
    d["b25"], missing["b25"] = load(a.b2025, "EURUSDT", binance_volume(a.zips2025))
    d["b26"], missing["b26"] = load(a.b2026, "EURUSDT", binance_volume(a.zips2026))
    for key, path, raw, filled in (("r23", a.y2023, a.raw2023, a.filled2023),
                                   ("r24", a.y2024, a.raw2024, a.filled2024)):
        d[key], missing[key] = load(path, "EURUSD", real_volume(raw))
        d[key] = unfilled(d[key], filled)
    d["b26"] = select(d["b26"], w.month_of(d["b26"]["day"]) != 2)

    report = {"share_of_rows_with_a_missing_ratio": {k: round(v, 3) for k, v in missing.items()}}
    pairs = {}
    for train, test in (("b25", "r23"), ("b25", "r24"), ("r23", "r24"), ("b25", "b26")):
        truth = d[test]["y"]["volatility"]
        current = t.forecast(d[train], d[test])
        base = (current - truth) ** 2
        new = (u.forecast(d[train], d[test], "new") - truth) ** 2
        low, high = r.day_bootstrap(base - new, d[test]["day"])
        # Accelerator check: what happens next when the last 15 minutes traded more than usual.
        surprise = d[test]["new"][:, 2]
        edges = np.quantile(surprise, [.2, .4, .6, .8])
        fifth = np.searchsorted(edges, surprise)
        rise = truth - d[test]["simple"][:, 2] - np.log(np.sqrt(60))  # next hour against last hour, logs
        pairs[f"{train}_to_{test}"] = {
            "r2_current": round(float(1 - base.mean() / truth.var()), 4),
            "r2_with_volume": round(float(1 - new.mean() / truth.var()), 4),
            "error_cut_pct": [round(float(100 * v / base.mean()), 2) for v in (np.mean(base - new), low, high)],
            "by_volume_fifth_low_to_high": {
                "next_hour_over_last_hour": [round(float(np.exp(rise[fifth == i].mean())), 2) for i in range(5)],
                "actual_over_current_forecast": [round(float(np.exp((truth - current)[fifth == i].mean())), 2)
                                                 for i in range(5)]}}
    report.update(pairs)
    report["keep"] = bool(all(v["error_cut_pct"][1] > 0 for v in pairs.values()))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
