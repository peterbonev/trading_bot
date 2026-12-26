"""DSE.18 ten-bank multi-seed training on recovered predecessors (offline, CPU).

LIMITATION: the recovered corpora carry no causal calendar packets, so the
DSE.18 evidence block (48 values, state, mask) cannot be derived for them.
--allow-missing-evidence fills it as UNKNOWN with an empty mask. Such a run is
a 2681-input baseline; it does NOT close DSE.18.3 and no evidence behaviour is
learned. Nothing is activated or written inside the repository.

Usage:
  python run_train18.py --dse17-dir <dir> --dse7-dir <dir> --out <dir> \\
      --allow-missing-evidence [--smoke]

The holdout seeds are spent once a full run's results have been read.
"""
import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from corpus18 import DSE17_INPUT, DSE18_INPUT, model_input
from evidence18 import FEATURE_COUNT, UNKNOWN
from recover18 import DSE7_CORPUS_MANIFEST, sha256, verify_manifest
from train18 import W18, expand17_to18, forward, pack, sigmoid, train_candidate, unpack

# DSE.17 environments: (stress, hard, variant).
ENVIRONMENTS = ((False, False, False), (True, False, False), (True, True, False),
                (False, False, True), (True, False, True), (True, True, True))
MODEL_SEEDS = (18001, 18002, 18003)
TRAIN_SEEDS = (18101, 18102, 18103, 18104, 18105)
VALIDATION_SEED, CALIBRATION_SEED, HOLDOUT_SEED = 18111, 18121, 18131
SMOKE_OFFSET = 900000  # smoke runs never touch the real holdout seeds


def unavailable_evidence(base):
    """2681-input rows whose evidence block says UNKNOWN and nothing else."""
    row = {"v": [0.0] * FEATURE_COUNT, "state": UNKNOWN, "feature_mask": 0}
    return model_input(base, [row] * len(base))


def check_inputs(dse17_dir, dse7_dir):
    """Verify every input against hashes pinned in the repository."""
    for label, directory, manifest in (("DSE.17", dse17_dir, ROOT / "research" / "dse17" / "SHA256SUMS"),
                                       ("DSE.7 corpus", dse7_dir, DSE7_CORPUS_MANIFEST)):
        if not directory.is_dir():
            raise SystemExit(f"{label} directory not found: {directory}")
        report = verify_manifest(directory, manifest)
        if report["counts"]["ok"] != report["total"]:
            raise SystemExit(f"{label} verification failed: {report['counts']}")


