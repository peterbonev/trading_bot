"""Independent Python reference for the M02.7 strategy ontology ABI."""
from __future__ import annotations

import math
import struct

TB_SO_FIB_RETRACEMENT = 1
TB_SO_FIB_EXTENSION = 2
TB_SO_ELLIOTT_IMPULSE = 1
TB_SO_HARMONIC_ALL = (1 << 6) - 1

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
