"""Independent Python reference for M02.8 causal statistics."""
from __future__ import annotations

import math

TB_STATS_MIN_CORRELATION_OBS = 20
TB_STATS_MIN_COINTEGRATION_OBS = 40
TB_STATS_MAX_ADF_LAGS = 2
TB_STATS_MAX_OBS = 2048

REASON_NONE = 0
REASON_LOW_VARIANCE = 1 << 0
REASON_SINGULAR = 1 << 1
REASON_INPUT_STATIONARY = 1 << 2
REASON_RESIDUAL_UNIT_ROOT = 1 << 3


def _positive(value):
    return math.isfinite(value) and 0.0 < value <= 1e100


def _window_ok(at, x, y, minimum, asof, step):
    n = len(at)
    if not step or n < minimum or n > TB_STATS_MAX_OBS:
        return False
    if len(x) != n or len(y) != n:
        return False
    for i in range(n):
        if not at[i] or at[i] > asof or not _positive(x[i]) or not _positive(y[i]):
            return False
        if i and (at[i] <= at[i - 1] or at[i] - at[i - 1] != step):
            return False
    return True


def correlation_evaluate(at, x, y, asof, step, critical_z):
    if not _positive(critical_z) or critical_z > 10.0:
        return None
    if not _window_ok(at, x, y, TB_STATS_MIN_CORRELATION_OBS, asof, step):
        return None
    m = len(at) - 1
    rx = [math.log(x[i] / x[i - 1]) for i in range(1, len(x))]
    ry = [math.log(y[i] / y[i - 1]) for i in range(1, len(y))]
    if not all(math.isfinite(v) for v in rx + ry):
        return None
    ax = sum(rx) / m
    ay = sum(ry) / m
    sxx = sum((v - ax) ** 2 for v in rx)
    syy = sum((v - ay) ** 2 for v in ry)
    sxy = sum((a - ax) * (b - ay) for a, b in zip(rx, ry))
    result = {
        "available": 0, "samples": m, "reason": REASON_NONE,
        "correlation": 0.0, "interval_low": 0.0, "interval_high": 0.0,
        "mean_x_return": ax, "mean_y_return": ay,
    }
    if not sxx > 0.0 or not syy > 0.0 or not math.isfinite(sxx) or not math.isfinite(syy):
        result["reason"] = REASON_LOW_VARIANCE
        return result
    correlation = sxy / math.sqrt(sxx * syy)
    if not math.isfinite(correlation):
        result["reason"] = REASON_LOW_VARIANCE
        return result
    correlation = max(-1.0, min(1.0, correlation))
    bound = 1.0 - 1e-15
    bounded = max(-bound, min(bound, correlation))
    z = math.atanh(bounded)
    se = 1.0 / math.sqrt(m - 3.0)
    low = math.tanh(z - critical_z * se)
    high = math.tanh(z + critical_z * se)
    result.update(available=1, correlation=correlation,
                  interval_low=max(-1.0, min(correlation, low)),
                  interval_high=min(1.0, max(correlation, high)))
    return result


def _invert(matrix):
    k = len(matrix)
    work = [[float(matrix[r][c]) for c in range(k)] + [1.0 if r == c else 0.0 for c in range(k)]
            for r in range(k)]
    for col in range(k):
        pivot = max(range(col, k), key=lambda r: abs(work[r][col]))
        magnitude = abs(work[pivot][col])
        if not magnitude > 1e-14 or not math.isfinite(magnitude):
            return None
        if pivot != col:
            work[col], work[pivot] = work[pivot], work[col]
        divisor = work[col][col]
        work[col] = [value / divisor for value in work[col]]
        for r in range(k):
            if r == col:
                continue
            factor = work[r][col]
            work[r] = [work[r][c] - factor * work[col][c] for c in range(2 * k)]
    return [row[k:] for row in work]


