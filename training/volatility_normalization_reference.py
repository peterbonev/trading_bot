"""Independent Python reference for M02.9 volatility normalization."""
from __future__ import annotations

import math

TB_VOL_NORM_ABI = 1
TB_VOL_NORM_MAX_OBS = 512
TB_VOL_NORM_MAX_FEATURES = 16

REASON_NONE = 0
REASON_LOW_VOLATILITY = 1 << 0
REASON_INSUFFICIENT_WARMUP = 1 << 1

REGIME_LOW = 0
REGIME_NORMAL = 1
REGIME_HIGH = 2
REGIME_UNAVAILABLE = 3


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _price_ok(value):
    return _finite(value) and 1e-100 <= value <= 1e100


def _bar_ok(bar):
    if not isinstance(bar, (tuple, list)) or len(bar) != 5:
        return False
    at, o, h, l, c = bar
    return (isinstance(at, int) and not isinstance(at, bool) and at > 0 and
            _price_ok(o) and _price_ok(h) and _price_ok(l) and _price_ok(c) and
            l <= min(o, c) and h >= max(o, c))


def _true_range(prior_close, bar):
    _, _, high, low, _ = bar
    return max(high - low, abs(high - prior_close), abs(low - prior_close))


def _canonical_zero(value):
    return 0.0 if value == 0.0 else value


def _uncertainty_terms(decay, atr_period):
    if not (_finite(decay) and 0.5 <= decay <= 0.999 and
            isinstance(atr_period, int) and not isinstance(atr_period, bool) and
            2 <= atr_period <= 200):
        return None
    effective = (1.0 + decay) / (1.0 - decay)
    atr_se = 1.0 / math.sqrt(2.0 * (atr_period - 1))
    ewma_se = 1.0 / math.sqrt(2.0 * effective)
    if not all(math.isfinite(v) and v > 0.0 for v in (effective, atr_se, ewma_se)):
        return None
    return atr_se, ewma_se, effective


def policy_valid(policy):
    if not isinstance(policy, dict):
        return False
    atr_period = policy.get("atr_period")
    min_returns = policy.get("min_ewma_returns")
    decay = policy.get("ewma_decay")
    critical_z = policy.get("critical_z")
    cut_low = policy.get("regime_cut_low")
    cut_high = policy.get("regime_cut_high")
    if not (isinstance(atr_period, int) and not isinstance(atr_period, bool) and
            2 <= atr_period <= 200):
        return False
    if not (isinstance(min_returns, int) and not isinstance(min_returns, bool) and
            2 <= min_returns <= TB_VOL_NORM_MAX_OBS - 1):
        return False
    if not (_finite(decay) and 0.5 <= decay <= 0.999):
        return False
    if not (_finite(critical_z) and 0.0 < critical_z <= 3.0):
        return False
    if not (_finite(cut_low) and _finite(cut_high) and 0.0 < cut_low < cut_high <= 10.0):
        return False
    terms = _uncertainty_terms(decay, atr_period)
    if terms is None:
        return False
    atr_se, ewma_se, _ = terms
    return critical_z * atr_se < 1.0 and critical_z * ewma_se < 1.0


