"""Offline MBV paired economic replay. Native proposal adapter is caller-owned.

A single reconciled entry and executable quote path is shared by all arms.
Costs are bps of entry notional; adverse fill is a market-on-trigger stress,
not a claim about a broker limit fill. No live order or NN training here.
"""
from dataclasses import dataclass, replace
import math
from position_replay import validate, exit_before_policy, liquidation, pos

FIXED, CONSULTANT, MBV, COMBINED = range(4)
KEEP, CLOSE, PC, REDUCE, PAIR, EMERGENCY = range(6)
MODES = (FIXED, CONSULTANT, MBV, COMBINED)


@dataclass(frozen=True)
class Costs:
    round_trip_bps: float
    adverse_exit_bps: float
    amendment_bps: float = 0.


@dataclass(frozen=True)
class Intent:
    action: int
    revision: int
    asof_ms: int
    valid_until_ms: int = 0
    sl: float = 0.
    tp: float = 0.


@dataclass(frozen=True)
class Outcome:
    mode: int
    net_bps: float | None
    reason: str
    updates: int
    rejected: int
    close_ms: int | None


def require(ok, message):
    if not ok:
        raise ValueError(message)


def admissible(p, m, k, a, mode):
    d = p.side
    x = liquidation(p, m)
    s, t = a.sl, a.tp
    if not (a.revision == p.revision and a.asof_ms == m.quote.ms
            and m.quote.ms < a.valid_until_ms < p.deadline
            and a.valid_until_ms // 60000 == m.quote.ms // 60000
            and pos(s) and pos(t) and d*(x-s) > 0 and d*(t-x) > 0
            and d*(x-s) >= k.min_distance and d*(t-x) >= k.min_distance
            and d*(s-p.sl) >= 0):
        return False
    for new, old in ((s, p.sl), (t, p.tp)):
        if new != old:
            ticks = new / k.tick
            if not math.isfinite(ticks) or ticks > 2**52 or abs(ticks-round(ticks)) > 1e-7:
                return False
    if a.action == PC:
        return (mode in (CONSULTANT, COMBINED) and m.trend == d and pos(m.scale)
                and (m.quote.ask-m.quote.bid)/m.scale <= k.max_spread
                and d*(t-p.tp) > 0 and d*(t-x)/m.scale <= k.max_tp
                and (s == p.sl or d*(x-s)/m.scale <= k.max_sl))
    if mode not in (MBV, COMBINED):
        return False
    if a.action == REDUCE:
        return s == p.sl and d*(p.tp-t) > 0
    if a.action == PAIR:
        return d*(s-p.sl) > 0 and d*(p.tp-t) > 0
    return a.action == EMERGENCY and t == p.tp and d*(s-p.sl) > 0


def run_arm(initial, events, policy, costs, mode, consult):
    p = initial
    updates = rejected = 0

    def finish(reason, fill, ms):
        # Bid/ask spread already in entry and liquidation; no second spread charge.
        stress_fill = fill * (1-p.side*costs.adverse_exit_bps/10000)
        net = (10000*p.side*(stress_fill-p.entry)/p.entry
               - costs.round_trip_bps - updates*costs.amendment_bps)
        require(pos(stress_fill) and math.isfinite(net), 'invalid fill or P&L')
        return Outcome(mode, net, reason, updates, rejected, ms)

    for event in events:
        m = event.market
        q = m.quote
        ex = exit_before_policy(p, m)
        if ex:
            return finish(*ex, q.ms)
        if mode == FIXED:
            continue
        a = consult(p, m)
        require(isinstance(a, Intent) and a.action in (KEEP,CLOSE,PC,REDUCE,PAIR,EMERGENCY), 'intent domain')
        if a.revision != p.revision or a.asof_ms != q.ms:
            rejected += 1
            continue
        if a.action == KEEP:
            continue
        if a.action == CLOSE:
            if mode not in (CONSULTANT, COMBINED):
                rejected += 1
                continue
            return finish('consultant', liquidation(p,m), q.ms)
        if not admissible(p,m,policy,a,mode) or event.ack == 'reject':
            rejected += 1
            continue
        if event.ack == 'unknown':
            return Outcome(mode,None,'reconcile',updates,rejected,None)
        p = replace(p,sl=a.sl,tp=a.tp,revision=p.revision+1)
        updates += 1
    raise ValueError('incomplete path')


def paired(initial, events, policy, costs, factories):
    """Factories must construct independent causal native-router adapters.
    Fixed arm never calls a policy. The callback sees only current state and
    market, not acknowledgement or future path. Caller proves provenance.
    """
    events = tuple(events)
    validate(initial,events,policy)
    require(all(math.isfinite(x) and 0 <= x < 10000 for x in
                (costs.round_trip_bps,costs.adverse_exit_bps,costs.amendment_bps)), 'cost domain')
    require(policy.cost_bps == costs.round_trip_bps, 'cost mismatch')
    require(set(factories) == {CONSULTANT,MBV,COMBINED}, 'four-arm configuration')
    return tuple(run_arm(initial,events,policy,costs,mode,
                         None if mode == FIXED else factories[mode]())
                 for mode in MODES)


def summarize(pairs):
    """Complete paired rows only, report unresolved rows separately.
    Per-trade notional bps, not leveraged portfolio returns.
    """
    rows = tuple(tuple(row) for row in pairs)
    require(all(tuple(x.mode for x in row)==MODES for row in rows),'arm order')
    good = [row for row in rows if all(x.net_bps is not None for x in row)]
    n = len(good)
    result = []
    for mode in MODES:
        gains = [row[mode].net_bps for row in good]
        delta = [row[mode].net_bps-row[FIXED].net_bps for row in good]
        result.append(dict(mode=mode, n=n, mean_bps=sum(gains)/n if n else None,
                           sum_bps=sum(gains) if n else None,
                           paired_delta_bps=sum(delta)/n if n else None,
                           loss_count=sum(x<0 for x in gains),
                           worst_bps=min(gains) if n else None,
                           updates=sum(row[mode].updates for row in good)))
    return dict(total=len(rows),unresolved=len(rows)-n,arms=result,
                economic_qualified=False)


def purged_split(rows, cutoff, embargo):
    """Rows: (trade_id, dependency_start_ms, settlement_end_ms, payload).
    One trade only in one row. Crossing or embargoed samples excluded.
    No assumption that profitable rows alone suffice for NN labels.
    """
    require(type(cutoff) is int and type(embargo) is int and cutoff>embargo>=0,'split')
    train, test, excluded = [], [], []
    seen = set()
    for row in rows:
        ident, start, end, _ = row
        require(ident not in seen and type(start) is int and type(end) is int and 0<start<=end,'trade interval')
        seen.add(ident)
        (train if end<cutoff-embargo else test if start>=cutoff+embargo else excluded).append(row)
    return tuple(train),tuple(test),tuple(excluded)
