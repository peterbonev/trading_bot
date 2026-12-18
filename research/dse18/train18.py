"""DSE.18 symmetric model-expansion and training mechanics (offline only).

The actual incumbent/challenger run remains blocked until the DSE.16 bank,
DSE.17 weights/normalizer and DSE.7 training archive named in the DSE.17
manifest are recovered. This module never creates replacement weights.
"""
import copy

import numpy as np

from corpus18 import DSE17_INPUT, DSE18_INPUT

W17 = (DSE17_INPUT, 64, 32, 32, 16, 16, 16)
W18 = (DSE18_INPUT, 64, 32, 32, 16, 16, 16)
HEADS = 16
OUTPUT_SHAPE = (4, 4)


def parameters(widths):
    return sum((a + 1) * b for a, b in zip(widths, widths[1:]))


PARAMS17 = parameters(W17)
PARAMS18 = parameters(W18)
assert PARAMS17 == 169392 and PARAMS18 == 175856


def unpack(weights, widths):
    flat = np.asarray(weights, dtype="<f8")
    if flat.ndim != 1 or len(flat) != parameters(widths) or not np.isfinite(flat).all():
        raise ValueError("invalid weight vector")
    layers, pos = [], 0
    for inputs, outputs in zip(widths, widths[1:]):
        size = (inputs + 1) * outputs
        layers.append(flat[pos:pos + size].reshape(outputs, inputs + 1).T.copy())
        pos += size
    return layers


def pack(layers, widths):
    if len(layers) != len(widths) - 1:
        raise ValueError("layer count mismatch")
    for layer, inputs, outputs in zip(layers, widths, widths[1:]):
        if layer.shape != (inputs + 1, outputs) or not np.isfinite(layer).all():
            raise ValueError("layer shape or finite check failed")
    return np.concatenate([layer.T.ravel() for layer in layers]).astype("<f8", copy=False)


def expand17_to18(weights):
    """Append zero weights for DSE.18 evidence so predecessor output is unchanged at initialization."""
    layers = unpack(weights, W17)
    old_first = layers[0]
    first = np.zeros((DSE18_INPUT + 1, 64), dtype=np.float64)
    first[:DSE17_INPUT] = old_first[:DSE17_INPUT]
    first[-1] = old_first[-1]
    layers[0] = first
    return pack(layers, W18)


def forward(layers, x, cache=False):
    x = np.asarray(x, dtype=np.float32)
    if x.ndim != 2 or x.shape[1] != layers[0].shape[0] - 1 or not np.isfinite(x).all():
        raise ValueError("invalid DSE18 input")
    h = x
    activations = [x]
    for i, layer in enumerate(layers):
        h = h @ layer[:-1].astype(np.float32) + layer[-1].astype(np.float32)
        if i < 5:
            h = np.maximum(h, 0)
        activations.append(h)
    out = h.reshape(-1, 4, 4)
    return (out, activations) if cache else out


def sigmoid(z):
    return 1.0 / (1.0 + np.exp(-np.clip(z, -60.0, 60.0)))


def _huber(y):
    return np.where(np.abs(y) < 1.0, 0.5 * y * y, np.abs(y) - 0.5)


def loss_grad(outputs, target, protective_weight, economic_weight):
    outputs = np.asarray(outputs, dtype=np.float64)
    target = np.asarray(target, dtype=np.float64)
    protective_weight = np.asarray(protective_weight, dtype=np.float64)
    economic_weight = np.asarray(economic_weight, dtype=np.float64)
    if outputs.shape != target.shape or outputs.shape[1:] != OUTPUT_SHAPE or protective_weight.shape != (outputs.shape[0],) or economic_weight.shape != (outputs.shape[0],):
        raise ValueError("loss tensor shape mismatch")
    if not (np.isfinite(outputs).all() and np.isfinite(target).all() and np.isfinite(protective_weight).all() and np.isfinite(economic_weight).all()):
        raise ValueError("nonfinite loss input")
    n = outputs.shape[0]
    applicability, risk = outputs[:, :, 0], outputs[:, :, 3]
    utility_error = outputs[:, :, 1:3] - target[:, :, 1:3]
    bce = lambda z, v: np.maximum(z, 0.0) - z * v + np.log1p(np.exp(-np.abs(z)))
    pw, ew = protective_weight[:, None], economic_weight[:, None]
    loss = (pw * bce(applicability, target[:, :, 0])).mean()
    loss += 0.6 * (ew[:, :, None] * _huber(utility_error)).mean()
    loss += 0.25 * (pw * bce(risk, target[:, :, 3])).mean()
    grad = np.empty_like(outputs)
    grad[:, :, 0] = pw * (sigmoid(applicability) - target[:, :, 0]) / (n * 4.0)
    grad[:, :, 1:3] = 0.6 * ew[:, :, None] * np.clip(utility_error, -1.0, 1.0) / (n * 8.0)
    grad[:, :, 3] = 0.25 * pw * (sigmoid(risk) - target[:, :, 3]) / (n * 4.0)
    return float(loss), grad.reshape(-1, HEADS)


