"""Predict next-hour risk from the deterministic system's ratios (offline).

Targets come from the candles alone: realized volatility over the next 60
minutes, and the reference trade's worst adverse move in that hour. Ratios
must add to a simple baseline (trailing volatility and time of day) to count.
Fit on train, pick the model on validation, report test.

Usage: python risk18.py --extractor <ratios18_extract> --corpus <npz> [--corpus-eval <npz>]
"""
import argparse
import json
import subprocess

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge

from build_corpus18r import FUT, INSTRUMENTS, STRIDE, sessions

RECORD = np.dtype([("origin", "<u8"), ("mask", "<u8", (6,)), ("v", "<f8", (6, 55))])
TARGETS = ("volatility", "adverse_move")
WINDOWS = (5, 15, 60, 240, 960)
FLOOR_BPS = 0.5


def ratios(binary, z, name):
    """Replay the corpus bars and return (origins, [N, 6*55] with NaN where masked)."""
    spec, t = INSTRUMENTS[name], z["bar_t"]
    opens = sessions(spec["kind"], int(t[0]) - 1, int(t[-1]))
    text = [f"{spec['calendar_id']} {STRIDE} {len(opens)}"] + [f"{a} {b}" for a, b in opens]
    text += [f"{m} " + " ".join(repr(float(x)) for x in bar) for m, bar in zip(t.tolist(), z["bar_ohlc"])]
    done = subprocess.run([str(binary)], input="\n".join(text).encode(), capture_output=True)
    if done.returncode:
        raise RuntimeError(f"extractor failed {done.returncode}: {done.stderr.decode()}")
    out = np.frombuffer(done.stdout, dtype=RECORD)
    valid = (out["mask"][:, :, None] >> np.arange(55, dtype=np.uint64)) & 1
    return out["origin"].astype(np.int64), np.where(valid == 1, out["v"], np.nan).reshape(len(out), -1).astype(np.float32)


def simple_features(returns, index, origin):
    """Trailing volatility per window, hour of day and weekday (UTC)."""
    square = np.r_[0.0, np.cumsum(returns ** 2)]
    past = [np.log(np.sqrt((square[index + 1] - square[index + 1 - w]) / w) + FLOOR_BPS / 10) for w in WINDOWS]
    day = 2 * np.pi * (origin % 1440) / 1440
    weekday = (origin // 1440 + 3) % 7
    return np.column_stack(past + [np.sin(day), np.cos(day), np.sin(2 * day), np.cos(2 * day), weekday])


def targets(returns, index):
    future = returns[index[:, None] + np.arange(1, FUT + 1)]
    past = returns[index[:, None] + np.arange(-119, 1)].sum(1)
    path = np.cumsum(future, 1) * np.where(past >= 0, 1, -1)[:, None]  # DSE.17 reference direction
    return {"volatility": np.log(np.sqrt((future ** 2).sum(1)) + FLOOR_BPS),
            "adverse_move": np.log(np.maximum(-path.min(1), 0) + FLOOR_BPS)}


def load(binary, path, name):
    z = np.load(path)
    origin, x = ratios(binary, z, name)
    _, at, keep = np.intersect1d(origin, z["origin"], return_indices=True)
    returns = z["bar_return_bps"].astype(np.float64)
    index, origin = z["bar_index"][keep], z["origin"][keep]
    return {"ratios": x[at], "simple": simple_features(returns, index, origin), "y": targets(returns, index),
            "split": z["split"][keep], "day": origin // 1440, "origin": origin}


def candidates():
    for alpha in (1.0, 100.0, 10000.0):
        yield f"ridge{alpha:g}", lambda a=alpha: Ridge(alpha=a)
    for leaves, rounds in ((7, 150), (15, 300)):
        yield f"trees{leaves}", lambda l=leaves, r=rounds: HistGradientBoostingRegressor(
            max_leaf_nodes=l, max_iter=r, learning_rate=0.03, min_samples_leaf=500, random_state=18)


def design(data, kind, ridge, fill):
    x = {"simple": data["simple"], "ratios": data["ratios"],
         "both": np.column_stack([data["simple"], data["ratios"]])}[kind]
    if not ridge:
        return x
    mean, sd = fill
    return np.nan_to_num(np.clip((x - mean) / sd, -5, 5))


def fit(data, kind, target):
    """Return the validation-best model of this feature set as a predict function."""
    train, val = data["split"] == 0, data["split"] == 1
    raw = design(data, kind, False, None)[train]
    with np.errstate(all="ignore"):
        mean = np.nan_to_num(np.nanmean(raw, 0))
        sd = np.nan_to_num(np.nanstd(raw, 0))
    fill = (mean, np.where(sd > 1e-12, sd, 1.0))
    best = None
    for name, make in candidates():
        ridge = name.startswith("ridge")
        x = design(data, kind, ridge, fill)
        model = make().fit(x[train], data["y"][target][train])
        error = float(np.mean((model.predict(x[val]) - data["y"][target][val]) ** 2))
        if best is None or error < best[0]:
            best = (error, name, model, ridge)
    _, name, model, ridge = best
    return name, lambda other: model.predict(design(other, kind, ridge, fill))


def day_bootstrap(gain, day, draws=2000):
    """95% range of the mean error reduction, resampling whole days."""
    days, inverse = np.unique(day, return_inverse=True)
    total, count = np.bincount(inverse, gain), np.bincount(inverse)
    pick = np.random.default_rng(18).integers(0, len(days), (draws, len(days)))
    return np.quantile(total[pick].sum(1) / count[pick].sum(1), [.025, .975])


def score(data, predictions, target, mask):
    truth = data["y"][target][mask]
    errors = {k: (p[mask] - truth) ** 2 for k, p in predictions.items()}
    out = {"samples": int(mask.sum()), "days": int(len(np.unique(data["day"][mask])))}
    for kind, error in errors.items():
        out[kind] = {"r2": round(float(1 - error.mean() / truth.var()), 4),
                     "corr": round(float(np.corrcoef(predictions[kind][mask], truth)[0, 1]), 4)}
    base = errors["simple"].mean()
    low, high = day_bootstrap(errors["simple"] - errors["both"], data["day"][mask])
    out["both_error_cut_vs_simple_pct"] = [round(float(100 * v / base), 2)
                                           for v in (base - errors["both"].mean(), low, high)]
    return out


def run(data, evaluate=None):
    report = {}
    for target in TARGETS:
        models = {kind: fit(data, kind, target) for kind in ("simple", "ratios", "both")}
        entry = {"chosen": {k: v[0] for k, v in models.items()}}
        sets = {"validation": (data, data["split"] == 1), "test": (data, data["split"] == 2)}
        if evaluate is not None:
            sets["other_all"] = (evaluate, np.ones(len(evaluate["split"]), bool))
        for label, (source, mask) in sets.items():
            entry[label] = score(source, {k: v[1](source) for k, v in models.items()}, target, mask)
        report[target] = entry
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--extractor", required=True)
    parser.add_argument("--corpus", required=True)
    parser.add_argument("--instrument", default="EURUSDT")
    parser.add_argument("--corpus-eval", help="second corpus, scored without refitting")
    parser.add_argument("--instrument-eval", default="EURUSD")
    args = parser.parse_args()
    data = load(args.extractor, args.corpus, args.instrument)
    other = load(args.extractor, args.corpus_eval, args.instrument_eval) if args.corpus_eval else None
    print(json.dumps(run(data, other), indent=1))


if __name__ == "__main__":
    main()
