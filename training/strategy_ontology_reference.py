"""Independent Python reference for the M02.7 strategy ontology ABI."""
from __future__ import annotations

import math
import struct

TB_SO_FIB_RETRACEMENT = 1
TB_SO_FIB_EXTENSION = 2
TB_SO_ELLIOTT_IMPULSE = 1
TB_SO_HARMONIC_ALL = (1 << 6) - 1
TB_SO_MAX_PARAMS = 8
TB_SO_DEDUP_MAX = 128
TB_STRATEGY_CROSS_ABI = 1
TB_SO_CROSS_DOMAIN = 2
TB_SO_CROSS_MAX_PARAMS = 6
TB_SO_VOL_LOW = 1
TB_SO_VOL_NORMAL = 2
TB_SO_VOL_HIGH = 4
TB_SO_CORR_RELATION = 1
TB_SO_COINT_MEAN_REVERSION = 1
TB_SO_CROSS_RATIO = 1

FAMILY_NAMES = {
    1: "fibonacci", 2: "harmonic", 3: "elliott", 4: "ma", 5: "macd",
    6: "rsi", 7: "momentum", 8: "bollinger", 9: "atr_ewma", 10: "trend",
    11: "reversal", 12: "breakout", 13: "mean_reversion", 14: "correlation",
    15: "cointegration",
}
FRAME_INDEX = {1: 0, 5: 1, 15: 2, 30: 3, 60: 4, 240: 5}


def family_name(family: int):
    return FAMILY_NAMES.get(family)


def frame_index(minutes: int):
    return FRAME_INDEX.get(minutes)