def volatility_context_evaluate(request):
    if not isinstance(request, dict):
        return None
    bars = request.get("bars")
    n = request.get("n")
    asof = request.get("asof")
    step = request.get("step")
    max_staleness = request.get("max_staleness")
    valid_until = request.get("valid_until")
    policy = request.get("policy")
    if not isinstance(bars, (list, tuple)) or not isinstance(n, int) or n < 2 or n > TB_VOL_NORM_MAX_OBS or len(bars) != n:
        return None
    if not all(isinstance(x, int) and not isinstance(x, bool) and x >= 0 for x in (asof, step, max_staleness, valid_until)):
        return None
    if not asof or not step or not valid_until or valid_until <= asof or not policy_valid(policy):
        return None
    for i, bar in enumerate(bars):
        if not _bar_ok(bar) or bar[0] > asof:
            return None
        if i and (bar[0] <= bars[i - 1][0] or bar[0] - bars[i - 1][0] != step):
            return None
    last = bars[-1]
    if asof - last[0] > max_staleness:
        return None
    result = {
        "available": 0, "reason": REASON_NONE, "regime": REGIME_UNAVAILABLE,
        "valid_from": last[0], "valid_until": valid_until, "at": last[0],
        "step": step, "max_staleness": max_staleness,
        "critical_z": policy["critical_z"], "atr": 0.0, "atr_relative": 0.0,
        "ewma_variance": 0.0, "ewma_volatility": 0.0,
        "atr_relative_se": 0.0, "ewma_relative_se": 0.0,
        "ewma_effective_returns": 0.0,
    }
    atr_period = policy["atr_period"]
    if n < atr_period + 1 or n - 1 < policy["min_ewma_returns"]:
        result["reason"] = REASON_INSUFFICIENT_WARMUP
        return result
    tr_sum = 0.0
    for i in range(1, atr_period + 1):
        tr_sum += _true_range(bars[i - 1][4], bars[i])
    if not math.isfinite(tr_sum):
        return None
    atr = tr_sum / atr_period
    for i in range(atr_period + 1, n):
        tr = _true_range(bars[i - 1][4], bars[i])
        atr = (atr * (atr_period - 1) + tr) / atr_period
    first_return = math.log(bars[1][4] / bars[0][4])
    if not math.isfinite(first_return):
        return None
    variance = first_return * first_return
    decay = policy["ewma_decay"]
    for i in range(2, n):
        ret = math.log(bars[i][4] / bars[i - 1][4])
        if not math.isfinite(ret):
            return None
        variance = decay * variance + (1.0 - decay) * (ret * ret)
    if not (math.isfinite(atr) and math.isfinite(variance) and atr >= 0.0 and variance >= 0.0):
        return None
    if atr == 0.0 or variance == 0.0:
        result["reason"] = REASON_LOW_VOLATILITY
        return result
    terms = _uncertainty_terms(decay, atr_period)
    if terms is None:
        return None
    atr_se, ewma_se, effective = terms
    if policy["critical_z"] * atr_se >= 1.0 or policy["critical_z"] * ewma_se >= 1.0:
        return None
    relative = atr / last[4]
    volatility = math.sqrt(variance)
    if not (math.isfinite(relative) and relative > 0.0 and math.isfinite(volatility) and volatility > 0.0):
        return None
    result.update(
        available=1, reason=REASON_NONE, atr=atr, atr_relative=relative,
        ewma_variance=variance, ewma_volatility=volatility,
        atr_relative_se=atr_se, ewma_relative_se=ewma_se,
        ewma_effective_returns=effective,
    )
    if relative < policy["regime_cut_low"]:
        result["regime"] = REGIME_LOW
    elif relative < policy["regime_cut_high"]:
        result["regime"] = REGIME_NORMAL
    else:
        result["regime"] = REGIME_HIGH
    return result


def context_ok(context):
    if not isinstance(context, dict):
        return False
    if context.get("available") != 1 or context.get("reason") != REASON_NONE:
        return False
    regime = context.get("regime")
    if regime not in (REGIME_LOW, REGIME_NORMAL, REGIME_HIGH):
        return False
    if not all(isinstance(context.get(k), int) and not isinstance(context.get(k), bool) and context.get(k) > 0
               for k in ("at", "step", "valid_from")):
        return False
    if context["valid_from"] >= context.get("valid_until", 0):
        return False
    critical_z = context.get("critical_z")
    if not (_finite(critical_z) and 0.0 < critical_z <= 3.0):
        return False
    for key in ("atr", "atr_relative", "ewma_variance", "ewma_volatility"):
        value = context.get(key)
        if not (_finite(value) and value > 0.0):
            return False
    for key in ("atr_relative_se", "ewma_relative_se"):
        value = context.get(key)
        if not (_finite(value) and value >= 0.0):
            return False
    return (critical_z * context["atr_relative_se"] < 1.0 and
            critical_z * context["ewma_relative_se"] < 1.0)


def context_active(context, asof):
    if not context_ok(context) or not isinstance(asof, int) or isinstance(asof, bool) or not asof:
        return False
    valid_from = context["valid_from"]
    if context["at"] != valid_from or asof < valid_from or asof >= context["valid_until"]:
        return False
    return asof - valid_from <= context["max_staleness"]


def _scaled_interval(numerator, denominator, hw):
    if not (_finite(numerator) and _finite(denominator) and denominator > 0.0 and
            _finite(hw) and 0.0 <= hw < 1.0):
        return None
    value = numerator / denominator
    low = numerator / (denominator * (1.0 + hw))
    high = numerator / (denominator * (1.0 - hw))
    if not all(math.isfinite(v) for v in (value, low, high)):
        return None
    if low > high:
        low, high = high, low
    return {
        "value": _canonical_zero(value),
        "interval_low": _canonical_zero(low),
        "interval_high": _canonical_zero(high),
        "relative_half_width": hw,
    }


