"""Development check: does "usual volatility at this hour" help the tighter model?

For each origin, the realized volatility of the same next-hour window on the
previous 5, 20 and 60 usable days. Only bars before the origin are read.
Keep the input only if the 95% range of the error cut is above zero on all
four train/test pairs (rule fixed before the first run). All data already seen.

Usage: same arguments as ratio_diagnose.py
"""
import argparse
import json

import numpy as np

import ratio_diagnose as g
import risk18 as r
import risk18_walk as w
import shadow18 as s
import tight18 as t
from risk18_real import unfilled

DAYS = (5, 20, 60)
MIN_BARS = 50


def usual(bar_t, returns, origin):
    """[N, 4]: mean log volatility over past days per window, and days found / 60."""
    square = np.r_[0.0, np.cumsum(returns.astype(np.float64) ** 2)]
    out = np.full((len(origin), len(DAYS) + 1), np.nan)
    back = 1440 * np.arange(1, 3 * max(DAYS) + 1)  # calendar days looked back
    start = origin[:, None] - back[None, :]        # window is (start, start + 60]
    lo = np.searchsorted(bar_t, start, "right")
    hi = np.searchsorted(bar_t, start + 60, "right")
    count = hi - lo
    for i in range(len(origin)):
        use = np.flatnonzero(count[i] >= MIN_BARS)[:max(DAYS)]
        if len(use) == 0:
            out[i, -1] = 0
            continue
        total = (square[hi[i, use]] - square[lo[i, use]]) * 60 / count[i, use]
        value = np.log(np.sqrt(total) + r.FLOOR_BPS)
        out[i] = [value[:d].mean() for d in DAYS] + [len(use) / max(DAYS)]
    return out


def add(data, path):
    z = np.load(path)
    x = usual(z["bar_t"], z["bar_return_bps"], data["origin"])
    # No history yet: fall back to the current 240-minute level; the last column says so.
    now = np.log(np.exp(data["simple"][:, 3]) - r.FLOOR_BPS / 10 + 1e-9) + np.log(np.sqrt(60))
    x[:, :-1] = np.where(np.isnan(x[:, :-1]), now[:, None], x[:, :-1])
    return dict(data, new=x)


def forecast(train, test, key="new"):
    """tight18.forecast with the columns under `key` added to both stages."""
    y = train["y"]["volatility"]
    design = lambda d: np.column_stack([d["simple"], t.logs(d), d[key]])
    x = design(train)
    mean, sd = x.mean(0), x.std(0) + 1e-12
    linear = w.Ridge(alpha=100.0).fit((x - mean) / sd, y)
    inner, outer = linear.predict((x - mean) / sd), linear.predict((design(test) - mean) / sd)
    x = lambda d: np.column_stack([d["simple"], d["ratios"][:, t.columns(t.SIZE_FIELDS)], d[key]])
    return outer + w.trees(7).fit(x(train), y - inner).predict(x(test))


def compare(adder, description):
    """Run one added input group on the four pairs; adder(data, npz_path) sets data["new"]."""
    parser = argparse.ArgumentParser(description=description)
    for flag in ("ratios-bin", "vol-bin", "b2025", "b2026", "y2023", "y2024", "filled2023", "filled2024"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()
    load = lambda path, name: adder(s.table(a, path, name), path)
    select = lambda d, keep: {k: ({n: v[keep] for n, v in x.items()} if k == "y" else x[keep]) for k, x in d.items()}
    d = {"b25": load(a.b2025, "EURUSDT"), "b26": load(a.b2026, "EURUSDT")}
    for key, path, filled in (("r23", a.y2023, a.filled2023), ("r24", a.y2024, a.filled2024)):
        d[key] = unfilled(load(path, "EURUSD"), filled)
    d["b26"] = select(d["b26"], w.month_of(d["b26"]["day"]) != 2)
    report = {}
    for train, test in (("b25", "r23"), ("b25", "r24"), ("r23", "r24"), ("b25", "b26")):
        truth = d[test]["y"]["volatility"]
        base = (t.forecast(d[train], d[test]) - truth) ** 2
        new = (forecast(d[train], d[test], "new") - truth) ** 2
        low, high = r.day_bootstrap(base - new, d[test]["day"])
        report[f"{train}_to_{test}"] = {
            "samples": len(truth),
            "r2_current": round(float(1 - base.mean() / truth.var()), 4),
            "r2_with_input": round(float(1 - new.mean() / truth.var()), 4),
            "error_cut_pct": [round(float(100 * v / base.mean()), 2) for v in (np.mean(base - new), low, high)]}
    report["keep"] = bool(all(v["error_cut_pct"][1] > 0 for v in report.values()))
    print(json.dumps(report, indent=1))


def main():
    compare(add, __doc__.splitlines()[0])


if __name__ == "__main__":
    main()
