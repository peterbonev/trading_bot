"""Choose how ratios correct the simple volatility forecast, by walk-forward.

Each month April-October 2025 is forecast from the months before it. November
and December 2025 are never read here: they were already looked at.

Usage: python risk18_walk.py --extractor <ratios18_extract> --corpus <2025 npz>
"""
import argparse
import datetime as dt
import json

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

import risk18 as r
from build_corpus18r import FUT

# Native fields measured in price or return units, so they move with the volatility level.
SCALE_FIELDS = [2, 3, 9, 51, 52, 53] + list(range(23, 33))
END_MONTH = 11  # first month that is not read


def month_of(day):
    return np.array([dt.date.fromordinal(dt.date(1970, 1, 1).toordinal() + int(d)).month for d in day])


def relative(data):
    """Ratios with the scale fields divided by trailing 240-minute volatility."""
    x = data["ratios"].reshape(len(data["day"]), 6, 55).copy()
    level = (np.exp(data["simple"][:, 3]) - r.FLOOR_BPS / 10) * 1e-4
    x[:, :, SCALE_FIELDS] /= np.maximum(level, 1e-6)[:, None, None]
    return x.reshape(len(level), -1)


def trees(leaves):
    return HistGradientBoostingRegressor(max_leaf_nodes=leaves, max_iter=200, learning_rate=0.03,
                                         min_samples_leaf=1000, random_state=18)


def forecasts(data, target, train, test):
    """Every variant's forecast for the test rows, fitted on the train rows only."""
    y, simple = data["y"][target], data["simple"]
    anchor = simple[:, 2]  # log trailing 60-minute volatility
    mean, sd = simple[train].mean(0), simple[train].std(0) + 1e-12
    z = (simple - mean) / sd
    out, inner = {}, {}
    for name, make, offset in (("simple_ridge", lambda: Ridge(alpha=100.0), 0),
                               ("simple_trees", lambda: trees(15), 0),
                               ("simple_relative", lambda: trees(15), anchor)):
        x = z if "ridge" in name else simple
        offset = np.broadcast_to(offset, y.shape)
        model = make().fit(x[train], (y - offset)[train])
        inner[name], out[name] = model.predict(x[train]) + offset[train], model.predict(x[test]) + offset[test]
    for name, ratio in (("corrected_raw", data["ratios"]), ("corrected_relative", relative(data))):
        x = np.column_stack([simple, ratio])
        model = trees(7).fit(x[train], y[train] - inner["simple_ridge"])
        out[name] = out["simple_ridge"] + model.predict(x[test])
    return out


def walk(data, target):
    month = month_of(data["day"])
    errors, days, by_month = {}, [], {}
    for m in range(4, END_MONTH):
        test = month == m
        # Drop the last training rows whose label window could reach the test month.
        first = data["origin"][test].min()
        train = (month < m) & (data["origin"] + FUT < first)
        truth = data["y"][target][test]
        for name, forecast in forecasts(data, target, train, test).items():
            error = (forecast - truth) ** 2
            errors.setdefault(name, []).append(error)
            by_month.setdefault(name, []).append(round(float(1 - error.mean() / truth.var()), 3))
        days.append(data["day"][test])
    day = np.concatenate(days)
    errors = {k: np.concatenate(v) for k, v in errors.items()}
    base = min((k for k in errors if k.startswith("simple")), key=lambda k: errors[k].mean())
    report = {"samples": len(day), "best_simple": base, "variants": {}}
    for name, error in errors.items():
        gain = errors[base] - error
        low, high = r.day_bootstrap(gain, day)
        report["variants"][name] = {
            "mse": round(float(error.mean()), 5), "r2_by_month_apr_oct": by_month[name],
            "error_cut_vs_best_simple_pct": [round(float(100 * v / errors[base].mean()), 2)
                                             for v in (gain.mean(), low, high)]}
    return report


# Frozen on 2026-12-28 from the walk-forward, before any fresh data was scored.
CHOSEN = "corrected_raw"
BENCHMARK = {"volatility": "simple_trees", "adverse_move": "simple_ridge"}


def fresh_test(data, fresh):
    """Fit on all of 2025, score the frozen choice once on unseen data."""
    both = {k: ({t: np.r_[a, fresh[k][t]] for t, a in v.items()} if k == "y" else np.concatenate([v, fresh[k]]))
            for k, v in data.items()}
    train = np.arange(len(both["day"])) < len(data["day"])
    report = {}
    for target, base in BENCHMARK.items():
        truth, out = fresh["y"][target], forecasts(both, target, train, ~train)
        errors = {k: (out[k] - truth) ** 2 for k in (base, CHOSEN)}
        gain = errors[base] - errors[CHOSEN]
        low, high = r.day_bootstrap(gain, fresh["day"])
        report[target] = {"samples": len(truth), "benchmark": base,
                          "r2": {k: round(float(1 - v.mean() / truth.var()), 4) for k, v in errors.items()},
                          "error_cut_pct": [round(float(100 * v / errors[base].mean()), 2)
                                            for v in (gain.mean(), low, high)],
                          "passes": bool(low > 0)}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--extractor", required=True)
    parser.add_argument("--corpus", required=True)
    parser.add_argument("--fresh", help="corpus of months after 2025, scored once")
    args = parser.parse_args()
    data = r.load(args.extractor, args.corpus, "EURUSDT")
    if args.fresh:
        fresh = r.load(args.extractor, args.fresh, "EURUSDT")
        if fresh["origin"].min() <= data["origin"].max():
            parser.error("fresh data must start after the 2025 corpus ends")
        # February 2026 shares its period with data already scored: history only.
        unseen = month_of(fresh["day"]) != 2
        fresh = {k: ({t: a[unseen] for t, a in v.items()} if k == "y" else v[unseen]) for k, v in fresh.items()}
        print(json.dumps(fresh_test(data, fresh), indent=1))
        return
    keep = month_of(data["day"]) < END_MONTH
    data = {k: ({t: a[keep] for t, a in v.items()} if k == "y" else v[keep]) for k, v in data.items()}
    print(json.dumps({t: walk(data, t) for t in r.TARGETS}, indent=1))


if __name__ == "__main__":
    main()
