"""Offline-only executable-price 3D-Argmax teacher, not a live forecast."""
from bisect import bisect_left
from dataclasses import dataclass
import math
import numpy as np

HORIZONS = (5, 15, 30, 60)
BUY, SELL, HOLD = 1, 2, 0
STOP, TARGET, TIME = 1, 2, 3


@dataclass(frozen=True)
class Quote:
    ms: int
    session: int
    bid: float
    ask: float


@dataclass(frozen=True)
class Policy:
    tick: float
    min_distance: float
    fee_bps: float
    slip_bps: float
    min_stop: float
    max_stop: float
    min_target: float
    max_target: float
    min_rr: float
    max_spread_ratio: float
    max_gap_ms: int


@dataclass(frozen=True)
class Teacher:
    # Axis 0 is direction; each side is a 3D horizon/stop/target tensor.
    gains: np.ndarray
    eligible: np.ndarray
    exit_ms: np.ndarray
    exit_reason: np.ndarray
    stop: np.ndarray
    target: np.ndarray
    action: int
    index: tuple | None
    best_bps: float
    target_end_ms: int


def _positive(x):
    return math.isfinite(x) and x > 0


def _nonnegative(x):
    return math.isfinite(x) and x >= 0


def _grid(x, tick, up):
    n = x / tick
    if not _positive(n) or n > 2**52:
        return math.nan
    return (math.ceil(n) if up else math.floor(n)) * tick


def _axis(values):
    a = tuple(float(x) for x in values)
    if not a or len(a) > 64 or not all(_positive(x) for x in a):
        raise ValueError("invalid candidate axis")
    if any(x >= y for x, y in zip(a, a[1:])):
        raise ValueError("candidate axis must be strictly increasing")
    return a


