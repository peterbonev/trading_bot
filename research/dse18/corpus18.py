"""DSE.18.2 offline episode and supervision builder.

The generator produces causal evidence features only. Recovered DSE.17 base
features must be joined by episode/origin before model fitting; missing
predecessor corpora are never synthesized here. Labels are attached after
the causal tracker has consumed each packet.
"""
from dataclasses import dataclass
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from evidence18 import (CLEAR, FEATURE_COUNT, PERSISTENT_STATE, RECOVERING, TRANSIENT_STATE, UNKNOWN, EvidenceTracker)

DSE18_MODEL_ABI = 3
DSE17_INPUT = 2580
STATE_WIDTH = 5
EVIDENCE_MASK_WIDTH = 48
DSE18_INPUT = DSE17_INPUT + FEATURE_COUNT + STATE_WIDTH + EVIDENCE_MASK_WIDTH
FRAME_STEPS = (1, 5, 15, 30, 60, 240)
R_AGE, R_ATR, R_MACD, R_RSI, R_ROC, R_ADX, R_REGIME, R_DI, R_VELOCITY, R_ACCEL, R_VOL_CHANGE = 0, 2, 7, 8, 9, 10, 11, 12, 52, 53, 54
CORE = tuple(1 << i for i in (R_ATR, R_MACD, R_RSI, R_ROC, R_ADX, R_REGIME, R_DI, R_VELOCITY, R_ACCEL, R_VOL_CHANGE))
STATE_VALUES = (UNKNOWN, CLEAR, TRANSIENT_STATE, PERSISTENT_STATE, RECOVERING)
CONSEQUENCE_THRESHOLD = 0.5


@dataclass(frozen=True)
class EpisodeSpec:
    kind: str
    modes: tuple
    environment: int
    volatility_bucket: int
    direction: int
    protective: tuple
    base_utility: tuple
    applicable: tuple
    economic_valid: tuple
    hidden: tuple
    ambiguous: tuple
    compound: tuple


def _frame(age, mode, volatility, direction):
    r = {"mask": (1 << R_AGE) | sum(CORE), "v": [0.0] * 55}
    v = r["v"]
    v[R_AGE] = age
    sign = 1.0 if direction else -1.0
    v[R_ATR] = 0.008 + 0.004 * volatility
    if mode == "a":
        v[R_MACD], v[R_RSI], v[R_ROC], v[R_ADX] = 0.8 * sign, 0.6 * sign, 0.02 * sign, 0.85
        v[R_REGIME], v[R_DI], v[R_VELOCITY], v[R_ACCEL], v[R_VOL_CHANGE] = sign, sign, 0.0005 * sign, 0.0, 1.0
    else:
        v[R_MACD], v[R_RSI], v[R_ROC], v[R_ADX] = 0.02 * sign, 0.0, 0.0002 * sign, 0.10
        v[R_REGIME], v[R_DI], v[R_VELOCITY], v[R_ACCEL], v[R_VOL_CHANGE] = 0.05 * sign, -0.05 * sign, -0.03 * sign, 0.02 * sign, 8.0
    return r


def packet(origin, mode, volatility, direction):
    frames = []
    for f, step in enumerate(FRAME_STEPS):
        frame_mode = mode
        if mode == "contradiction":
            frame_mode = "b" if f in (0, 2, 4) else "a"
        elif mode == "missing":
            frame_mode = "b"
        elif mode == "normal":
            frame_mode = "a"
        elif mode == "collapse":
            frame_mode = "b"
        row = _frame((origin % step) / step, frame_mode, volatility, direction)
        if mode == "missing" and f == 5:
            row["mask"] &= ~(1 << R_ADX)
            row["v"][R_ADX] = 0.0
        frames.append(row)
    return {"origin": origin, "calendar_id": 18, "dependency_start": 0, "run_minutes": origin, "closures": 0, "resets": 0, "reopened": 0, "closed_minutes": 0, "frames": frames}


def _weight(row):
    if not row["applicable"]:
        return 0.0
    if row["protective"]:
        return 1.4 + (1.6 if row["base_utility"] < 0 else 0.0)
    if row["hard_negative"]:
        return 2.0 + 2.0 * max(0.0, row["base_utility"])
    return 2.0


