"""Network block A: a small correction on the tighter model, selected by 3D-Argmax.

freeze: write the proposal (data, source and settings) before any training.
train:  verify the proposal, fit on TRAIN only, record every epoch on PROBE,
        apply the checks and select. The development check is scored only for
        a selected checkpoint.

Research only; no order authority. Usage:
  python block_a18.py freeze|train --proposal <json> --out <new dir> <data flags>
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

import features_a18 as f
import risk18 as r
import risk18_walk as w
import shadow18 as s
import tight18 as t
from risk18_real import unfilled

SETTINGS = {"seed": 20261230, "epochs": 40, "batch": 256, "lr": 1e-3, "weight_decay": 1e-2, "dropout": 0.1,
            "layers": [64, 32], "clip": 5.0, "y_window": 5, "plateau": 10, "channel": 0.05,
            "outside_limit": 0.25, "min_support": 30, "base_folds": "calendar months of TRAIN"}
SOURCES = ("block_a18.py", "features_a18.py", "inputs18.py", "usual18.py", "tight18.py", "shadow18.py",
           "risk18.py", "risk18_walk.py", "risk18_real.py")
DATA = ("b2025", "y2023", "y2024", "filled2023", "filled2024")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def authorities(args):
    here = Path(__file__).parent
    return {"settings": SETTINGS,
            "roles": {"TRAIN": "b2025", "PROBE": "y2023", "DEV_CHECK": "y2024", "FINAL": "unused, not supplied"},
            "mode": "RESEARCH_ONLY",
            "data": {k: sha(getattr(args, k)) for k in DATA},
            "source": {name: sha(here / name) for name in SOURCES},
            "extractors": {k: sha(getattr(args, k)) for k in ("ratios_bin", "vol_bin")}}


def select_rows(data, keep):
    return {k: ({n: v[keep] for n, v in x.items()} if k == "y" else x[keep]) for k, x in data.items()}


def base_out_of_fold(train):
    """Tighter-model forecast of each TRAIN month from the other months."""
    month = w.month_of(train["day"])
    out = np.zeros(len(month))
    for m in np.unique(month):
        test = month == m
        first, last = train["origin"][test].min(), train["origin"][test].max()
        fit = ~test & ((train["origin"] < first - 60) | (train["origin"] > last + 60))
        out[test] = t.forecast(select_rows(train, fit), select_rows(train, test))
    return out


def groups(data, limits):
    """Boolean row masks: overall, each hour of day, and calm / normal / busy."""
    hour, level = (data["origin"] % 1440) // 60, data["simple"][:, 2]
    band = np.searchsorted(limits, level)
    out = {"all": np.ones(len(hour), bool)}
    out.update({f"hour{h:02d}": hour == h for h in range(24)})
    out.update({name: band == i for i, name in enumerate(("calm", "normal", "busy"))})
    return out


def y_state(history, window):
    """Trajectory state at the last epoch from PROBE errors; computed, never trained."""
    if len(history) < window:
        return "UNDEFINED"
    last = np.array(history[-window:])
    turns = np.sum(np.diff(np.sign(np.diff(last))) != 0)
    if turns >= window - 2 and np.ptp(last) > 0.05 * last.mean():
        return "OSCILLATING"
    return "IMPROVING" if last[-1] <= last[0] else "DEGRADING"


def pvc_violation(values, channel, limit):
    values = np.asarray(values)
    return bool(np.mean(np.abs(values - values.mean()) > channel * abs(values.mean())) > limit)


def judge(records, base_error, support, settings):
    """Apply every check to the finished trajectory and pick by (X, Y, Z)."""
    history, candidates = [], []
    supported = [g for g, count in support.items() if count >= settings["min_support"]]
    for record in records:
        history.append(record["error"]["all"])
        state = y_state(history, settings["y_window"])
        failed = [g for g in supported if not record["error"][g] < base_error[g]]
        candidates.append({"z": record["z"], "x": record["error"]["all"], "y": state, "failed_groups": failed})
    tail = records[-settings["plateau"]:]
    violations = [g for g in supported
                  if pvc_violation([x["error"][g] for x in tail], settings["channel"], settings["outside_limit"])]
    invalid = bool(violations) or candidates[-1]["y"] == "OSCILLATING"
    rank = {"IMPROVING": 1, "DEGRADING": 0}
    eligible = [] if invalid else [c for c in candidates if c["y"] in rank and not c["failed_groups"]]
    winner = max(eligible, key=lambda c: (-c["x"], rank[c["y"]], c["z"]), default=None)
    return {"lineage_invalid": invalid, "pvc_violations": violations, "final_state": candidates[-1]["y"],
            "eligible_z": [c["z"] for c in eligible], "selected_z": winner and winner["z"],
            "candidates": candidates}


def network(inputs, settings):
    import torch
    a, b = settings["layers"]
    drop = settings["dropout"]
    model = torch.nn.Sequential(torch.nn.Linear(inputs, a), torch.nn.ReLU(), torch.nn.Dropout(drop),
                                torch.nn.Linear(a, b), torch.nn.ReLU(), torch.nn.Dropout(drop),
                                torch.nn.Linear(b, 1))
    torch.nn.init.zeros_(model[-1].weight)  # epoch 0 equals the tighter model
    torch.nn.init.zeros_(model[-1].bias)
    return model


def predict(weights, x, settings):
    import torch
    model = network(x.shape[1], settings)
    model.load_state_dict({k: torch.tensor(v) for k, v in weights.items()})
    model.eval()
    with torch.no_grad():
        return model(torch.from_numpy(x)).numpy()[:, 0].astype(np.float64)


def train(args, settings, out):
    import torch
    torch.manual_seed(settings["seed"])
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    fit = f.add(args, args.b2025, "EURUSDT")
    probe = unfilled(f.add(args, args.y2023, "EURUSD"), args.filled2023)

    mean, sd = fit["new"].mean(0), fit["new"].std(0)
    scale = lambda d: np.clip((d["new"] - mean) / np.where(sd > 1e-6, sd, 1), -settings["clip"],
                              settings["clip"]).astype(np.float32)
    x, x_probe = torch.from_numpy(scale(fit)), scale(probe)
    target = torch.from_numpy((fit["y"]["volatility"] - base_out_of_fold(fit)).astype(np.float32))
    base_probe, truth = t.forecast(fit, probe), probe["y"]["volatility"]

    limits = np.quantile(fit["simple"][:, 2], [1 / 3, 2 / 3])
    masks = groups(probe, limits)
    support = {g: int(m.sum()) for g, m in masks.items()}
    errors = lambda p: {g: float(np.mean((p[m] - truth[m]) ** 2)) if m.any() else None for g, m in masks.items()}
    base_error = errors(base_probe)

    model = network(x.shape[1], settings)
    optimizer = torch.optim.AdamW(model.parameters(), lr=settings["lr"], weight_decay=settings["weight_decay"])
    order = torch.Generator().manual_seed(settings["seed"])
    records, previous = [], "0" * 64
    with open(out / "trajectory.jsonl", "x") as log:
        for z in range(1, settings["epochs"] + 1):
            model.train()
            total = 0.0
            for rows in torch.randperm(len(x), generator=order).split(settings["batch"]):
                optimizer.zero_grad()
                loss = torch.mean((model(x[rows])[:, 0] - target[rows]) ** 2)
                loss.backward()
                optimizer.step()
                total += float(loss) * len(rows)
            weights = {k: v.detach().numpy().copy() for k, v in model.state_dict().items()}
            np.savez(out / f"z{z:03d}.npz", **weights)
            record = {"z": z, "train_loss": total / len(x), "weights_sha256": sha(out / f"z{z:03d}.npz"),
                      "error": errors(base_probe + predict(weights, x_probe, settings)), "previous": previous}
            previous = s.chain(previous, record)
            log.write(json.dumps(dict(record, hash=previous), sort_keys=True) + "\n")
            records.append(record)

    result = judge(records, base_error, support, settings)
    result.update(inputs=int(x.shape[1]), parameters=int(sum(p.numel() for p in model.parameters())),
                  samples={"train": len(x), "probe": len(truth)}, support=support, base_error=base_error,
                  errors_by_z=[{"z": a["z"], "all": a["error"]["all"], "train_loss": a["train_loss"]}
                               for a in records])
    if result["selected_z"]:
        check = unfilled(f.add(args, args.y2024, "EURUSD"), args.filled2024)
        weights = dict(np.load(out / f"z{result['selected_z']:03d}.npz"))
        base = t.forecast(fit, check)
        new = base + predict(weights, scale(check), settings)
        actual = check["y"]["volatility"]
        gain = (base - actual) ** 2 - (new - actual) ** 2
        low, high = r.day_bootstrap(gain, check["day"])
        result["dev_check_2024_error_cut_pct"] = [
            round(float(100 * v / np.mean((base - actual) ** 2)), 2) for v in (gain.mean(), low, high)]
    np.savez(out / "scaling.npz", mean=mean, sd=sd, limits=limits)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=("freeze", "train"))
    parser.add_argument("--proposal", required=True)
    parser.add_argument("--out")
    for flag in ("ratios-bin", "vol-bin") + DATA:
        parser.add_argument("--" + flag, required=True)
    args = parser.parse_args()
    found = authorities(args)
    if args.command == "freeze":
        with open(args.proposal, "x") as target:  # a proposal is never rewritten
            json.dump(found, target, indent=1, sort_keys=True)
        return
    if json.loads(Path(args.proposal).read_text()) != found:
        parser.error("data, source or settings differ from the frozen proposal")
    out = Path(args.out)
    out.mkdir(parents=True)  # an existing run is never overwritten
    result = train(args, found["settings"], out)
    result["proposal_sha256"] = sha(args.proposal)
    (out / "result.json").write_text(json.dumps(result, indent=1))
    print(json.dumps({k: v for k, v in result.items() if k not in ("candidates", "errors_by_z")}, indent=1))


if __name__ == "__main__":
    main()