def training_subset(data, expert, incumbent_scores, seed):
    """All observable positives, as many hard normals, and random others."""
    rng = np.random.default_rng(seed)
    labels, hidden = data["labels"], data["hidden"]
    positive = np.flatnonzero((labels == expert) & ~hidden)
    normal = np.flatnonzero(labels == 0)
    hard = normal[np.argsort(incumbent_scores[normal])[-min(len(positive), len(normal)):]]
    other = np.flatnonzero((labels != expert) & (labels != 0))
    rest = np.setdiff1d(normal, hard)
    random_normal = rng.choice(rest, min(len(rest), len(positive) // 2), replace=False)
    disguised = np.flatnonzero((labels == expert) & hidden)
    index = np.r_[positive, hard, random_normal, rng.choice(other, len(positive), replace=False), disguised]
    return index


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dse17-dir", type=Path, required=True)
    parser.add_argument("--dse7-dir", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--allow-missing-evidence", action="store_true")
    parser.add_argument("--smoke", action="store_true", help="tiny pipeline check, one seed")
    args = parser.parse_args()
    if not args.allow_missing_evidence:
        print("BLOCKED: no causal evidence is joined to the recovered corpora. "
              "Pass --allow-missing-evidence for a baseline run that does not close DSE.18.3.", file=sys.stderr)
        return 2
    out = args.out.resolve()
    if out == ROOT or ROOT in out.parents:
        raise SystemExit("--out must be outside the repository")
    dse17, dse7 = args.dse17_dir.resolve(), args.dse7_dir.resolve()
    check_inputs(dse17, dse7)

    sys.dont_write_bytecode = True
    sys.path.insert(0, str(dse17))  # hash-verified frozen DSE.17 code
    import train17 as t17
    import calibrate17 as c17
    names = t17.NAMES[1:]

    offset = SMOKE_OFFSET if args.smoke else 0
    size = 220 if args.smoke else None
    seeds = MODEL_SEEDS[:1] if args.smoke else MODEL_SEEDS
    epochs = 2 if args.smoke else 14
    (out / "weights").mkdir(parents=True, exist_ok=True)
    started = time.time()

    def widen(data):
        data = dict(data)
        data["x"] = unavailable_evidence(data["x"])
        return data

    def stream(seed, count, spec):
        return widen(t17.newstream(seed + offset, size or count, *spec))

    recovered = []
    for split in ("hard_train", "mining_train"):
        # Same preparation as train17.recovered(), reading from --dse7-dir.
        raw = {k: v[:size] for k, v in np.load(dse7 / f"{split}.npz").items()}
        data = t17.prepare(raw, int.from_bytes(hashlib.sha256(split.encode()).digest()[:4], "little"), t17.mu, t17.sd)
        data["vol"] = np.std(raw["price"][:, :-60], axis=1).astype(np.float32)
        recovered.append(widen(data))
    fresh = [stream(seed, 4400, spec) for seed, spec in zip(TRAIN_SEEDS, ENVIRONMENTS[:5])]
    train = t17.merge(recovered + fresh)
    del recovered, fresh
    validation = [stream(VALIDATION_SEED + j, 2200, ENVIRONMENTS[i]) for j, i in enumerate((0, 2, 5))]
    validation_all = t17.merge(validation)
    ends = np.cumsum([len(d["labels"]) for d in validation])[:-1]
    print("data: train", len(train["labels"]), "validation", len(validation_all["labels"]), flush=True)

    incumbents = [expand17_to18(np.fromfile(dse17 / "weights" / f"{n}.f64", dtype="<f8")) for n in names]

    def validation_score(flat, split):
        layers = unpack(flat, W18)
        scores = sigmoid(forward(layers, split["x"])[:, :, 0]).mean(1)
        parts, labels, hidden = (np.split(a, ends) for a in (scores, split["labels"], split["hidden"]))
        expert, recalls = split["expert"], []
        for q in (.985, .99, .995, .999):
            cut = max(np.quantile(p[y == 0], q) for p, y in zip(parts, labels))
            r = [float((p[(y == expert) & ~h] >= cut).mean()) for p, y, h in zip(parts, labels, hidden)]
            recalls.append(.65 * np.mean(r) + .35 * min(r))
        return -float(np.mean(recalls))  # lower is better

    selected, fits = [], {}
    for i, name in enumerate(names, 1):
        layers = unpack(incumbents[i - 1], W18)
        base_scores = np.concatenate([sigmoid(forward(layers, train["x"][s:s + 4096])[:, :, 0]).mean(1)
                                      for s in range(0, len(train["x"]), 4096)])
        best, best_score, fits[name] = incumbents[i - 1], None, []
        for seed in seeds:
            index = training_subset(train, i, base_scores, seed + i)
            labels, hidden = train["labels"][index], train["hidden"][index]
            weight = np.where(labels == i, 1.4 + 1.6 * (train["base"][index] < 0),
                              np.where(labels == 0, 2.0, 1.0)).astype(np.float32)
            weight[(labels != 0) & hidden] = 0  # unobservable: utility heads only
            batch = {"x": train["x"][index],
                     "target": t17.target({k: train[k][index] for k in ("y", "labels")}, i),
                     "protective_weight": weight,
                     "economic_weight": np.ones(len(index), np.float32)}
            weights, info = train_candidate(incumbents[i - 1], batch, dict(validation_all, expert=i),
                                            validation_score, seed=seed + i, epochs=epochs)
            info["seed"] = seed
            fits[name].append(info)
            score = info["challenger_score"] if info["selected"] == "challenger" else info["incumbent_score"]
            if best_score is None or score < best_score:
                best, best_score = weights, score
            print(name, seed, info["selected"], round(info["incumbent_score"], 4),
                  round(info["challenger_score"], 4), flush=True)
        best.astype("<f8").tofile(out / "weights" / f"{name}.f64")
        selected.append(best)
    del train, validation, validation_all

    bank = [unpack(w, W18) for w in selected]
    old_bank = [unpack(w, W18) for w in incumbents]

    def predict(models, data):
        o = np.stack([forward(m, data["x"]) for m in models], axis=1)
        return {"p": sigmoid(o[:, :, :, 0]).mean(2), "u": o[:, :, :, 1:3]}

    def environments(seed):
        return [stream(seed + j, 2200, spec) for j, spec in enumerate(ENVIRONMENTS)]

    locked = json.loads((dse17 / "policy_lock.json").read_text())["new"]

    def predecessor(data, prediction):
        """DSE.17 frozen policies; collapse limit is the stricter of the two."""
        reports = {k: c17.report(data, c17.mask(data, prediction, locked[k]["thresholds"], locked[k]["floor"]))
                   for k in ("safety", "economic")}
        limit = dict(reports["economic"])
        limit["collapse_admissions"] = min(r["collapse_admissions"] for r in reports.values())
        return reports, limit

    calibration = environments(CALIBRATION_SEED)
    limits = [predecessor(d, predict(old_bank, d))[1] for d in calibration]
    lock = c17.calibration(calibration, [predict(bank, d) for d in calibration], limits)
    (out / "policy_lock.json").write_text(json.dumps(lock, indent=2))  # locked before holdout
    del calibration

    tests = []
    for j, data in enumerate(environments(HOLDOUT_SEED)):
        reports, limit = predecessor(data, predict(old_bank, data))
        prediction = predict(bank, data)
        row = {"environment": j, "reference": c17.report(data, data["guard"]), "dse17": reports, "limit": limit}
        for kind in ("safety", "economic"):
            metric = c17.report(data, c17.mask(data, prediction, lock[kind]["thresholds"], lock[kind]["floor"]))
            row[kind] = metric
            row[kind + "_gates"] = c17.gates(metric, row["reference"], limit)
        tests.append(row)

    joint = {k: all(all(r[k + "_gates"].values()) for r in tests) for k in ("safety", "economic")}
    results = {
        "status": "BASELINE ONLY: evidence unavailable; DSE.18.3 not closed; synthetic data; production HOLD",
        "smoke": args.smoke, "input_width": DSE18_INPUT, "base_width": DSE17_INPUT,
        "model_seeds": list(seeds), "data_seeds": {"train": TRAIN_SEEDS, "validation": VALIDATION_SEED,
                                                  "calibration": CALIBRATION_SEED, "holdout": HOLDOUT_SEED,
                                                  "offset": offset},
        "fit": fits, "holdout": tests, "joint_gates": joint,
        "weights_sha256": {n: sha256(out / "weights" / f"{n}.f64") for n in names},
        "seconds": time.time() - started,
    }
    (out / "results.json").write_text(json.dumps(results, indent=2))
    print("joint gates", joint, "seconds", round(results["seconds"]), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
