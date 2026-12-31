"""straddle18.py replayed on bid/ask ticks (shadow only, no order authority).

Sixty seconds before each release: a buy stop and a sell stop `offset` bps from
the mid price; the first touched cancels the other. A stop order fills at the
ask (buy) or bid (sell) of the first tick at or after touch + latency; the loss
stop (10 bps from the fill) the same way; the target is a limit at its level.
Results are after the recorded spread, before commission. 60 minutes at most.

A release is used only if a tick exists in the minute before the orders go in,
so files that hold just the minutes around releases (fetch_ticks.py) work.

Usage: python ticks18.py --news CSV --ticks CSV [CSV ...] [--utc-offset-hours 2]
"""
import argparse
import itertools
import json

import numpy as np
import pandas as pd

from news18 import releases

OFFSETS, TARGETS, LATENCIES = (3, 5, 8), (10, 15, 20), (0.0, 0.3, 1.0)
STOP, LEAD, HOLD = 10, 60, 3600


def one(t, bid, ask, when, offset, target, latency):
    """(net bps, slippage bps) or None. t in seconds, sorted."""
    start = np.searchsorted(t, when - LEAD)
    end = np.searchsorted(t, when - LEAD + HOLD + LEAD)
    if start == 0 or end - start < 100 or t[start - 1] < when - 2 * LEAD:
        return None
    reference = (bid[start - 1] + ask[start - 1]) / 2
    bp = reference * 1e-4
    up, down = reference + offset * bp, reference - offset * bp
    hit = np.flatnonzero((ask[start:end] >= up) | (bid[start:end] <= down))
    if not len(hit):
        return None
    k = start + hit[0]
    side = 1 if ask[k] >= up else -1
    k = min(np.searchsorted(t, t[k] + latency), end - 1)
    entry = ask[k] if side > 0 else bid[k]
    slip = side * (entry - (up if side > 0 else down)) / bp
    out_price = bid if side > 0 else ask
    move = side * (out_price[k + 1:end] - entry) / bp
    stopped = np.flatnonzero(move <= -STOP)
    reached = np.flatnonzero(move >= target)
    s = stopped[0] if len(stopped) else 10 ** 9
    g = reached[0] if len(reached) else 10 ** 9
    if g < s:
        return float(target), float(slip)
    if s < 10 ** 9:
        j = min(np.searchsorted(t, t[k + 1 + s] + latency), end - 1)
        return float(side * (out_price[j] - entry) / bp), float(slip)
    return float(move[-1]) if len(move) else 0.0, float(slip)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--news", required=True)
    parser.add_argument("--ticks", required=True, nargs="+")
    parser.add_argument("--utc-offset-hours", type=float, default=0.0)
    parser.add_argument("--currencies", nargs="+", default=["EUR", "USD"])
    a = parser.parse_args()
    f = pd.concat([pd.read_csv(path) for path in a.ticks]).sort_values("DateTime", kind="stable")
    stamp = pd.to_datetime(f["DateTime"], format="%Y%m%d %H:%M:%S.%f")
    t = stamp.values.astype("datetime64[ms]").astype(np.int64) / 1000 - 3600 * a.utc_offset_hours
    bid, ask = f["Bid"].to_numpy(float), f["Ask"].to_numpy(float)
    news = pd.read_csv(a.news, dtype=str, keep_default_na=False)
    events = releases(news[news["Currency"].isin(a.currencies)])
    inside = [int(w.astype("datetime64[s]").astype(np.int64)) for w in sorted(events)]
    fresh = lambda w: t[max(np.searchsorted(t, w - LEAD) - 1, 0)] >= w - 2 * LEAD
    inside = [w for w in inside if t[0] + LEAD < w < t[-1] - HOLD + 120 and fresh(w)]
    # Timestamp check: price range in the release minute against ten minutes before.
    def width(x):
        lo, hi = np.searchsorted(t, x), np.searchsorted(t, x + 60)
        return 1e4 * (bid[lo:hi].max() - bid[lo:hi].min()) / bid[lo] if hi > lo else np.nan
    spread = lambda lead: float(np.nanmedian([1e4 * (ask[i] - bid[i]) / bid[i]
                                              for i in (np.searchsorted(t, w + lead) for w in inside)]))
    report = {"releases": len(inside),
              "range_bps_release_minute": round(float(np.nanmean([width(w) for w in inside])), 2),
              "range_bps_10_minutes_before": round(float(np.nanmean([width(w - 600) for w in inside])), 2),
              "median_spread_bps": {"60s_before": round(spread(-60), 2), "1s_after": round(spread(1), 2)},
              "variants": []}
    for offset, target, latency in itertools.product(OFFSETS, TARGETS, LATENCIES):
        q = np.array([x for x in (one(t, bid, ask, w, offset, target, latency) for w in inside) if x])
        report["variants"].append({"offset": offset, "target": target, "latency_s": latency,
                                   "trades": len(q), "net_bps": round(float(q[:, 0].mean()), 2),
                                   "win": round(float((q[:, 0] > 0).mean()), 2),
                                   "entry_slippage_bps": round(float(q[:, 1].mean()), 2)})
    print(json.dumps(report))


if __name__ == "__main__":
    main()
