"""Why the ratio correction transfers or not, and which ratio groups carry it.

Development analysis on data already scored; nothing here is a fresh test.

Usage: python ratio_diagnose.py --ratios-bin B --vol-bin B --b2025 <npz> \\
    --b2026 <npz> --y2023 <npz> --y2024 <npz> --filled2023 F --filled2024 F
"""
import argparse
import json

import numpy as np

import risk18 as r
import risk18_walk as w
import shadow18 as s
from risk18_real import unfilled

GROUPS = {
    "size_of_moves": [2, 3, 51, 52, 53, 54],
    "distance_from_levels": [1, 4, 5, 6] + list(range(16, 33)),
    "trend_momentum": list(range(7, 16)) + list(range(33, 39)),
    "candle_shapes": list(range(39, 48)) + [48, 49, 50],
}
NAMES = ("age current atr bb_width bb_z bb_low bb_high macd rsi roc adx regime di momentum1 momentum2 momentum3".split()
         + [f"pivot{i}" for i in range(7)] + [f"ma{i}" for i in range(4)] + [f"ma_pair{i}" for i in range(6)]
         + [f"cross{i}" for i in range(6)] + [f"pattern{i}" for i in range(9)]
         + "body upper lower range velocity accel vol_change".split())


def columns(fields):
    return [frame * 55 + i for frame in range(6) for i in fields]


def ridge_base(train, test):
    x, y = train["simple"], train["y"]["volatility"]
    mean, sd = x.mean(0), x.std(0) + 1e-12
    model = w.Ridge(alpha=100.0).fit((x - mean) / sd, y)
    return model.predict((x - mean) / sd), model.predict((test["simple"] - mean) / sd)


def corrected(train, test, keep, inner, outer):
    """Frozen correction (trees on simple + ratios) using only the kept columns."""
    x = lambda d: np.column_stack([d["simple"], d["ratios"][:, keep]])
    model = w.trees(7).fit(x(train), train["y"]["volatility"] - inner)
    return outer + model.predict(x(test))


def analyse(train, test):
    truth = test["y"]["volatility"]
    inner, outer = ridge_base(train, test)
    predictions = {"simple_ridge": outer,
                   "simple_trees": w.trees(15).fit(train["simple"], train["y"]["volatility"]).predict(test["simple"]),
                   "all_ratios": corrected(train, test, columns(range(55)), inner, outer)}
    for name, fields in GROUPS.items():
        predictions["only_" + name] = corrected(train, test, columns(fields), inner, outer)
        rest = sorted(set(range(55)) - set(fields))
        predictions["without_" + name] = corrected(train, test, columns(rest), inner, outer)
    base = np.mean((outer - truth) ** 2)
    return {name: {"r2": round(float(1 - np.mean((p - truth) ** 2) / truth.var()), 4),
                   "bias": round(float(np.mean(p - truth)), 3),
                   "error_cut_vs_simple_ridge_pct": round(float(100 * (1 - np.mean((p - truth) ** 2) / base)), 2)}
            for name, p in predictions.items()}


def drift(train, test, top=12):
    """Ratios whose average moved most, in training standard deviations."""
    with np.errstate(all="ignore"):
        shift = (np.nanmean(test["ratios"], 0) - np.nanmean(train["ratios"], 0)) / np.nanstd(train["ratios"], 0)
    shift = np.where(np.isfinite(shift), shift, 0)
    frames = ("M1", "M5", "M15", "M30", "H1", "H4")
    return [(f"{frames[i // 55]}.{NAMES[i % 55]}", round(float(shift[i]), 2))
            for i in np.argsort(-np.abs(shift))[:top]]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("ratios-bin", "vol-bin", "b2025", "b2026", "y2023", "y2024", "filled2023", "filled2024"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()
    d = {"b25": s.table(a, a.b2025, "EURUSDT"), "b26": s.table(a, a.b2026, "EURUSDT"),
         "r23": unfilled(s.table(a, a.y2023, "EURUSD"), a.filled2023),
         "r24": unfilled(s.table(a, a.y2024, "EURUSD"), a.filled2024)}
    keep = w.month_of(d["b26"]["day"]) != 2
    d["b26"] = {k: ({t: v[keep] for t, v in x.items()} if k == "y" else x[keep]) for k, x in d["b26"].items()}
    out = {"level": {k: {"mean_target": round(float(v["y"]["volatility"].mean()), 3),
                         "p01_target": round(float(np.quantile(v["y"]["volatility"], .01)), 3)} for k, v in d.items()},
           "drift_b25_to_r24": drift(d["b25"], d["r24"]), "drift_r23_to_r24": drift(d["r23"], d["r24"])}
    for name, (train, test) in {"b25_to_r23": ("b25", "r23"), "b25_to_r24": ("b25", "r24"),
                                "r23_to_r24": ("r23", "r24"), "b25_to_b26": ("b25", "b26")}.items():
        out[name] = analyse(d[train], d[test])
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
