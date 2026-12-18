"""Mechanical tests for DSE.18 model expansion and weighted offline training."""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from corpus18 import DSE17_INPUT, DSE18_INPUT
from train18 import W17, W18, PARAMS17, PARAMS18, apply_worst_environment_weights, expand17_to18, forward, loss_grad, pack, train_candidate, train_step, unpack


def main():
    assert (PARAMS17, PARAMS18) == (169392, 175856)
    rng = np.random.default_rng(18001)
    old = rng.normal(0.0, 0.02, PARAMS17).astype("<f8")
    old_layers = unpack(old, W17)
    x17 = rng.normal(0.0, 0.5, (3, DSE17_INPUT)).astype(np.float32)
    expected = forward(old_layers, x17)
    expanded = expand17_to18(old)
    new_layers = unpack(expanded, W18)
    x18 = np.zeros((3, DSE18_INPUT), dtype=np.float32)
    x18[:, :DSE17_INPUT] = x17
    got = forward(new_layers, x18)
    assert expanded.shape == (PARAMS18,) and np.isfinite(expanded).all()
    assert np.allclose(got, expected, atol=2e-6, rtol=2e-6), "zero-padded expansion changed predecessor output"

    # Numerical gradient check with independent protective/economic weights.
    outputs = rng.normal(size=(2, 4, 4))
    target = rng.uniform(-1.0, 1.0, size=(2, 4, 4))
    target[:, :, 0] = rng.integers(0, 2, size=(2, 4))
    target[:, :, 3] = rng.integers(0, 2, size=(2, 4))
    pw = np.array([1.3, 0.7])
    ew = np.array([0.9, 0.4])
    _, grad = loss_grad(outputs, target, pw, ew)
    eps, worst = 1e-6, 0.0
    for index in rng.choice(outputs.size, size=24, replace=False):
        idx = np.unravel_index(index, outputs.shape)
        plus, minus = outputs.copy(), outputs.copy()
        plus[idx] += eps
        minus[idx] -= eps
        numeric = (loss_grad(plus, target, pw, ew)[0] - loss_grad(minus, target, pw, ew)[0]) / (2 * eps)
        worst = max(worst, abs(numeric - grad.reshape(-1, 16)[idx[0], idx[1] * 4 + idx[2]]))
    assert worst < 2e-6, worst

    _, no_protect = loss_grad(outputs, target, np.zeros(2), np.ones(2))
    assert np.all(no_protect[:, [0, 3, 4, 7, 8, 11, 12, 15]] == 0)
    assert np.any(no_protect[:, [1, 2, 5, 6, 9, 10, 13, 14]] != 0)
    _, no_economic = loss_grad(outputs, target, np.ones(2), np.zeros(2))
    assert np.all(no_economic[:, [1, 2, 5, 6, 9, 10, 13, 14]] == 0)
    assert np.any(no_economic[:, [0, 3, 4, 7, 8, 11, 12, 15]] != 0)

    # A deterministic one-batch update is finite, changes weights, and preserves the ABI.
    train_x = rng.normal(0.0, 0.25, (4, DSE18_INPUT)).astype(np.float32)
    train_target = rng.uniform(-1.0, 1.0, size=(4, 4, 4))
    moments = [np.zeros_like(layer, dtype=np.float32) for layer in new_layers]
    variances = [np.zeros_like(layer, dtype=np.float32) for layer in new_layers]
    updated, loss = train_step(new_layers, train_x, train_target, np.ones(4), np.ones(4), moments, variances, 1)
    changed = pack(updated, W18)
    assert np.isfinite(loss) and np.isfinite(changed).all() and not np.array_equal(changed, expanded)
    assert np.isfinite(forward(updated, train_x)).all()

    data = {
        "protective_weight": np.array([2.0, 3.0, 2.0, 3.0], dtype=np.float32),
        "protective": np.array([0, 1, 0, 1]),
        "environment": np.array([0, 0, 1, 1]),
    }
    weighted = apply_worst_environment_weights(data, {0: 1.0, 1: 1.5})
    assert np.allclose(weighted["protective_weight"], [2.0, 3.0, 3.0, 3.0])
    assert np.allclose(data["protective_weight"], [2.0, 3.0, 2.0, 3.0])

    # Validation failure must retain the exact incumbent bytes.
    train = {"x": train_x, "target": train_target, "protective_weight": np.ones(4), "economic_weight": np.ones(4)}
    selected, info = train_candidate(expanded, train, {}, lambda model, split: 1.0, seed=18002, epochs=1, batch_size=4)
    assert info["selected"] == "incumbent" and np.array_equal(selected, expanded)

    print(f"DSE18.3 training mechanics PASS: DSE17 {PARAMS17} -> DSE18 {PARAMS18}, {DSE18_INPUT}-input ABI, weighted gradient, incumbent retention")


if __name__ == "__main__":
    main()
