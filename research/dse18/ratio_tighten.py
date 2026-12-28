"""Development comparison of tighter ratio versions. Data already scored.

Usage: same arguments as ratio_diagnose.py
"""
import argparse
import json

import numpy as np

import ratio_diagnose as g
import risk18 as r
import risk18_walk as w
import shadow18 as s
from risk18_real import unfilled

SIZE = g.columns(g.GROUPS["size_of_moves"])
POSITIVE = g.columns([2, 3, 51, 54])  # ATR, band width, bar range, volatility change


def logs(data):
    """Positive size ratios on a log scale, so a linear model can follow them down."""
    x = data["ratios"][:, POSITIVE].astype(np.float64)
    x = np.log(np.where(x > 0, x, np.nan) + 1e-9)
    return np.nan_to_num(x, nan=-12.0)


def ridge(x_train, y, x_test, alpha=100.0):
    mean, sd = x_train.mean(0), x_train.std(0) + 1e-12
    model = w.Ridge(alpha=alpha).fit((x_train - mean) / sd, y)
    return model.predict((x_train - mean) / sd), model.predict((x_test - mean) / sd)


def variants(train, test):
    y = train["y"]["volatility"]
    out = {}
    inner, outer = g.ridge_base(train, test)
    out["frozen_all_ratios"] = g.corrected(train, test, g.columns(range(55)), inner, outer)
    out["size_only"] = g.corrected(train, test, SIZE, inner, outer)
    design = lambda d: np.column_stack([d["simple"], logs(d)])
    inner, outer = ridge(design(train), y, design(test))
    out["log_size_linear"] = outer
    out["log_size_linear_plus_trees"] = g.corrected(train, test, SIZE, inner, outer)
    design = lambda d: np.column_stack([d["simple"], logs(d)] + [np.log(d[k] + 1e-9) for k in s.EXISTING])
    inner, outer = ridge(design(train), y, design(test))
    out["log_size_and_existing_linear"] = outer
    out["log_size_and_existing_plus_trees"] = g.corrected(train, test, SIZE, inner, outer)
    design = lambda d: np.column_stack([np.log(d[k] + 1e-9) for k in s.EXISTING] + [np.ones(len(d["day"]))])
    out["existing_combined"] = design(test) @ np.linalg.lstsq(design(train), y, rcond=None)[0]
    return out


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
    report = {}
    for name, (train, test) in {"b25_to_r23": ("b25", "r23"), "b25_to_r24": ("b25", "r24"),
                                "r23_to_r24": ("r23", "r24"), "b25_to_b26": ("b25", "b26")}.items():
        truth = d[test]["y"]["volatility"]
        report[name] = {k: {"r2": round(float(1 - np.mean((p - truth) ** 2) / truth.var()), 4),
                            "bias": round(float(np.mean(p - truth)), 3)}
                        for k, p in variants(d[train], d[test]).items()}
    print(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
