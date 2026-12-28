"""Descriptive check: is the reference trade worse during a PERSISTENT signal?

Reference trade (DSE.17 BASE): direction of the last 120 one-minute returns,
60 minute horizon, stop 0.5 ATR, target 1 ATR. Nothing is fitted. Only
evidence-ready samples are used, and PERSISTENT is compared with CLEAR.
Samples overlap, so the number of separate events is what limits any claim.

Usage: python eval_veto18.py <corpus.npz>
"""
import sys

import numpy as np

from build_corpus18r import ACTIONS, ASSUMED_COST_BPS, FUT

BASE = [int(np.flatnonzero((ACTIONS == [d, 60, .5, 1.]).all(1))[0]) for d in (1, -1)]
SPLITS = {0: "train", 1: "validation", 2: "test"}


def events(minutes, gap=2 * 1440):
    """Cluster id per sorted origin: a new event after `gap` minutes without the signal."""
    return np.cumsum(np.r_[True, np.diff(minutes) > gap]) - 1 if len(minutes) else minutes


def evaluate(z):
    returns, index = z["bar_return_bps"].astype(np.float64), z["bar_index"]
    total = np.r_[0.0, np.cumsum(returns)]
    short = total[index + 1] - total[index + 1 - 120] < 0
    rows = np.arange(len(index))
    net = z["y"][rows, np.asarray(BASE)[short.astype(int)]] * z["atr"].astype(np.float64)
    path = total[index[:, None] + 1 + np.arange(1, FUT + 1)] - total[index + 1][:, None]
    move = np.maximum(path.max(1), 0) - np.minimum(path.min(1), 0)
    ready = z["evidence_ready"] == 1
    out = {}
    for split, name in SPLITS.items():
        out[name] = {}
        for label, state in (("clear", 1), ("persistent", 3)):
            mask = ready & (z["split"] == split) & (z["state"] == state)
            if not mask.any():
                out[name][label] = {"samples": 0}
                continue
            row = {"samples": int(mask.sum()), "net_bps": float(net[mask].mean()),
                   "gross_bps": float(net[mask].mean() + ASSUMED_COST_BPS),
                   "losing_share": float((net[mask] < 0).mean()),
                   "next_hour_range_bps": float(move[mask].mean())}
            if state == 3:
                ids = events(z["origin"][mask])
                row["events"] = int(ids[-1]) + 1
                row["net_bps_by_event"] = [round(float(net[mask][ids == i].mean()), 2) for i in range(row["events"])]
                row["samples_by_event"] = [int((ids == i).sum()) for i in range(row["events"])]
            out[name][label] = row
    return out


if __name__ == "__main__":
    import json
    print(json.dumps(evaluate(np.load(sys.argv[1])), indent=1))