def adf_t(series, lags):
    n = len(series)
    k = 2 + lags
    first = lags + 1
    if n <= first + k:
        return None
    xtx = [[0.0] * k for _ in range(k)]
    xty = [0.0] * k
    for i in range(first, n):
        row = [1.0, series[i - 1]] + [series[i - 1 - j] - series[i - 2 - j]
                                      for j in range(lags)]
        target = series[i] - series[i - 1]
        for r in range(k):
            xty[r] += row[r] * target
            for c in range(k):
                xtx[r][c] += row[r] * row[c]
    inverse = _invert(xtx)
    if inverse is None:
        return None
    coefficients = [sum(inverse[r][c] * xty[c] for c in range(k)) for r in range(k)]
    sse = 0.0
    for i in range(first, n):
        row = [1.0, series[i - 1]] + [series[i - 1 - j] - series[i - 2 - j]
                                      for j in range(lags)]
        prediction = sum(row[r] * coefficients[r] for r in range(k))
        residual = (series[i] - series[i - 1]) - prediction
        sse += residual * residual
    rows = n - first
    if rows <= k or not sse > 0.0 or not math.isfinite(sse):
        return None
    sigma2 = sse / (rows - k)
    variance_gamma = inverse[1][1] * sigma2
    if not variance_gamma > 0.0 or not math.isfinite(variance_gamma):
        return None
    value = coefficients[1] / math.sqrt(variance_gamma)
    return value if math.isfinite(value) else None


def cointegration_evaluate(at, x, y, asof, step, lags, critical_t):
    if not math.isfinite(critical_t) or critical_t >= 0.0 or lags > TB_STATS_MAX_ADF_LAGS:
        return None
    if not _window_ok(at, x, y, TB_STATS_MIN_COINTEGRATION_OBS, asof, step):
        return None
    lx = [math.log(value) for value in x]
    ly = [math.log(value) for value in y]
    if not all(math.isfinite(value) for value in lx + ly):
        return None
    n = len(at)
    xbar = sum(lx) / n
    ybar = sum(ly) / n
    sxx = sum((value - xbar) ** 2 for value in lx)
    sxy = sum((a - xbar) * (b - ybar) for a, b in zip(lx, ly))
    sst = sum((value - ybar) ** 2 for value in ly)
    result = {
        "available": 0, "cointegrated": 0, "samples": n, "lags": lags,
        "reason": REASON_NONE, "alpha": 0.0, "beta": 0.0, "r2": 0.0,
        "residual_sd": 0.0, "spread_last": 0.0, "spread_z": 0.0,
        "adf_x": 0.0, "adf_y": 0.0, "adf_residual": 0.0,
    }
    if not sxx > 0.0 or not sst > 0.0 or not math.isfinite(sxx) or not math.isfinite(sst):
        result["reason"] = REASON_LOW_VARIANCE | REASON_SINGULAR
        return result
    beta = sxy / sxx
    alpha = ybar - beta * xbar
    if not math.isfinite(alpha) or not math.isfinite(beta):
        result["reason"] = REASON_SINGULAR
        return result
    residuals = [ly[i] - (alpha + beta * lx[i]) for i in range(n)]
    if not all(math.isfinite(value) for value in residuals):
        return None
    residual_mean = sum(residuals) / n
    sse = sum((value - residual_mean) ** 2 for value in residuals)
    if not sse > 0.0 or not math.isfinite(sse):
        result["reason"] = REASON_LOW_VARIANCE | REASON_SINGULAR
        return result
    residual_sd = math.sqrt(sse / (n - 2))
    adf_x = adf_t(lx, lags)
    adf_y = adf_t(ly, lags)
    adf_residual = adf_t(residuals, lags)
    if adf_x is None or adf_y is None or adf_residual is None:
        result["reason"] |= REASON_LOW_VARIANCE | REASON_SINGULAR
        return result
    reason = REASON_NONE
    if adf_x < critical_t or adf_y < critical_t:
        reason |= REASON_INPUT_STATIONARY
    if adf_residual >= critical_t:
        reason |= REASON_RESIDUAL_UNIT_ROOT
    result.update(
        available=1, cointegrated=int(reason == 0), reason=reason,
        alpha=alpha, beta=beta, r2=max(0.0, min(1.0, 1.0 - sse / sst)),
        residual_sd=residual_sd, spread_last=residuals[-1],
        spread_z=residuals[-1] / residual_sd,
        adf_x=adf_x, adf_y=adf_y, adf_residual=adf_residual,
    )
    return result
