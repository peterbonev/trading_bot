"""Export the volatility model for the native paper bot (research weights).

The tighter model (tight18) with the release-schedule inputs (newsvol18), fitted
on Binance EUR/USDT 2025. Written as text so the C runtime needs no Python.
--parity also writes the corpus bars and this script's own forecasts, which
tests/paper_parity_test.py compares with the C runtime's.

Usage: python export_paper18.py --news CSV --ratios-bin B --vol-bin B --train NPZ --out FILE
       [--parity-corpus NPZ --parity-dir DIR]
"""
import argparse

import numpy as np
import pandas as pd

import horizons18 as h
import newsvol18 as n
import risk18 as r
import risk18_walk as w
import shadow18 as s
import tight18 as t


def load(args, times, path):
    z = np.load(path)
    data = s.table(args, path, "EURUSDT")
    bars = {k: z[k] for k in ("bar_t", "bar_return_bps", "bar_ohlc")}
    data = h.at_horizon((data, bars, np.array([], np.int64)), 60)
    return dict(data, new=n.inputs(times, data["origin"])), bars


def fit(train):
    y = train["y"]["volatility"]
    x = np.column_stack([train["simple"], t.logs(train), train["new"]])
    mean, sd = x.mean(0), x.std(0) + 1e-12
    linear = w.Ridge(alpha=100.0).fit((x - mean) / sd, y)
    x2 = np.column_stack([train["simple"], train["ratios"][:, t.columns(t.SIZE_FIELDS)], train["new"]])
    trees = w.trees(7).fit(x2, y - linear.predict((x - mean) / sd))
    return mean, sd, linear, trees


def predict(model, d):
    mean, sd, linear, trees = model
    x = np.column_stack([d["simple"], t.logs(d), d["new"]])
    x2 = np.column_stack([d["simple"], d["ratios"][:, t.columns(t.SIZE_FIELDS)], d["new"]])
    return linear.predict((x - mean) / sd) + trees.predict(x2)


def write(path, model, edges, rows):
    mean, sd, linear, trees = model
    with open(path, "w") as out:
        out.write(f"TBPAPER1 {rows}\nedges " + " ".join(f"{v:.17g}" for v in edges) + "\n")
        out.write(f"linear {len(mean)} {linear.intercept_:.17g}\n")
        for row in zip(mean, sd, linear.coef_):
            out.write(" ".join(f"{v:.17g}" for v in row) + "\n")
        out.write(f"trees {len(trees._predictors)} {float(np.ravel(trees._baseline_prediction)[0]):.17g}\n")
        for (predictor,) in trees._predictors:
            out.write(f"tree {len(predictor.nodes)}\n")
            for node in predictor.nodes:
                leaf = int(node["is_leaf"])
                out.write(f"{leaf} {int(node['feature_idx'])} {float(node['num_threshold']):.17g} "
                          f"{int(node['missing_go_to_left'])} {int(node['left'])} {int(node['right'])} "
                          f"{float(node['value']):.17g}\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("news", "ratios-bin", "vol-bin", "train", "out"):
        parser.add_argument("--" + flag, required=True)
    parser.add_argument("--parity-corpus")
    parser.add_argument("--parity-dir")
    a = parser.parse_args()
    times = n.schedule(pd.read_csv(a.news, dtype=str, keep_default_na=False))
    train, _ = load(a, times, a.train)
    model = fit(train)
    edges = np.quantile(predict(model, train), [.2, .4, .6, .8])
    write(a.out, model, edges, len(train["day"]))
    if a.parity_corpus:
        test, bars = load(a, times, a.parity_corpus)
        keep = bars["bar_t"] <= bars["bar_t"][0] + 100 * 1440
        with open(f"{a.parity_dir}/bars.csv", "w") as out:
            for when, o in zip(bars["bar_t"][keep], bars["bar_ohlc"][keep]):
                out.write(f"{when}," + ",".join(repr(float(v)) for v in o) + "\n")
        pick = test["origin"] <= bars["bar_t"][keep][-1]
        np.savetxt(f"{a.parity_dir}/reference.csv",
                   np.column_stack([test["origin"][pick], predict(model, test)[pick]]), fmt=["%d", "%.12f"], delimiter=",")


if __name__ == "__main__":
    main()
