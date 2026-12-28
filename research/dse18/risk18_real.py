"""Fresh test of the frozen volatility method on real EUR/USD, 2023 and 2024.

A: model fitted on EUR/USDT 2025, exactly as frozen, scored on real EUR/USD.
B: same method refitted on real 2023, scored on real 2024.
A test passes if the 95% range (resampling days) of the error cut is above
zero against both the simple model and the combined existing measures.

Usage: python risk18_real.py --ratios-bin B --vol-bin B --binance <2025 npz> \\
    --y2023 <npz> --y2024 <npz>
"""
import argparse
import csv
import datetime as dt
import gzip
import json
import sys

import numpy as np

import risk18 as r
import risk18_walk as w
import shadow18 as s
from build_corpus18r import FUT


def score(train, test):
    both = {k: ({t: np.r_[a, test[k][t]] for t, a in v.items()} if k == "y" else np.concatenate([v, test[k]]))
            for k, v in train.items()}
    fit = np.arange(len(both["day"])) < len(train["day"])
    truth = test["y"]["volatility"]
    out = w.forecasts(both, "volatility", fit, ~fit)
    design = lambda d: np.column_stack([np.log(d[k] + 1e-9) for k in s.EXISTING] + [np.ones(len(d["day"]))])
    coefficient = np.linalg.lstsq(design(train), train["y"]["volatility"], rcond=None)[0]
    predictions = {"existing_combined": design(test) @ coefficient,
                   "simple": out[w.BENCHMARK["volatility"]], "new_with_ratios": out[w.CHOSEN]}
    errors = {k: (p - truth) ** 2 for k, p in predictions.items()}
    report = {"samples": len(truth), "days": int(len(np.unique(test["day"]))),
              "measures": {k: s.metrics(p, truth) for k, p in predictions.items()}}
    for base in ("simple", "existing_combined"):
        gain = errors[base] - errors["new_with_ratios"]
        low, high = r.day_bootstrap(gain, test["day"])
        report["error_cut_pct_vs_" + base] = [round(float(100 * v / errors[base].mean()), 2)
                                              for v in (gain.mean(), low, high)]
    report["passes"] = bool(report["error_cut_pct_vs_simple"][1] > 0
                            and report["error_cut_pct_vs_existing_combined"][1] > 0)
    return report


def unfilled(data, path):
    """Drop origins whose next-hour label contains a filled minute."""
    with gzip.open(path, "rt") as source:
        added = [int(dt.datetime.fromisoformat(row[0]).replace(tzinfo=dt.timezone.utc).timestamp()) // 60 + 1
                 for row in csv.reader(source) if row[5] == "1"]
    added = np.sort(np.array(added, np.int64))
    keep = np.searchsorted(added, data["origin"] + FUT, "right") == np.searchsorted(added, data["origin"], "right")
    print(f"{path}: {int(keep.sum())} of {len(keep)} origins have no filled minute in the label hour",
          file=sys.stderr)
    return {k: ({t: a[keep] for t, a in v.items()} if k == "y" else v[keep]) for k, v in data.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("--ratios-bin", "--vol-bin", "--binance", "--y2023", "--y2024"):
        parser.add_argument(flag, required=True)
    for flag in ("--filled2023", "--filled2024"):
        parser.add_argument(flag, required=True, help="fill18 output the corpus was built from")
    args = parser.parse_args()
    binance = s.table(args, args.binance, "EURUSDT")
    real = {year: unfilled(s.table(args, path, "EURUSD"), source)
            for year, path, source in ((2023, args.y2023, args.filled2023), (2024, args.y2024, args.filled2024))}
    print(json.dumps({"A_frozen_on_binance_2025": {str(y): score(binance, d) for y, d in real.items()},
                      "B_refit_on_real_2023": {"2024": score(real[2023], real[2024])}}, indent=1))


if __name__ == "__main__":
    main()
