"""Independent Python reference for M02.10 cross-instrument mathematics."""
from __future__ import annotations

import math

try:
    from .causal_statistics_reference import (
        cointegration_evaluate, correlation_evaluate,
    )
    from .volatility_normalization_reference import context_active
except ImportError:  # Direct script invocation.
    from causal_statistics_reference import cointegration_evaluate, correlation_evaluate
    from volatility_normalization_reference import context_active

TB_CROSS_INSTRUMENT_ABI = 1
TB_CROSS_MAX_OBS = 2048

TB_CROSS_PRICE_BID = 1
TB_CROSS_PRICE_ASK = 2
TB_CROSS_PRICE_MID = 3
TB_CROSS_PRICE_TRADE = 4

REASON_NONE = 0
REASON_NO_COMMON_TIMESTAMPS = 1 << 0
REASON_CORRELATION_INSUFFICIENT = 1 << 1
REASON_COINTEGRATION_INSUFFICIENT = 1 << 2
REASON_RATIO_INSUFFICIENT = 1 << 3
REASON_PREVIOUS_MISSING = 1 << 4
REASON_MOMENTUM_LOOKBACK_MISSING = 1 << 5
REASON_ALIGNED_GAP = 1 << 6
REASON_ZERO_RATIO_VARIANCE = 1 << 7
REASON_NUMERIC_FAILURE = 1 << 8
REASON_CORRELATION_UNAVAILABLE = 1 << 9
REASON_COINTEGRATION_UNAVAILABLE = 1 << 10