def _finite(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def validate(descriptor: dict) -> bool:
    family = descriptor["family"]
    variant = descriptor["variant_mask"]
    if family not in FAMILY_NAMES:
        return False
    if not descriptor["broker_id"] or not descriptor["instrument_id"]:
        return False
    if not descriptor["evidence_id"] or frame_index(descriptor["timeframe_minutes"]) is None:
        return False
    if descriptor["polarity"] not in (-1, 0, 1):
        return False
    if family in (2, 3) and descriptor["polarity"] == 0:
        return False
    if family == 1 and variant not in (TB_SO_FIB_RETRACEMENT, TB_SO_FIB_EXTENSION):
        return False
    if family == 2 and (variant == 0 or variant & ~TB_SO_HARMONIC_ALL):
        return False
    if family == 3 and variant != TB_SO_ELLIOTT_IMPULSE:
        return False
    count = descriptor["parameter_count"]
    if not isinstance(count, int) or isinstance(count, bool) or not 0 <= count <= 8:
        return False
    if descriptor["valid_from"] <= 0 or descriptor["valid_from"] >= descriptor["valid_until"]:
        return False
    params = descriptor["parameter"]
    if len(params) != 8:
        return False
    for index, value in enumerate(params):
        if index < count:
            if not _finite(value):
                return False
        elif value != 0.0:
            return False
    return True


def active(descriptor: dict, asof: int) -> bool:
    return validate(descriptor) and descriptor["valid_from"] <= asof < descriptor["valid_until"]


def intersects(a: dict, b: dict) -> bool:
    return (validate(a) and validate(b) and
            a["valid_from"] < b["valid_until"] and b["valid_from"] < a["valid_until"])


def equivalent(a: dict, b: dict, tolerance: float) -> bool:
    if not validate(a) or not validate(b) or not _finite(tolerance) or not 0 <= tolerance <= .25:
        return False
    for key in ("family", "variant_mask", "broker_id", "instrument_id",
                "timeframe_minutes", "polarity", "parameter_count"):
        if a[key] != b[key]:
            return False
    return all(abs(a["parameter"][i] - b["parameter"][i]) <= tolerance
               for i in range(a["parameter_count"]))


def _fnv1a(data: bytes, basis: int, reverse: bool = False) -> int:
    value = basis
    sequence = reversed(data) if reverse else data
    for byte in sequence:
        value ^= byte
        value = (value * 1099511628211) & ((1 << 64) - 1)
    return value


def identity(descriptor: dict):
    if not validate(descriptor):
        return None
    fields = [
        1, descriptor["family"], descriptor["variant_mask"],
        descriptor["broker_id"], descriptor["instrument_id"],
        descriptor["timeframe_minutes"], descriptor["polarity"] & ((1 << 64) - 1),
        descriptor["parameter_count"],
    ]
    canonical = b"".join(struct.pack("<Q", value) for value in fields)
    for index in range(8):
        if index < descriptor["parameter_count"] and descriptor["parameter"][index] != 0.0:
            bits = struct.unpack("<Q", struct.pack("<d", descriptor["parameter"][index]))[0]
        else:
            bits = 0
        canonical += struct.pack("<Q", bits)
    return (_fnv1a(canonical, 14695981039346656037),
            _fnv1a(canonical, 0x9e3779b97f4a7c15, reverse=True))


def deduplicate(descriptors, asof: int, tolerance: float, cap: int):
    if not _finite(tolerance) or not 0 <= tolerance <= .25:
        return False, 0, None
    if len(descriptors) > 128:
        return False, 0, None
    if not descriptors:
        return True, 0, []
    if not all(active(item, asof) for item in descriptors):
        return False, 0, None
    unique = []
    for item in descriptors:
        if not any(equivalent(item, prior, tolerance) for prior in unique):
            unique.append(item)
    if cap < len(unique):
        return False, len(unique), None
    return True, len(unique), unique


def _sign(value):
    return (value > 0) - (value < 0)


def _vol_pattern_ok(pattern):
    if not isinstance(pattern, dict) or pattern.get("regime") not in (0, 1, 2):
        return False
    count = pattern.get("feature_count")
    feature = pattern.get("feature")
    valid_from = pattern.get("valid_from")
    valid_until = pattern.get("valid_until")
    if not (isinstance(count, int) and not isinstance(count, bool) and 1 <= count <= 16):
        return False
    if not isinstance(feature, (list, tuple)) or len(feature) != 16:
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


def from_volatility(pattern, broker_id, instrument_id, timeframe_minutes,
                    polarity, evidence_id):
    if (not _vol_pattern_ok(pattern) or pattern["feature_count"] > TB_SO_MAX_PARAMS or
            polarity not in (-1, 0, 1) or not broker_id or not instrument_id or
            not evidence_id or frame_index(timeframe_minutes) is None):
        return None
    variant = {0: TB_SO_VOL_LOW, 1: TB_SO_VOL_NORMAL, 2: TB_SO_VOL_HIGH}[pattern["regime"]]
    params = list(pattern["feature"][:pattern["feature_count"]]) + [0.0] * (
        TB_SO_MAX_PARAMS - pattern["feature_count"])
    descriptor = {
        "broker_id": broker_id, "instrument_id": instrument_id,
        "family": 9, "variant_mask": variant,
        "timeframe_minutes": timeframe_minutes, "polarity": polarity,
        "parameter_count": pattern["feature_count"], "parameter": params,
        "valid_from": pattern["valid_from"], "valid_until": pattern["valid_until"],
        "evidence_id": evidence_id,
    }
    return descriptor if validate(descriptor) else None


def cross_validate(cross):
    if not isinstance(cross, dict):
        return False
    broker = cross.get("broker_id")
    inst_a = cross.get("instrument_a")
    inst_b = cross.get("instrument_b")
    family = cross.get("family")
    variant = cross.get("variant_mask")
    timeframe = cross.get("timeframe_minutes")
    polarity = cross.get("polarity")
    count = cross.get("parameter_count")
    params = cross.get("parameter")
    valid_from = cross.get("valid_from")
    valid_until = cross.get("valid_until")
    evidence = cross.get("evidence_id")
    if not (isinstance(broker, int) and broker > 0 and
            isinstance(inst_a, int) and inst_a > 0 and
            isinstance(inst_b, int) and inst_b > 0 and inst_a != inst_b and
            isinstance(evidence, int) and evidence > 0 and
            isinstance(timeframe, int) and frame_index(timeframe) is not None and
            polarity in (-1, 0, 1) and
            isinstance(valid_from, int) and isinstance(valid_until, int) and
            0 < valid_from < valid_until):
        return False
    if not isinstance(params, (list, tuple)) or len(params) != TB_SO_CROSS_MAX_PARAMS:
        return False
    expected = {14: (TB_SO_CORR_RELATION, 3),
                15: (TB_SO_COINT_MEAN_REVERSION, 5),
                9: (TB_SO_CROSS_RATIO, 4)}.get(family)
    if expected is None or variant != expected[0] or count != expected[1]:
        return False
    for i, value in enumerate(params):
        if i < count:
            if not _finite(value):
                return False
        elif value != 0.0:
            return False
    if family == 14:
        corr, low, high = params[0], params[1], params[2]
        if not (-1.0 <= corr <= 1.0 and -1.0 <= low <= 1.0 and
                -1.0 <= high <= 1.0 and low <= corr <= high):
            return False
    elif family == 15:
        if not (0.0 <= params[2] <= 1.0):
            return False
    elif not params[1] > 0.0:
        return False
    return True


def cross_active(cross, asof):
    return (cross_validate(cross) and isinstance(asof, int) and
            cross["valid_from"] <= asof < cross["valid_until"])


def cross_equivalent(a, b, tolerance):
    if (not cross_validate(a) or not cross_validate(b) or
            not _finite(tolerance) or not 0.0 <= tolerance <= 0.25):
        return False
    for key in ("family", "variant_mask", "broker_id", "instrument_a",
                "instrument_b", "timeframe_minutes", "polarity", "parameter_count"):
        if a[key] != b[key]:
            return False
    return all(abs(a["parameter"][i] - b["parameter"][i]) <= tolerance
               for i in range(a["parameter_count"]))


def cross_identity(cross):
    if not cross_validate(cross):
        return None
    fields = [
        TB_STRATEGY_CROSS_ABI, TB_SO_CROSS_DOMAIN, cross["family"],
        cross["variant_mask"], cross["broker_id"], cross["instrument_a"],
        cross["instrument_b"], cross["timeframe_minutes"],
        cross["polarity"] & ((1 << 64) - 1), cross["parameter_count"],
    ]
    canonical = b"".join(struct.pack("<Q", value) for value in fields)
    for index in range(TB_SO_CROSS_MAX_PARAMS):
        if index < cross["parameter_count"] and cross["parameter"][index] != 0.0:
            bits = struct.unpack("<Q", struct.pack("<d", cross["parameter"][index]))[0]
        else:
            bits = 0
        canonical += struct.pack("<Q", bits)
    return (_fnv1a(canonical, 14695981039346656037),
            _fnv1a(canonical, 0x9e3779b97f4a7c15, reverse=True))


def cross_deduplicate(strategies, asof, tolerance, cap):
    if not _finite(tolerance) or not 0.0 <= tolerance <= 0.25:
        return False, 0, None
    if len(strategies) > TB_SO_DEDUP_MAX:
        return False, 0, None
    if not strategies:
        return True, 0, []
    if not all(cross_active(item, asof) for item in strategies):
        return False, 0, None
    unique = []
    for item in strategies:
        if not any(cross_equivalent(item, prior, tolerance) for prior in unique):
            unique.append(item)
    if cap < len(unique):
        return False, len(unique), None
    return True, len(unique), unique


def _cross_identity_ok(result, evidence_id):
    return (isinstance(result, dict) and result.get("available") == 1 and
            isinstance(evidence_id, int) and evidence_id > 0 and
            bool(result.get("broker_id")) and bool(result.get("instrument_a")) and
            bool(result.get("instrument_b")) and
            result.get("instrument_a") != result.get("instrument_b") and
            frame_index(result.get("timeframe_minutes")) is not None and
            isinstance(result.get("valid_from"), int) and
            isinstance(result.get("valid_until"), int) and
            0 < result["valid_from"] < result["valid_until"])


def _cross_base_descriptor(result, evidence_id, family, variant, polarity, params):
    cross = {
        "broker_id": result["broker_id"], "instrument_a": result["instrument_a"],
        "instrument_b": result["instrument_b"], "family": family,
        "variant_mask": variant, "timeframe_minutes": result["timeframe_minutes"],
        "polarity": polarity, "parameter_count": len(params),
        "parameter": list(params) + [0.0] * (TB_SO_CROSS_MAX_PARAMS - len(params)),
        "valid_from": result["valid_from"], "valid_until": result["valid_until"],
        "evidence_id": evidence_id,
    }
    return cross if cross_validate(cross) else None


def cross_from_correlation(result, evidence_id):
    if not _cross_identity_ok(result, evidence_id):
        return None
    corr = result.get("correlation") or {}
    if corr.get("available") != 1:
        return None
    values = (corr.get("correlation"), corr.get("interval_low"), corr.get("interval_high"))
    if not all(_finite(value) for value in values):
        return None
    return _cross_base_descriptor(result, evidence_id, 14, TB_SO_CORR_RELATION,
                                  _sign(values[0]), values)


def cross_from_cointegration(result, evidence_id):
    if not _cross_identity_ok(result, evidence_id):
        return None
    coint = result.get("cointegration") or {}
    if not (coint.get("available") == 1 and coint.get("cointegrated") == 1 and
            result.get("mean_reversion_available") == 1):
        return None
    beta = coint.get("beta")
    spread_z = coint.get("spread_z")
    r2 = coint.get("r2")
    adf = coint.get("adf_residual")
    mr_z = result.get("mean_reversion_z")
    if not all(_finite(value) for value in (beta, spread_z, r2, adf, mr_z)):
        return None
    return _cross_base_descriptor(result, evidence_id, 15, TB_SO_COINT_MEAN_REVERSION,
                                  _sign(mr_z), (beta, spread_z, r2, adf, mr_z))


def cross_from_ratio(result, evidence_id):
    if not _cross_identity_ok(result, evidence_id):
        return None
    if not (result.get("divergence_available") == 1 and
            result.get("momentum_available") == 1):
        return None
    values = (result.get("log_normalized_price_ratio"), result.get("ratio_sd"),
              result.get("volatility_scaled_divergence"), result.get("relative_momentum"))
    if not all(_finite(value) for value in values) or not values[1] > 0.0:
        return None
    return _cross_base_descriptor(result, evidence_id, 9, TB_SO_CROSS_RATIO,
                                  _sign(values[3]), values)
