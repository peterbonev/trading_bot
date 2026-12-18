"""Independent offline reference for M02 Fibonacci/XABCD geometry."""
from __future__ import annotations

import math

HARMONIC_SPECS = (
    ("gartley", ((.618, .618), (.382, .886), (1.13, 1.618), (.786, .786))),
    ("bat", ((.382, .5), (.382, .886), (1.618, 2.618), (.886, .886))),
    ("butterfly", ((.786, .786), (.382, .886), (1.618, 2.618), (1.27, 1.27))),
    ("crab", ((.382, .618), (.382, .886), (2.618, 3.618), (1.618, 1.618))),
    ("deep_crab", ((.886, .886), (.382, .886), (2., 3.618), (1.618, 1.618))),
    ("alternate_bat", ((.382, .382), (.382, .886), (2., 3.618), (1.13, 1.13))),
)


def _sign(value: float) -> int:
    return (value > 0) - (value < 0)


def _point_ok(price: float, at: int) -> bool:
    return math.isfinite(price) and price > 0 and at > 0


def harmonic_evaluate(points, tolerance: float, valid_until: int):
    if len(points) != 5 or not math.isfinite(tolerance) or not 0 <= tolerance <= .25:
        return None
    prices = [p[0] for p in points]
    times = [p[1] for p in points]
    if any(not _point_ok(price, at) for price, at in points) or valid_until <= times[-1]:
        return None
    if any(times[i] >= times[i + 1] for i in range(4)):
        return None
    legs = [prices[i + 1] - prices[i] for i in range(4)]
    direction = _sign(legs[0])
    if not direction:
        return None
    if any(_sign(legs[i]) != direction * (-1 if i & 1 else 1) for i in range(4)):
        return None
    if direction * (prices[3] - prices[1]) > 0 or direction * (prices[4] - prices[2]) >= 0:
        return None
    ratios = (
        abs(legs[1] / legs[0]), abs(legs[2] / legs[1]),
        abs(legs[3] / legs[2]), abs((prices[4] - prices[1]) / legs[0]),
    )
    mask = 0
    d_vs_x = direction * (prices[4] - prices[0])
    for index, (_, bands) in enumerate(HARMONIC_SPECS):
        if not all(lo * (1 - tolerance) <= ratio <= hi * (1 + tolerance)
                   for ratio, (lo, hi) in zip(ratios, bands)):
            continue
        if bands[3][0] < 1 and d_vs_x <= 0:
            continue
        if bands[3][0] >= 1 and d_vs_x >= 0:
            continue
        mask |= 1 << index
    if not mask:
        return None
    return {"mask": mask, "direction": direction, "ratios": ratios,
            "valid_from": times[-1], "valid_until": valid_until}


def harmonic_equivalent(left, right, tolerance: float) -> bool:
    if not math.isfinite(tolerance) or tolerance < 0 or left is None or right is None:
        return False
    if not left.get("mask") or left.get("mask") != right.get("mask"):
        return False
    if left.get("direction") not in (-1, 1) or left.get("direction") != right.get("direction"):
        return False
    if left["valid_from"] >= left["valid_until"] or right["valid_from"] >= right["valid_until"]:
        return False
    return all(math.isfinite(a) and math.isfinite(b) and a > 0 and b > 0 and abs(a - b) <= tolerance
               for a, b in zip(left["ratios"], right["ratios"]))


def _fib(origin, terminus, ratio: float, valid_until: int, extension: bool):
    op, oat = origin
    tp, tat = terminus
    if not (_point_ok(op, oat) and _point_ok(tp, tat)):
        return None
    if oat >= tat or valid_until <= tat or op == tp or not math.isfinite(ratio):
        return None
    if extension:
        if ratio < 1:
            return None
        level = op + ratio * (tp - op)
    else:
        if not 0 <= ratio <= 1:
            return None
        level = tp + ratio * (op - tp)
    if not math.isfinite(level) or level <= 0:
        return None
    return {"direction": 1 if tp > op else -1, "level": level,
            "ratio": ratio, "valid_from": tat, "valid_until": valid_until}


def fib_retracement(origin, terminus, ratio: float, valid_until: int):
    return _fib(origin, terminus, ratio, valid_until, False)


def fib_extension(origin, terminus, ratio: float, valid_until: int):
    return _fib(origin, terminus, ratio, valid_until, True)