def apply_worst_environment_weights(data, environment_weights):
    """Apply calibration-only worst-environment weights to normal origins."""
    out = dict(data)
    weights = np.asarray(data["protective_weight"], dtype=np.float32).copy()
    environments = np.asarray(data["environment"])
    normal = np.asarray(data["protective"]) == 0
    for env, multiplier in environment_weights.items():
        if multiplier < 1.0 or not np.isfinite(multiplier):
            raise ValueError("invalid environment weight")
        weights[normal & (environments == env)] *= multiplier
    out["protective_weight"] = weights
    return out


def train_step(layers, x, target, protective_weight, economic_weight, moments, variances, step, lr=0.0003, weight_decay=0.002):
    output, activations = forward(layers, x, cache=True)
    loss, grad = loss_grad(output, target, protective_weight, economic_weight)
    updated = [layer.astype(np.float32, copy=True) for layer in layers]
    for j in reversed(range(len(updated))):
        grad_param = np.vstack([activations[j].T @ grad, grad.sum(axis=0)])
        back = grad @ updated[j][:-1].T if j else None
        moments[j] = 0.9 * moments[j] + 0.1 * grad_param
        variances[j] = 0.999 * variances[j] + 0.001 * grad_param * grad_param
        m_hat = moments[j] / (1.0 - 0.9 ** step)
        v_hat = variances[j] / (1.0 - 0.999 ** step)
        updated[j] -= lr * (m_hat / (np.sqrt(v_hat) + 1e-8) + weight_decay * updated[j])
        if j:
            grad = back * (activations[j] > 0)
    if not np.isfinite(updated[0]).all():
        raise FloatingPointError("nonfinite training update")
    return updated, loss


def train_candidate(incumbent, train, validation, score_fn, seed=18001, epochs=14, batch_size=64, lr=0.0003):
    """Train a challenger and retain the incumbent unless validation strictly improves.

    score_fn(model_float32, split) -> scalar where lower is better.
    No weights are written or activated by this function.
    """
    incumbent_flat = np.asarray(incumbent, dtype="<f8").copy()
    if len(incumbent_flat) != PARAMS18:
        raise ValueError("DSE18 incumbent must use the symmetric 2681-input architecture")
    incumbent_layers = unpack(incumbent_flat, W18)
    baseline = float(score_fn(pack(incumbent_layers, W18), validation))
    best_flat, best_score = incumbent_flat.copy(), baseline
    current = [layer.astype(np.float32, copy=True) for layer in incumbent_layers]
    moments = [np.zeros_like(layer) for layer in current]
    variances = [np.zeros_like(layer) for layer in current]
    rng = np.random.default_rng(seed)
    n = len(train["x"])
    step = 0
    history = []
    for _ in range(epochs):
        order = rng.permutation(n)
        for start in range(0, n, batch_size):
            idx = order[start:start + batch_size]
            step += 1
            current, _ = train_step(current, train["x"][idx], train["target"][idx], train["protective_weight"][idx], train["economic_weight"][idx], moments, variances, step, lr=lr)
        candidate = pack(current, W18)
        score = float(score_fn(candidate, validation))
        history.append(score)
        if score < best_score:
            best_flat, best_score = candidate.copy(), score
    selected = "challenger" if best_score < baseline else "incumbent"
    return (best_flat if selected == "challenger" else incumbent_flat), {"selected": selected, "incumbent_score": baseline, "challenger_score": best_score, "steps": step, "history": history}