def _episode_rows(ep: EpisodeSpec, seed, index):
    tracker = EvidenceTracker()
    rows = []
    origin = 14401
    volatility = 0.55 + 0.30 * ep.volatility_bucket
    for step, (mode, protective, utility, applicable, economic_valid, hidden, ambiguous, compound) in enumerate(zip(ep.modes, ep.protective, ep.base_utility, ep.applicable, ep.economic_valid, ep.hidden, ep.ambiguous, ep.compound)):
        evidence = tracker.update(packet(origin + step, mode, volatility, ep.direction), origin + step)
        assert evidence is not None
        row = dict(evidence)
        row.update({
            "episode": index, "step": step, "origin": origin + step, "kind": ep.kind,
            "environment": ep.environment, "volatility_bucket": ep.volatility_bucket, "direction": ep.direction,
            "protective": int(bool(protective)), "economic_utility": float(utility),
            "applicable": int(bool(applicable)), "economic_valid": int(bool(economic_valid)),
            "hidden": int(bool(hidden)), "ambiguous": int(bool(ambiguous)), "compound": int(bool(compound)),
            "base_utility": float(utility if ep.modes[step] != "normal" else (1.2 if ep.kind == "normal_high" else -0.4 if ep.kind == "normal_negative" else 0.45)),
            "hard_negative": int(not protective and applicable and utility >= CONSEQUENCE_THRESHOLD),
        })
        row["protective_weight"] = _weight(row)
        row["economic_weight"] = 1.0 if economic_valid and row["ambiguous"] == 0 else 0.0
        rows.append(row)
    return rows


def generate_dataset(seed=18001, pairs_per_stratum=1):
    """Return deterministic causal episodes and row-level supervision."""
    rng = np.random.default_rng(seed)
    specs = []
    for environment in range(3):
        for volatility_bucket in range(4):
            for direction in range(2):
                for _ in range(pairs_per_stratum):
                    specs.append(EpisodeSpec(
                        "normal_high", tuple(["normal"] * 10), environment, volatility_bucket, direction,
                        tuple([0] * 10), tuple([0.7 + 0.2 * rng.random() for _ in range(10)]), tuple([1] * 10), tuple([1] * 10), tuple([0] * 10), tuple([0] * 10), tuple([0] * 10),
                    ))
                    modes = tuple(["normal"] * 2 + ["collapse"] * 8)
                    specs.append(EpisodeSpec(
                        "persistent_collapse", modes, environment, volatility_bucket, direction,
                        tuple([0, 0] + [1] * 8), tuple([0.2, 0.0] + [-0.8 - 0.3 * rng.random() for _ in range(8)]), tuple([1] * 10), tuple([1] * 10), tuple([0] * 10), tuple([0] * 10), tuple([0] * 10),
                    ))
    specs.extend([
        EpisodeSpec("transient_false_positive", tuple(["collapse"] * 2 + ["normal"] * 8), 1, 2, 1, tuple([0] * 10), tuple([0.9, 0.8] + [0.6] * 8), tuple([1] * 10), tuple([1] * 10), tuple([0] * 10), tuple([0] * 10), tuple([0] * 10)),
        EpisodeSpec("normal_negative", tuple(["normal"] * 10), 0, 0, 0, tuple([0] * 10), tuple([-0.5] * 10), tuple([1] * 10), tuple([1] * 10), tuple([0] * 10), tuple([0] * 10), tuple([0] * 10)),
        EpisodeSpec("compound_collapse", tuple(["contradiction"] * 3 + ["collapse"] * 8 + ["normal"] * 2), 2, 3, 0, tuple([0] * 3 + [1] * 8 + [0] * 2), tuple([-0.2] * 3 + [-1.2] * 8 + [0.1] * 2), tuple([1] * 13), tuple([1] * 13), tuple([0] * 13), tuple([0] * 13), tuple([0] * 3 + [1] * 8 + [0] * 2)),
        EpisodeSpec("unobservable_collapse", tuple(["missing"] * 6), 2, 2, 1, tuple([1] * 6), tuple([-1.5] * 6), tuple([0] * 6), tuple([1] * 6), tuple([1] * 6), tuple([0] * 6), tuple([0] * 6)),
        EpisodeSpec("ambiguous_contradiction", tuple(["contradiction"] * 6), 1, 1, 0, tuple([0] * 6), tuple([0.0] * 6), tuple([0] * 6), tuple([0] * 6), tuple([0] * 6), tuple([1] * 6), tuple([0] * 6)),
    ])
    rows = []
    for i, spec in enumerate(specs):
        rows.extend(_episode_rows(spec, seed, i))
    assert all(np.all(np.isfinite(row["v"])) for row in rows)
    return rows