def normalize_atr_distance(context, close, level):
    if not context_ok(context) or not _price_ok(close) or not _price_ok(level):
        return None
    hw = context["critical_z"] * context["atr_relative_se"]
    return _scaled_interval(close - level, context["atr"], hw)


def normalize_ewma_momentum(context, past_close, past_at, current_close, elapsed_bars):
    if not context_ok(context) or not _price_ok(past_close) or not _price_ok(current_close):
        return None
    if not isinstance(elapsed_bars, int) or isinstance(elapsed_bars, bool) or elapsed_bars <= 0:
        return None
    if not isinstance(past_at, int) or isinstance(past_at, bool) or past_at <= 0:
        return None
    if past_at >= context["at"]:
        return None
    if elapsed_bars * context["step"] != context["at"] - past_at:
        return None
    ret = math.log(current_close / past_close)
    scale = context["ewma_volatility"] * math.sqrt(elapsed_bars)
    if not (math.isfinite(ret) and math.isfinite(scale) and scale > 0.0):
        return None
    hw = context["critical_z"] * context["ewma_relative_se"]
    return _scaled_interval(ret, scale, hw)


def normalize_trend(context, current_ma, prior_ma):
    if not context_ok(context) or not _price_ok(current_ma) or not _price_ok(prior_ma):
        return None
    hw = context["critical_z"] * context["atr_relative_se"]
    return _scaled_interval(current_ma - prior_ma, context["atr"], hw)


def structural_proximity(candidate, reference, weights, rms_radius, axis_limit):
    n = len(candidate) if isinstance(candidate, (list, tuple)) else 0
    if (not isinstance(candidate, (list, tuple)) or not isinstance(reference, (list, tuple)) or
            not isinstance(weights, (list, tuple)) or len(reference) != n or len(weights) != n or
            not 1 <= n <= TB_VOL_NORM_MAX_FEATURES):
        return None
    if not (_finite(rms_radius) and _finite(axis_limit) and
            0.0 <= rms_radius <= 1e100 and 0.0 <= axis_limit <= 1e100):
        return None
    sum_w = 0.0
    sum_wd2 = 0.0
    axis_max = 0.0
    for i in range(n):
        a, b, w = candidate[i], reference[i], weights[i]
        if not (_finite(a) and _finite(b) and _finite(w) and 0.0 < w <= 1e100):
            return None
        diff = abs(a - b)
        if not math.isfinite(diff):
            return None
        term = w * diff * diff
        sum_w += w
        sum_wd2 += term
        if not (math.isfinite(sum_w) and math.isfinite(sum_wd2) and sum_wd2 >= 0.0):
            return None
        if diff > axis_max:
            axis_max = diff
    rms = math.sqrt(sum_wd2 / sum_w)
    if not math.isfinite(rms) or sum_w <= 0.0:
        return None
    return {"rms": rms, "axis_max": axis_max,
            "within": int(rms <= rms_radius and axis_max <= axis_limit)}


def pattern_validate(pattern):
    if not isinstance(pattern, dict):
        return False
    regime = pattern.get("regime")
    count = pattern.get("feature_count")
    feature = pattern.get("feature")
    valid_from = pattern.get("valid_from")
    valid_until = pattern.get("valid_until")
    if regime not in (REGIME_LOW, REGIME_NORMAL, REGIME_HIGH):
        return False
    if not isinstance(count, int) or isinstance(count, bool) or not 1 <= count <= TB_VOL_NORM_MAX_FEATURES:
        return False
    if not isinstance(feature, (list, tuple)) or len(feature) != TB_VOL_NORM_MAX_FEATURES:
        return False
    if not (isinstance(valid_from, int) and not isinstance(valid_from, bool) and valid_from > 0 and
            isinstance(valid_until, int) and not isinstance(valid_until, bool) and valid_from < valid_until):
        return False
    for i, value in enumerate(feature):
        if i < count:
            if not (_finite(value) and abs(value) <= 1e100):
                return False
        elif value != 0.0:
            return False
    return True


def pattern_equivalent(a, b, tolerance):
    if not (_finite(tolerance) and tolerance >= 0.0 and
            pattern_validate(a) and pattern_validate(b)):
        return False
    if a["regime"] != b["regime"] or a["feature_count"] != b["feature_count"]:
        return False
    return all(abs(a["feature"][i] - b["feature"][i]) <= tolerance
               for i in range(a["feature_count"]))
