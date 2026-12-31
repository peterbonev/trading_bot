"""Orders on both sides before a scheduled release (shadow only, no order authority).

One minute before every high-impact release with a forecast: a buy stop and a
sell stop 3, 5 or 8 bps from the last close; the first one touched cancels the
other. Target 10, 15 or 20 bps from the entry; stop back at the last close or
10 bps from the entry; 60 minutes at most. All 18 variants are reported.
On 1-minute bars the order of prices inside a bar is unknown, so: both sides
touched in the trigger minute counts as a stopped-out loss; a stop touched in
the trigger minute is taken before a target. Fills are at the order level,
which a real fill during a release will be worse than, so every variant is also
run with the entry moved half-way and all the way from the level to the trigger
minute's extreme (exits then start the next minute). --raw2025 takes an unfilled
M1 file of a year not used to look for this effect.

Usage: python straddle18.py --news CSV --y2022 F --y2023 F --y2024 F --raw2025 F
"""
import argparse
import itertools
import json

import numpy as np
import pandas as pd

from news18 import minutes, releases, summary

OFFSETS, TARGETS, STOPS = (3, 5, 8), (10, 15, 20), ("reference", 10)
HOLD = 60


def one(ohlc, at, offset, target, stop, slip=0.0):
    """Gross bps of the pair of orders placed at close of bar at-1, or None if neither fills.

    slip is the share of the way from the order level to the trigger minute's extreme."""
    reference = ohlc[at - 1, 3]
    bp = reference * 1e-4
    for i in range(at, at + HOLD):
        open_, high, low, _ = ohlc[i]
        up, down = high >= reference + offset * bp, low <= reference - offset * bp
        if up or down:
            break
    else:
        return None
    lose = offset if stop == "reference" else stop
    if up and down:
        return -float(lose)
    side = 1 if up else -1
    level = reference + side * offset * bp
    entry = open_ if side * (open_ - level) > 0 else level
    if slip:
        entry = level + slip * ((high if side > 0 else low) - level)
    stop_at = reference if stop == "reference" else entry - side * stop * bp
    target_at = entry + side * target * bp
    for j in range(i + 1 if slip else i, at + HOLD):
        open_, high, low, close = ohlc[j]
        worst, best = (low, high) if side > 0 else (high, low)
        if side * (worst - stop_at) <= 0:
            price = open_ if j > i and side * (open_ - stop_at) < 0 else stop_at
        elif side * (best - target_at) >= 0:
            price = target_at
        elif j == at + HOLD - 1:
            price = close
        else:
            continue
        return float(side * (price - entry) / bp)
    return float(side * (ohlc[at + HOLD - 1, 3] - entry) / bp)  # triggered in the last minute


def raw_minutes(path):
    """(times, ohlc, real) of a headerless unfilled M1 file."""
    f = pd.read_csv(path, header=None, usecols=range(5), names=["t", "o", "h", "l", "c"])
    t = pd.to_datetime(f["t"], utc=True).dt.tz_localize(None).values.astype("datetime64[s]")
    return t, f[["o", "h", "l", "c"]].to_numpy(float), np.ones(len(f), bool)


def trades(events, t, ohlc, real, offset, target, stop, slip=0.0):
    out = []
    for when in sorted(events):
        i = np.searchsorted(t, when)
        if i == 0 or i + HOLD >= len(t) or t[i] != when or not (real[i - 1] and real[i]):
            continue
        gross = one(ohlc, i, offset, target, stop, slip)
        if gross is not None:
            out.append((gross, when.astype("datetime64[D]").astype(int)))
    return np.array(out, float).reshape(-1, 2)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    for flag in ("news", "y2022", "y2023", "y2024", "raw2025"):
        parser.add_argument("--" + flag, required=True)
    a = parser.parse_args()
    events = releases(pd.read_csv(a.news, dtype=str, keep_default_na=False))
    data = {y: minutes(path) for y, path in (("2022", a.y2022), ("2023", a.y2023), ("2024", a.y2024))}
    data["2025"] = raw_minutes(a.raw2025)
    print(json.dumps([{"offset": o, "target": g, "stop": s, "slip": slip,
                       "years": {y: summary(trades(events, *d, o, g, s, slip)) for y, d in data.items()}}
                      for slip in (0.0, 0.5, 1.0) for o, g, s in itertools.product(OFFSETS, TARGETS, STOPS)]))


if __name__ == "__main__":
    main()