def _finite(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _price_ok(value):
    return _finite(value) and 1e-100 <= value <= 1e100


def _uint(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _frame_ok(minutes):
    return minutes in (1, 5, 15, 30, 60, 240)


def _canonical_zero(value):
    return 0.0 if value == 0.0 else value


def _policy_ok(policy):
    if not isinstance(policy, dict):
        return False
    asof = policy.get("asof")
    valid_until = policy.get("valid_until")
    step = policy.get("step")
    max_staleness = policy.get("max_staleness")
    lookback = policy.get("lookback_bars")
    lags = policy.get("cointegration_lags")
    critical_z = policy.get("critical_z")
    critical_t = policy.get("critical_t")
    limit = policy.get("contradiction_limit")
    if not (_uint(asof) and asof > 0 and _uint(valid_until) and valid_until > asof and
            _uint(step) and step > 0 and _uint(max_staleness) and
            _uint(lookback) and 1 <= lookback <= TB_CROSS_MAX_OBS - 1 and
            _uint(lags) and lags <= 2):
        return False
    if not (_finite(critical_z) and 0.0 < critical_z <= 10.0):
        return False
    if not (_finite(critical_t) and critical_t < 0.0):
        return False
    return _finite(limit) and 0.0 < limit <= 1.0


def _series_ok(series, asof):
    if not isinstance(series, dict):
        return False
    broker = series.get("broker_id")
    instrument = series.get("instrument_id")
    timeframe = series.get("timeframe_minutes")
    kind = series.get("price_kind")
    reference = series.get("reference_price")
    at = series.get("at")
    price = series.get("price")
    n = series.get("n")
    if not (_uint(broker) and broker > 0 and _uint(instrument) and instrument > 0 and
            _uint(timeframe) and _frame_ok(timeframe) and
            _uint(kind) and TB_CROSS_PRICE_BID <= kind <= TB_CROSS_PRICE_TRADE and
            _price_ok(reference) and isinstance(at, (list, tuple)) and
            isinstance(price, (list, tuple)) and _uint(n) and 1 <= n <= TB_CROSS_MAX_OBS and
            len(at) == n and len(price) == n):
        return False
    for i in range(n):
        if not (_uint(at[i]) and at[i] > 0 and at[i] <= asof and _price_ok(price[i])):
            return False
        if i and at[i] <= at[i - 1]:
            return False
    return True


def _find_price(at, price, target):
    lo, hi = 0, len(at)
    while lo < hi:
        mid = lo + (hi - lo) // 2
        if at[mid] < target:
            lo = mid + 1
        else:
            hi = mid
    if lo >= len(at) or at[lo] != target:
        return None
    return price[lo]


def _normalized_log_ratio(price_a, price_b, reference_a, reference_b):
    norm_a = price_a / reference_a
    norm_b = price_b / reference_b
    if not (math.isfinite(norm_a) and norm_a > 0.0 and
            math.isfinite(norm_b) and norm_b > 0.0):
        return None
    try:
        ratio = norm_a / norm_b
    except OverflowError:
        ratio = math.inf
    if math.isfinite(ratio) and ratio > 0.0:
        log_ratio = math.log(ratio)
    else:
        log_a, log_b = math.log(norm_a), math.log(norm_b)
        if not (math.isfinite(log_a) and math.isfinite(log_b)):
            return None
        log_ratio = log_a - log_b
        try:
            ratio = math.exp(log_ratio)
        except OverflowError:
            ratio = math.inf
    if not math.isfinite(log_ratio):
        return None
    return ratio, log_ratio


def _relative_log_ratio(price_a, price_b, base_a, base_b):
    rel_a = price_a / base_a
    rel_b = price_b / base_b
    if not (math.isfinite(rel_a) and rel_a > 0.0 and
            math.isfinite(rel_b) and rel_b > 0.0):
        return None
    try:
        ratio = rel_a / rel_b
    except OverflowError:
        ratio = math.inf
    if math.isfinite(ratio) and ratio > 0.0:
        value = math.log(ratio)
    else:
        log_a, log_b = math.log(rel_a), math.log(rel_b)
        if not (math.isfinite(log_a) and math.isfinite(log_b)):
            return None
        value = log_a - log_b
    return value if math.isfinite(value) else None


def _zero_correlation():
    return {"available": 0, "samples": 0, "reason": 0, "correlation": 0.0,
            "interval_low": 0.0, "interval_high": 0.0,
            "mean_x_return": 0.0, "mean_y_return": 0.0}


def _zero_cointegration():
    return {"available": 0, "cointegrated": 0, "samples": 0, "lags": 0,
            "reason": 0, "alpha": 0.0, "beta": 0.0, "r2": 0.0,
            "residual_sd": 0.0, "spread_last": 0.0, "spread_z": 0.0,
            "adf_x": 0.0, "adf_y": 0.0, "adf_residual": 0.0}


def _empty_result():
    return {
        "available": 0, "reason": 0, "broker_id": 0,
        "instrument_a": 0, "instrument_b": 0, "timeframe_minutes": 0,
        "price_kind": 0, "origin": 0, "valid_from": 0, "valid_until": 0,
        "matched_observations": 0, "unmatched_a": 0, "unmatched_b": 0,
        "aligned_consecutive": 0, "synchronized_latest": 0,
        "volatility_regime_a": 0, "volatility_regime_b": 0,
        "returns_available": 0, "momentum_available": 0,
        "divergence_available": 0, "mean_reversion_available": 0,
        "contradiction_available": 0, "contradiction": 0,
        "normalized_price_a": 0.0, "normalized_price_b": 0.0,
        "normalized_price_ratio": 0.0, "log_normalized_price_ratio": 0.0,
        "raw_price_ratio": 0.0, "return_a": 0.0, "return_b": 0.0,
        "normalized_return_a": 0.0, "normalized_return_b": 0.0,
        "momentum_a": 0.0, "momentum_b": 0.0, "relative_momentum": 0.0,
        "ratio_mean": 0.0, "ratio_sd": 0.0,
        "volatility_scaled_divergence": 0.0, "mean_reversion_z": 0.0,
        "contradiction_score": 0.0,
        "correlation": _zero_correlation(),
        "cointegration": _zero_cointegration(),
    }


def pair_evaluate(a, b, policy):
    if not _policy_ok(policy) or not _series_ok(a, policy["asof"]) or not _series_ok(b, policy["asof"]):
        return None
    if (a["broker_id"] != b["broker_id"] or
            a["instrument_id"] == b["instrument_id"] or
            a["timeframe_minutes"] != b["timeframe_minutes"] or
            a["price_kind"] != b["price_kind"]):
        return None

    m_at, m_a, m_b = [], [], []
    i = j = 0
    last_raw_a = last_raw_b = 0.0
    while i < a["n"] and j < b["n"]:
        if a["at"][i] == b["at"][j]:
            m_at.append(a["at"][i])
            m_a.append(a["price"][i])
            m_b.append(b["price"][j])
            last_raw_a = a["price"][i]
            last_raw_b = b["price"][j]
            i += 1
            j += 1
        elif a["at"][i] < b["at"][j]:
            i += 1
        else:
            j += 1

    out = _empty_result()
    matched = len(m_at)
    out.update(broker_id=a["broker_id"], instrument_a=a["instrument_id"],
               instrument_b=b["instrument_id"],
               timeframe_minutes=a["timeframe_minutes"],
               price_kind=a["price_kind"], matched_observations=matched,
               unmatched_a=a["n"] - matched, unmatched_b=b["n"] - matched)
    if not matched:
        out["reason"] = REASON_NO_COMMON_TIMESTAMPS
        return out

    origin = m_at[-1]
    if policy["asof"] - origin > policy["max_staleness"]:
        return None
    va, vb = a["volatility"], b["volatility"]
    if (not context_active(va, origin) or not context_active(vb, origin) or
            va["at"] != origin or vb["at"] != origin or
            va["step"] != policy["step"] or vb["step"] != policy["step"]):
        return None
    valid_until = min(policy["valid_until"], va["valid_until"], vb["valid_until"])
    if valid_until <= policy["asof"]:
        return None

    out.update(origin=origin, valid_from=origin, valid_until=valid_until,
               aligned_consecutive=int(all(m_at[k] - m_at[k - 1] == policy["step"]
                                           for k in range(1, matched))),
               synchronized_latest=int(a["at"][-1] == origin and b["at"][-1] == origin),
               volatility_regime_a=va["regime"], volatility_regime_b=vb["regime"])

    pair = _normalized_log_ratio(last_raw_a, last_raw_b,
                                 a["reference_price"], b["reference_price"])
    if pair is None:
        return None
    normalized_ratio, log_ratio = pair
    norm_a = last_raw_a / a["reference_price"]
    norm_b = last_raw_b / b["reference_price"]
    raw_ratio = last_raw_a / last_raw_b
    if not (math.isfinite(norm_a) and norm_a > 0.0 and
            math.isfinite(norm_b) and norm_b > 0.0 and
            math.isfinite(normalized_ratio) and normalized_ratio > 0.0 and
            math.isfinite(raw_ratio) and math.isfinite(log_ratio)):
        return None
    out.update(available=1, normalized_price_a=norm_a, normalized_price_b=norm_b,
               normalized_price_ratio=normalized_ratio,
               log_normalized_price_ratio=_canonical_zero(log_ratio),
               raw_price_ratio=raw_ratio)

    if origin > policy["step"]:
        previous = origin - policy["step"]
        pa_prev = _find_price(a["at"], a["price"], previous)
        pb_prev = _find_price(b["at"], b["price"], previous)
        if pa_prev is not None and pb_prev is not None:
            ra = math.log(last_raw_a / pa_prev)
            rb = math.log(last_raw_b / pb_prev)
            nra = ra / va["ewma_volatility"]
            nrb = rb / vb["ewma_volatility"]
            if all(math.isfinite(v) for v in (ra, rb, nra, nrb)):
                out.update(return_a=_canonical_zero(ra), return_b=_canonical_zero(rb),
                           normalized_return_a=_canonical_zero(nra),
                           normalized_return_b=_canonical_zero(nrb), returns_available=1)
            else:
                out["reason"] |= REASON_NUMERIC_FAILURE
        else:
            out["reason"] |= REASON_PREVIOUS_MISSING
    else:
        out["reason"] |= REASON_PREVIOUS_MISSING

    lookback = policy["lookback_bars"]
    if lookback <= origin // policy["step"]:
        target = origin - lookback * policy["step"]
        pa_lb = _find_price(a["at"], a["price"], target)
        pb_lb = _find_price(b["at"], b["price"], target)
        if pa_lb is not None and pb_lb is not None:
            ma = math.log(last_raw_a / pa_lb) / (va["ewma_volatility"] * math.sqrt(lookback))
            mb = math.log(last_raw_b / pb_lb) / (vb["ewma_volatility"] * math.sqrt(lookback))
            relative = ma - mb
            if all(math.isfinite(v) for v in (ma, mb, relative)):
                out.update(momentum_a=_canonical_zero(ma), momentum_b=_canonical_zero(mb),
                           relative_momentum=_canonical_zero(relative), momentum_available=1)
            else:
                out["reason"] |= REASON_NUMERIC_FAILURE
        else:
            out["reason"] |= REASON_MOMENTUM_LOOKBACK_MISSING
    else:
        out["reason"] |= REASON_MOMENTUM_LOOKBACK_MISSING

    if matched >= 20:
        if out["aligned_consecutive"]:
            base_pair = _normalized_log_ratio(m_a[0], m_b[0],
                                              a["reference_price"],
                                              b["reference_price"])
            ok = base_pair is not None
            values = []
            if ok:
                for k in range(matched):
                    value = _relative_log_ratio(m_a[k], m_b[k], m_a[0], m_b[0])
                    if value is None:
                        ok = False
                        break
                    values.append(value)
            mean_delta = sum(values) / matched if ok else 0.0
            squares = sum((value - mean_delta) ** 2 for value in values) if ok else 0.0
            sd = math.sqrt(squares / (matched - 1)) if ok else 0.0
            mean = base_pair[1] + mean_delta if ok else 0.0
            if not ok or not math.isfinite(mean) or not math.isfinite(mean_delta) or not math.isfinite(sd):
                out["reason"] |= REASON_NUMERIC_FAILURE
            elif not sd > 0.0:
                out["reason"] |= REASON_ZERO_RATIO_VARIANCE
            else:
                last = values[-1]
                divergence = (last - mean_delta) / sd
                if math.isfinite(last) and math.isfinite(divergence):
                    out.update(ratio_mean=_canonical_zero(mean), ratio_sd=sd,
                               volatility_scaled_divergence=_canonical_zero(divergence),
                               divergence_available=1)
                else:
                    out["reason"] |= REASON_NUMERIC_FAILURE
        else:
            out["reason"] |= REASON_ALIGNED_GAP
    else:
        out["reason"] |= REASON_RATIO_INSUFFICIENT

    if matched >= 20:
        if out["aligned_consecutive"]:
            corr = correlation_evaluate(m_at, m_a, m_b, policy["asof"],
                                        policy["step"], policy["critical_z"])
            if corr is not None:
                out["correlation"] = corr
            if corr is None or not corr["available"]:
                out["reason"] |= REASON_CORRELATION_UNAVAILABLE
        else:
            out["reason"] |= REASON_ALIGNED_GAP
    else:
        out["reason"] |= REASON_CORRELATION_INSUFFICIENT

    if matched >= 40:
        if out["aligned_consecutive"]:
            coint = cointegration_evaluate(m_at, m_a, m_b, policy["asof"],
                                           policy["step"], policy["cointegration_lags"],
                                           policy["critical_t"])
            if coint is not None:
                out["cointegration"] = coint
            if coint is None or not coint["available"]:
                out["reason"] |= REASON_COINTEGRATION_UNAVAILABLE
            elif (coint["cointegrated"] and coint["residual_sd"] > 0.0 and
                  math.isfinite(coint["spread_z"])):
                value = -coint["spread_z"]
                if math.isfinite(value):
                    out.update(mean_reversion_available=1,
                               mean_reversion_z=_canonical_zero(value))
                else:
                    out["reason"] |= REASON_NUMERIC_FAILURE
        else:
            out["reason"] |= REASON_ALIGNED_GAP
    else:
        out["reason"] |= REASON_COINTEGRATION_INSUFFICIENT

    if out["returns_available"] and out["divergence_available"]:
        a_value = max(-3.0, min(3.0, out["normalized_return_a"]))
        b_value = max(-3.0, min(3.0, out["normalized_return_b"]))
        directional = 0.0
        if (a_value > 0.0 and b_value < 0.0) or (a_value < 0.0 and b_value > 0.0):
            directional = min(abs(a_value), abs(b_value)) / 3.0
        ratio_component = min(1.0, abs(out["volatility_scaled_divergence"]) / 3.0)
        score = max(0.0, min(1.0, max(directional, ratio_component)))
        if not math.isfinite(score):
            out["reason"] |= REASON_NUMERIC_FAILURE
        else:
            out.update(contradiction_available=1,
                       contradiction_score=_canonical_zero(score),
                       contradiction=int(score >= policy["contradiction_limit"]))
    return out
