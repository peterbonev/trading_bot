"""Contracts for DSE.18.2 episode construction and supervision separation."""
import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus18 import DSE18_INPUT, PERSISTENT_STATE, TRANSIENT_STATE, UNKNOWN, collate, generate_dataset, matched_hard_negatives, model_input, packet, worst_environment_false_veto_weights
from evidence18 import EvidenceTracker


def main():
    rows = generate_dataset(seed=18001, pairs_per_stratum=1)
    again = generate_dataset(seed=18001, pairs_per_stratum=1)
    first, second = collate(rows), collate(again)
    for key in first:
        assert np.array_equal(first[key], second[key]), f"nondeterministic {key}"

    kinds = {row["kind"] for row in rows}
    assert {"normal_high", "normal_negative", "persistent_collapse", "transient_false_positive", "compound_collapse", "unobservable_collapse", "ambiguous_contradiction"} <= kinds
    assert np.any(first["state"] == PERSISTENT_STATE) and np.any(first["state"] == TRANSIENT_STATE)
    assert np.any(first["compound"] == 1) and np.any(first["hidden"] == 1) and np.any(first["ambiguous"] == 1)

    # Separate protective/applicability supervision from realized economics.
    hidden = first["hidden"] == 1
    assert np.all(first["applicable"][hidden] == 0) and np.all(first["protective_weight"][hidden] == 0)
    assert np.all(first["economic_valid"][hidden] == 1) and np.all(first["economic_weight"][hidden] == 1)
    ambiguous = first["ambiguous"] == 1
    assert np.all(first["applicable"][ambiguous] == 0) and np.all(first["economic_valid"][ambiguous] == 0)
    assert np.all(first["state"][np.asarray([r["kind"] in ("unobservable_collapse", "ambiguous_contradiction") for r in rows])] == UNKNOWN)

    # High-positive-utility normal hard negatives receive more protective weight.
    high = np.asarray([r["kind"] == "normal_high" for r in rows])
    low = np.asarray([r["kind"] == "normal_negative" for r in rows])
    assert first["protective_weight"][high].min() > first["protective_weight"][low].max()
    assert first["protective_weight"][np.asarray([r["kind"] == "persistent_collapse" and r["protective"] for r in rows])].min() >= 3.0

    # Every matched pair shares environment, volatility and polarity.
    pairs = matched_hard_negatives(rows)
    assert pairs
    for positive, negative in pairs:
        p, n = rows[positive], rows[negative]
        assert (p["environment"], p["volatility_bucket"], p["direction"]) == (n["environment"], n["volatility_bucket"], n["direction"])
        assert p["state"] == PERSISTENT_STATE and p["protective"] == 1 and p["applicable"] == 1
        assert n["protective"] == 0 and n["hard_negative"] == 1 and n["applicable"] == 1

    # Worst-environment false-veto weights are computed from validation only.
    admitted = []
    for row in rows:
        if row["environment"] == 0:
            admitted.append(1)
        elif row["environment"] == 1:
            admitted.append(int(row["origin"] % 2 == 0))
        else:
            admitted.append(0)
    weights = worst_environment_false_veto_weights(rows, admitted)
    assert weights[2] > weights[1] > weights[0] == 1.0

    # Versioned model input keeps frozen DSE.17 features as prefix and appends bounded evidence + masks.
    base = np.random.default_rng(18002).normal(size=(len(rows), 2580)).astype(np.float32)
    model_x = model_input(base, rows)
    state_block = model_x[:, 2580 + 48:2580 + 48 + 5]
    assert np.all((state_block == 0) | (state_block == 1)) and np.all(state_block.sum(axis=1) == 1)
    assert model_x.dtype == np.float32 and model_x.shape == (len(rows), DSE18_INPUT) and DSE18_INPUT == 2681
    assert np.isfinite(model_x).all() and np.array_equal(model_x[:, :2580], base)
    assert np.array_equal(model_x[:, 2580:2628], first["evidence"])
    for i, row in enumerate(rows):
        state_block = model_x[i, 2628:2633]
        assert state_block.sum() == 1 and int(state_block.argmax()) == row["state"]
        mask_block = model_x[i, 2633:]
        assert set(mask_block.tolist()) <= {0.0, 1.0}
        assert int(mask_block.sum()) == bin(row["feature_mask"]).count("1")
    bad = base.copy()
    bad[0, 0] = np.nan
    try:
        model_input(bad, rows)
    except ValueError:
        pass
    else:
        raise AssertionError("nonfinite base row was accepted")

    # Labels/outcomes are absent from tracker inputs and cannot alter causal evidence.
    clean = EvidenceTracker()
    labeled = EvidenceTracker()
    for i in range(8):
        p = packet(14401 + i, "collapse" if i < 3 else "normal", 0.9, 1)
        q = dict(p, protective=int(i % 2), economic_utility=-99.0, future_return=-1.0)
        a = clean.update(p, 14401 + i)
        b = labeled.update(q, 14401 + i)
        assert a["state"] == b["state"] and a["feature_mask"] == b["feature_mask"] and a["v"] == b["v"]

    print(f"DSE18.2 corpus PASS: {len(rows)} causal origins, {len(pairs)} matched strata pairs, protective/economic separation, ABI {DSE18_INPUT}")


if __name__ == "__main__":
    main()
