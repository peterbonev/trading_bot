"""Independent Python reference for the M02 causal five-bar pivot state."""
from __future__ import annotations

import math

TB_PIVOT_WINDOW = 5
TB_PIVOT_MAX_HISTORY = 32
UINT64_MAX = (1 << 64) - 1

TB_PIVOT_CONFIRMED = 1
TB_PIVOT_ALTERNATING = 2
TB_PIVOT_REPLACED = 4
TB_PIVOT_GAP_RESET = 8
TB_PIVOT_EVICTED = 16
TB_PIVOT_IGNORED = 32


def _price(value: float) -> bool:
    return math.isfinite(value) and 1e-100 <= value <= 1e100


def _valid_bar(asof: int, t: int, o: float, h: float, l: float, c: float) -> bool:
    return (t > 0 and t <= asof and _price(o) and _price(h) and
            _price(l) and _price(c) and
            l <= min(o, c) and h >= max(o, c))


def _zero_update(event_at: int = 0) -> dict:
    return {
        "ok": False, "flags": 0,
        "pivot": (0.0, 0, 0, 0), "previous": (0.0, 0, 0, 0),
        "previous_valid_from": 0, "previous_valid_until": 0,
        "series_valid_from": 0, "series_valid_until": 0,
        "event_at": event_at, "pivot_count": 0, "series_id": 0,
    }


class CausalPivotReference:
    def __init__(self, step: int = 0):
        self.step = step if step > 0 else 0
        self.last_at = 0
        self.bars: list[tuple[int, float, float]] = []
        self.used = 0
        self.resets = 0
        self.confirmations = 0
        self.replacements = 0
        self.pivots: list[tuple[float, int, int, int]] = []
        self.series_id = 1 if self.step else 0

    @property
    def pivot_count(self) -> int:
        return len(self.pivots)

    def _series_start(self) -> int:
        return self.pivots[0][2] if self.pivots else 0

    def push(self, asof: int, t: int, o: float, h: float, l: float, c: float) -> dict:
        if not self.step or not _valid_bar(asof, t, o, h, l, c):
            return _zero_update()
        if self.last_at and t <= self.last_at:
            return _zero_update()
        gap = bool(self.last_at and t - self.last_at != self.step)
        if gap and self.series_id == UINT64_MAX:
            return _zero_update()
        update = _zero_update(t)
        update["ok"] = True
        old_start = self._series_start()
        old_count = self.pivot_count
        if gap:
            self.pivots.clear()
            self.bars.clear()
            self.used = 0
            self.series_id += 1
            self.resets += 1
            update["flags"] |= TB_PIVOT_GAP_RESET
            update["series_valid_from"] = old_start
            update["series_valid_until"] = t if old_count else 0
        self.last_at = t
        if self.used == TB_PIVOT_WINDOW:
            self.bars = self.bars[1:]
            self.used -= 1
        self.bars.append((t, h, l))
        self.used += 1
        if self.used == TB_PIVOT_WINDOW:
            center = self.bars[2]
            others = [item for index, item in enumerate(self.bars) if index != 2]
            high = all(center[1] > item[1] for item in others)
            low = all(center[2] < item[2] for item in others)
            if high != low:
                polarity = 1 if high else -1
                price = center[1] if high else center[2]
                candidate = (price, center[0], t, polarity)
                if not self.pivots or self.pivots[-1][3] != polarity:
                    if len(self.pivots) == TB_PIVOT_MAX_HISTORY:
                        evicted = self.pivots.pop(0)
                        update["flags"] |= TB_PIVOT_EVICTED
                        update["previous"] = evicted
                        update["previous_valid_from"] = evicted[2]
                        update["previous_valid_until"] = 0
                    self.pivots.append(candidate)
                    self.confirmations += 1
                    update["flags"] |= TB_PIVOT_CONFIRMED | TB_PIVOT_ALTERNATING
                    update["pivot"] = candidate
                else:
                    last = self.pivots[-1]
                    advance = polarity * (candidate[0] - last[0])
                    if advance > 0:
                        update["flags"] |= TB_PIVOT_CONFIRMED | TB_PIVOT_REPLACED
                        update["previous"] = last
                        update["previous_valid_from"] = last[2]
                        update["previous_valid_until"] = t
                        update["pivot"] = candidate
                        self.pivots[-1] = candidate
                        self.confirmations += 1
                        self.replacements += 1
                    else:
                        update["flags"] |= TB_PIVOT_IGNORED
        if not (update["flags"] & TB_PIVOT_GAP_RESET):
            update["series_valid_from"] = self._series_start()
        update["pivot_count"] = self.pivot_count
        update["series_id"] = self.series_id
        return update

    def copy(self, asof: int, cap: int):
        required = 0
        if not self.step or self.pivot_count > TB_PIVOT_MAX_HISTORY:
            return False, 0, None
        if self.last_at and asof < self.last_at:
            return False, 0, None
        required = self.pivot_count
        if required == 0:
            return True, 0, []
        if cap < required:
            return False, required, None
        return True, required, list(self.pivots)

