"""Offline quote-state reconstruction; structural evidence only, never admission."""
import math
import struct

ROW = struct.Struct('<QQdd')
MAGIC = b'TBQSEQ01'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def positive(x):
    return type(x) is int and 0 < x < 2**64


def reconstruct(events, sessions, freshness_ms, gap_ms, digits, mode):
    """Events: (timestamp_ms, bid_or_None, ask_or_None).

    Input must already be source-correlated and in source order. No sorting.
    Sessions are reviewed disjoint half-open millisecond intervals.
    Historical side streams require unique timestamps; observed BBO mode
    requires both sides in each event. No session carry or guessed tie order.
    """
    require(mode in ('observed_bbo', 'independent_sides'), 'mode')
    require(positive(freshness_ms) and positive(gap_ms) and
            freshness_ms <= 60000 and gap_ms <= 60000, 'threshold')
    require(type(digits) is int and 0 <= digits <= 5, 'digits')
    sessions = list(sessions)
    require(bool(sessions), 'empty calendar')
    last = 0
    for a, b in sessions:
        require(positive(a) and positive(b) and last < a < b and
                a % 60000 == b % 60000 == 0, 'calendar')
        last = b
    step = 10 ** (5 - digits)
    idx = 0
    bid = ask = bt = at = prev = 0
    first = True
    out = []
    minutes = set()
    for t, b, a in events:
        require(positive(t) and t > prev, 'timestamp ambiguity or regression')
        while idx < len(sessions) and t >= sessions[idx][1]:
            require(not first and bid and ask and sessions[idx][1] - prev <= gap_ms and
                    sessions[idx][1] - min(bt, at) <= freshness_ms, 'session tail')
            idx += 1
            first = True
            bid = ask = bt = at = 0
        require(idx < len(sessions) and sessions[idx][0] <= t, 'closed session')
        require(b is not None or a is not None, 'empty quote')
        require(mode != 'observed_bbo' or (b is not None and a is not None), 'partial BBO')
        require(mode != 'independent_sides' or (b is None) != (a is None), 'unproven simultaneous sides')
        for p in (b, a):
            require(p is None or (positive(p) and p % step == 0), 'price precision')
        require(first or t - prev <= gap_ms, 'open gap')
        require(not first or t - sessions[idx][0] <= gap_ms, 'session head')
        require(not (bid and ask) or t - min(bt, at) <= freshness_ms, 'expired state interval')
        if b is not None:
            bid, bt = b, t
        if a is not None:
            ask, at = a, t
        prev = t
        first = False
        if not bid or not ask:
            require(t - sessions[idx][0] <= min(gap_ms, freshness_ms), 'unseeded quote')
            continue
        require(t - min(bt, at) <= freshness_ms, 'stale side')
        require(bid <= ask, 'crossed quote')
        require(out and out[-1][0] >= sessions[idx][0] or
                t - sessions[idx][0] <= min(gap_ms, freshness_ms), 'late seed')
        if out and out[-1][0] >= sessions[idx][0]:
            require(t - out[-1][0] <= gap_ms, 'executable gap')
        out.append((t, bid, ask, bt, at))
        minutes.add(t // 60000)
    require(idx == len(sessions)-1 and not first and bid and ask and bool(out) and
            sessions[idx][1] - prev <= gap_ms and
            sessions[idx][1] - min(bt, at) <= freshness_ms, 'incomplete tail')
    expected = sum((b-a)//60000 for a,b in sessions)
    require(len(minutes) == expected, 'missing executable minute')
    hours = sum(max(0, b//3600000 - (a+3599999)//3600000) for a,b in sessions)
    return out, dict(mode=mode, quotes=len(out), paired_h1=hours,
                     admission_ready=False, execution_qualified=False,
                     source_authenticated=False, training_qualified=False)


def tbq_bytes(rows):
    """Convert structural states to exact existing wire layout, one-based ordinal."""
    output = bytearray(MAGIC)
    last = 0
    for ordinal, (t, b, a, bt, at) in enumerate(rows, 1):
        require(positive(t) and t > last and positive(b) and positive(a) and
                positive(bt) and positive(at) and max(bt, at) == t and b <= a, 'state')
        bid, ask = b/100000, a/100000
        require(math.isfinite(bid) and math.isfinite(ask) and
                (b == a or bid < ask), 'binary64 collapse')
        output.extend(ROW.pack(ordinal, t, bid, ask))
        last = t
    require(last != 0, 'empty stream')
    return bytes(output)
