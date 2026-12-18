"""Independent Python reference for M02.5 causal Elliott impulse geometry."""
from __future__ import annotations

import math


def _positive(value):
    return math.isfinite(value) and value > 0


def impulse_equivalent(left, right, tolerance):
    if left is None or right is None or not math.isfinite(tolerance) or tolerance < 0:
        return False
    if left["direction"] not in (-1, 1) or left["direction"] != right["direction"]:
        return False
    if left["valid_from"] >= left["valid_until"] or right["valid_from"] >= right["valid_until"]:
        return False
    return all(_positive(a) and _positive(b) and abs(a - b) <= tolerance
               for a, b in zip(left["ratios"], right["ratios"]))


def impulse_evaluate(points, asof, valid_until):
    if len(points) != 6 or asof >= valid_until:
        return None
    for index, (price, at, confirmed, polarity) in enumerate(points):
        if not _positive(price) or at <= 0 or confirmed < at or confirmed > asof or polarity not in (-1, 1):
            return None
        if index and at <= points[index - 1][1]:
            return None
    direction = (points[1][0] > points[0][0]) - (points[1][0] < points[0][0])
    if not direction:
        return None
    if any(polarity != direction * (1 if i & 1 else -1) for i, (_, _, _, polarity) in enumerate(points)):
        return None
    x = [direction * (price - points[0][0]) for price, _, _, _ in points]
    legs = [x[i + 1] - x[i] for i in range(5)]
    if not (legs[0] > 0 and legs[1] < 0 and legs[2] > 0 and legs[3] < 0 and legs[4] > 0):
        return None
    if x[2] <= 0 or x[3] <= x[1] or x[4] <= x[1] or x[5] <= x[3] or legs[2] < min(legs[0], legs[4]):
        return None
    ratios = (-legs[1] / legs[0], legs[2] / legs[0], -legs[3] / legs[2], legs[4] / legs[0])
    if any(not math.isfinite(r) or r <= 0 for r in ratios):
        return None
    valid_from = max(p[2] for p in points)
    if valid_from > asof or valid_from >= valid_until:
        return None
    return {"direction": direction, "ratios": ratios,
            "valid_from": valid_from, "valid_until": valid_until}


def impulse_decompose(pivots, asof, valid_until, max_skip=2, dedup_tolerance=0.0):
    if len(pivots) < 6 or max_skip > 2 or not math.isfinite(dedup_tolerance) or not 0 <= dedup_tolerance <= .25 or asof >= valid_until:
        return None
    if any(not _positive(p[0]) or p[1] <= 0 or p[2] < p[1] or p[2] > asof or p[3] not in (-1, 1) for p in pivots):
        return None
    if any(pivots[i][1] <= pivots[i - 1][1] for i in range(1, len(pivots))):
        return None
    start = max(0, len(pivots) - 16)
    window = min(len(pivots), 16)
    out = []

    def visit(depth, next_start, selected):
        if depth == 6:
            match = impulse_evaluate([pivots[i] for i in selected], asof, valid_until)
            if match is None:
                return
            if any(impulse_equivalent(match, previous["geometry"], dedup_tolerance) for previous in out):
                return
            out.append({"geometry": match, "indices": tuple(selected)})
            return
        stop = min(window, next_start + max_skip + 1)
        for relative in range(next_start, stop):
            absolute = start + relative
            if depth and pivots[absolute][3] == pivots[selected[depth - 1]][3]:
                continue
            selected[depth] = absolute
            visit(depth + 1, relative + 1, selected)

    visit(0, 0, [0] * 6)
    return out