def build_teacher(quotes, *, origin_ms, session_end_ms, atr_ratio,
                  stops, targets, policy):
    """Complete path required. Invalid data raises; it never becomes HOLD.

    Quotes begin with the causal executable entry quote. The horizon exit is
    the first observed quote at/after deadline, within max_gap_ms and session.
    Protective orders trigger on liquidation-side quotes. Stop gaps fill at
    observed price; target improvement is capped at the target. No fill model
    beyond this explicit replay convention. Costs are extra round-trip bps.
    """
    k = policy
    if (type(origin_ms) is not int or not 0 < origin_ms < 2**63 or
            type(session_end_ms) is not int or not origin_ms < session_end_ms < 2**63 or
            type(k.max_gap_ms) is not int or k.max_gap_ms <= 0 or
            not _positive(atr_ratio) or
            not all(_positive(x) for x in (k.tick, k.min_stop, k.max_stop,
                    k.min_target, k.max_target, k.min_rr, k.max_spread_ratio)) or
            not all(_nonnegative(x) for x in (k.min_distance, k.fee_bps, k.slip_bps)) or
            k.min_stop > k.max_stop or k.min_target > k.max_target):
        raise ValueError("invalid origin or policy")
    a, b = _axis(stops), _axis(targets)
    qs = tuple(quotes)
    if not qs or qs[0].ms != origin_ms:
        raise ValueError("entry quote missing")
    times = [q.ms for q in qs]
    if any(type(t) is not int or not 0 < t < 2**63 for t in times) or any(x >= y for x, y in zip(times, times[1:])):
        raise ValueError("invalid timestamps")
    # Horizons beyond session are structurally ineligible, not data failures.
    deadlines = [origin_ms + h * 60000 for h in HORIZONS]
    ends = [bisect_left(times, t) if t <= session_end_ms else None for t in deadlines]
    for t, i in zip(deadlines, ends):
        if i is not None and (i == len(qs) or times[i] > session_end_ms or times[i] - t > k.max_gap_ms):
            raise ValueError("incomplete future path")
    last = max((i for i in ends if i is not None), default=0)
    prefix = qs[:last + 1]
    if (not qs[0].session or any(q.session != qs[0].session or
            not _positive(q.bid) or not _positive(q.ask) or q.ask < q.bid for q in prefix) or
            any(y - x > k.max_gap_ms for x, y in zip(times[:last], times[1:last+1]))):
        raise ValueError("invalid or discontinuous executable path")
    shape = (2, len(HORIZONS), len(a), len(b))
    gains = np.full(shape, np.nan, dtype=np.float64)
    eligible = np.zeros(shape, dtype=bool)
    exit_ms = np.zeros(shape, dtype=np.int64)
    reason = np.zeros(shape, dtype=np.uint8)
    sls = np.full(shape, np.nan, dtype=np.float64)
    tps = np.full(shape, np.nan, dtype=np.float64)
    q = qs[0]
    scale = (q.bid + (q.ask-q.bid)*.5)*atr_ratio
    cost_fraction = (k.fee_bps + k.slip_bps)/10000
    if not _positive(scale) or not _nonnegative(cost_fraction):
        raise ValueError("invalid price scale or cost")
    best, winner = 0., None
    if (q.ask-q.bid)/scale <= k.max_spread_ratio:
        for side, direction in enumerate((1, -1)):
            entry, liquidation = (q.ask, q.bid) if direction == 1 else (q.bid, q.ask)
            cost = entry*cost_fraction
            if not math.isfinite(cost):
                raise ValueError("nonfinite execution cost")
            for hi, end in enumerate(ends):
                if end is None:
                    continue
                for ai, alpha in enumerate(a):
                    for bi, beta in enumerate(b):
                        if not (k.min_stop <= alpha <= k.max_stop and k.min_target <= beta <= k.max_target):
                            continue
                        sl = _grid(entry-direction*alpha*scale, k.tick, direction < 0)
                        tp = _grid(entry+direction*beta*scale, k.tick, direction > 0)
                        if not _positive(sl) or not _positive(tp):
                            continue
                        risk, reward = direction*(entry-sl), direction*(tp-entry)
                        if (not _positive(risk) or not _positive(reward) or
                                direction*(liquidation-sl) <= 0 or direction*(tp-liquidation) <= 0 or
                                direction*(liquidation-sl) < k.min_distance or direction*(tp-liquidation) < k.min_distance or
                                not k.min_stop <= risk/scale <= k.max_stop or
                                not k.min_target <= reward/scale <= k.max_target or
                                not math.isfinite(risk+cost) or
                                (reward-cost)/(risk+cost) < k.min_rr):
                            continue
                        for i in range(1, end+1):
                            x = qs[i].bid if direction == 1 else qs[i].ask
                            if direction*(x-sl) <= 0:
                                why, fill = STOP, x
                                break
                            if direction*(x-tp) >= 0:
                                why, fill = TARGET, tp
                                break
                            why, fill = TIME, x
                        net = 10000*(direction*(fill-entry)-cost)/entry
                        if not math.isfinite(net):
                            raise ValueError("nonfinite gain")
                        idx = (side, hi, ai, bi)
                        eligible[idx], gains[idx] = True, net
                        exit_ms[idx], reason[idx] = qs[i].ms, why
                        sls[idx], tps[idx] = sl, tp
                        # Strict comparison gives stable side/horizon/axis tie order.
                        if net > best:
                            best, winner = net, idx
    for arr in (gains, eligible, exit_ms, reason, sls, tps):
        arr.flags.writeable = False
    return Teacher(gains, eligible, exit_ms, reason, sls, tps,
                   HOLD if winner is None else winner[0]+1, winner, best, qs[last].ms)


def purged_block(info_start_ms, origin_ms, target_end_ms, blocks):
    """Assign entire declared information/target interval to one half-open block.

    All instruments use same blocks. Feature warmup/teacher fit must be causal
    and supplied accurately; this function cannot prove upstream provenance.
    Return None for a crossing interval. Never split candidates from one origin.
    """
    if not 0 < info_start_ms <= origin_ms <= target_end_ms:
        raise ValueError("invalid information interval")
    previous = 0
    for lo, hi in blocks:
        if lo < previous or lo >= hi:
            raise ValueError("blocks overlap or are unordered")
        previous = hi
    for i, (lo, hi) in enumerate(blocks):
        if lo <= info_start_ms and target_end_ms < hi:
            return i
    return None