def model_input(base2580, rows):
    """Append the versioned DSE.18 evidence block to frozen DSE.17 features."""
    base = np.asarray(base2580, dtype=np.float32)
    if base.ndim != 2 or base.shape[0] != len(rows) or base.shape[1] != DSE17_INPUT or not np.isfinite(base).all():
        raise ValueError("base2580 must be finite [N,2580]")
    out = np.zeros((len(rows), DSE18_INPUT), dtype=np.float32)
    out[:, :DSE17_INPUT] = base
    for i, row in enumerate(rows):
        at = DSE17_INPUT
        out[i, at:at + FEATURE_COUNT] = row["v"]
        at += FEATURE_COUNT
        out[i, at + STATE_VALUES.index(row["state"])] = 1.0
        at += STATE_WIDTH
        mask = row["feature_mask"]
        for bit in range(EVIDENCE_MASK_WIDTH):
            out[i, at + bit] = (mask >> bit) & 1
    if not np.isfinite(out).all():
        raise AssertionError("nonfinite DSE18 model input")
    return out


def matched_hard_negatives(rows, max_pairs_per_stratum=4):
    """Pair persistent positive states with high-utility normals in identical strata."""
    strata = {}
    for i, row in enumerate(rows):
        strata.setdefault((row["environment"], row["volatility_bucket"], row["direction"]), {"positive": [], "negative": []})
        if row["state"] == PERSISTENT_STATE and row["protective"] and row["applicable"]:
            strata[(row["environment"], row["volatility_bucket"], row["direction"])]["positive"].append(i)
        elif row["protective"] == 0 and row["hard_negative"] and row["applicable"]:
            strata[(row["environment"], row["volatility_bucket"], row["direction"])]["negative"].append(i)
    pairs = []
    for key in sorted(strata):
        positive, negative = strata[key]["positive"], strata[key]["negative"]
        pairs.extend((positive[i], negative[i]) for i in range(min(len(positive), len(negative), max_pairs_per_stratum)))
    return pairs


def worst_environment_false_veto_weights(rows, admitted):
    """Inverse-coverage weights computed only from normal-market validation rows."""
    if len(rows) != len(admitted):
        raise ValueError("rows and admitted length mismatch")
    misses = {}
    totals = {}
    for row, allow in zip(rows, admitted):
        if row["applicable"] and row["protective"] == 0:
            env = row["environment"]
            totals[env] = totals.get(env, 0) + 1
            misses[env] = misses.get(env, 0) + int(not allow)
    rates = {env: misses.get(env, 0) / totals[env] for env in totals}
    if not rates:
        return {}
    floor = min(rates.values())
    return {env: 1.0 + 2.0 * (rate - floor) for env, rate in rates.items()}


def collate(rows):
    return {
        "evidence": np.asarray([r["v"] for r in rows], dtype=np.float32),
        "feature_mask": np.asarray([r["feature_mask"] for r in rows], dtype=np.uint64),
        "state": np.asarray([r["state"] for r in rows], dtype=np.int8),
        "environment": np.asarray([r["environment"] for r in rows], dtype=np.int8),
        "volatility_bucket": np.asarray([r["volatility_bucket"] for r in rows], dtype=np.int8),
        "direction": np.asarray([r["direction"] for r in rows], dtype=np.int8),
        "applicable": np.asarray([r["applicable"] for r in rows], dtype=np.uint8),
        "protective": np.asarray([r["protective"] for r in rows], dtype=np.uint8),
        "base_utility": np.asarray([r["base_utility"] for r in rows], dtype=np.float32),
        "economic_utility": np.asarray([r["economic_utility"] for r in rows], dtype=np.float32),
        "economic_valid": np.asarray([r["economic_valid"] for r in rows], dtype=np.uint8),
        "protective_weight": np.asarray([r["protective_weight"] for r in rows], dtype=np.float32),
        "economic_weight": np.asarray([r["economic_weight"] for r in rows], dtype=np.float32),
        "hard_negative": np.asarray([r["hard_negative"] for r in rows], dtype=np.uint8),
        "hidden": np.asarray([r["hidden"] for r in rows], dtype=np.uint8),
        "ambiguous": np.asarray([r["ambiguous"] for r in rows], dtype=np.uint8),
        "compound": np.asarray([r["compound"] for r in rows], dtype=np.uint8),
    }
