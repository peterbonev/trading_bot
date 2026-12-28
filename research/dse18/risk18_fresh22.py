"""One test of the frozen tighter candidate on unseen real EUR/USD.

Fit on EUR/USDT 2025. Pass if the 95% range (resampling days) of the error cut
is above zero against both the existing measures and the previous frozen model.

Usage: python risk18_fresh22.py --ratios-bin B --vol-bin B --b2025 <npz> \\
    --test <npz> --filled <fill18 output the test corpus was built from>
"""
import argparse
import json

import numpy as np

import risk18 as r
import shadow18 as s
from ratio_tighten import variants
from risk18_real import unfilled

CANDIDATE = "log_size_linear_plus_trees"
BASES = ("existing_combined", "frozen_all_ratios")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("ratios-bin", "vol-bin", "b2025", "test", "filled"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()
    train = s.table(a, a.b2025, "EURUSDT")
    test = unfilled(s.table(a, a.test, "EURUSD"), a.filled)
    truth = test["y"]["volatility"]
    predictions = variants(train, test)
    errors = {k: (predictions[k] - truth) ** 2 for k in (CANDIDATE,) + BASES}
    report = {"samples": len(truth), "days": int(len(np.unique(test["day"]))),
              "measures": {k: s.metrics(predictions[k], truth) for k in errors}}
    for base in BASES:
        gain = errors[base] - errors[CANDIDATE]
        low, high = r.day_bootstrap(gain, test["day"])
        report["error_cut_pct_vs_" + base] = [round(float(100 * v / errors[base].mean()), 2)
                                              for v in (gain.mean(), low, high)]
    report["passes"] = bool(all(report["error_cut_pct_vs_" + b][1] > 0 for b in BASES))
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
