"""Frozen native tick evidence and causal warning selection. Offline only."""
import bisect
import hashlib
import json
import struct
from datetime import datetime, timezone
from pathlib import Path

ROW = struct.Struct('<Qqq')
HOUR = 3600000
STATES = {'STABLE', 'WEAKENING', 'REVERSAL_WARNING', 'SIDEWAYS', 'UNKNOWN'}
ARMS = ('technical', 'availability_control', 'oracle')

def check(ok, message):
    if not ok:
        raise ValueError(message)

def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()

def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()

def pin(path, expected):
    raw = Path(path).read_bytes()
    check(hashlib.sha256(raw).hexdigest() == expected, 'pinned JSON digest mismatch')
    return json.loads(raw)

def freeze_side(rows, path, start, end, expected):
    """Write once, preserving timestamp ties, row order, volume and integer price."""
    check(type(start) is int and type(end) is int and 0 <= start < end, 'invalid bounds')
    check(isinstance(expected, str) and len(expected) == 64, 'independent side pin required')
    prev = start; n = 0
    with Path(path).open('xb') as f:
        for row in rows:
            check(len(row) == 3 and all(type(x) is int for x in row), 'invalid native row')
            t, p, v = row
            check(prev <= t < end and 0 < p <= 2**63-1 and -1 <= v <= 2**63-1, 'invalid native row')
            f.write(ROW.pack(t, p, v)); prev = t; n += 1
    check(sha(path) == expected, 'native side digest mismatch')
    return n

def frozen_rows(path, expected):
    # The private snapshot must not be changed during a replay. Check both ends.
    check(sha(path) == expected, 'frozen side digest mismatch')
    with Path(path).open('rb') as f:
        while raw := f.read(ROW.size):
            check(len(raw) == ROW.size, 'truncated frozen row')
            yield ROW.unpack(raw)
    check(sha(path) == expected, 'frozen side modified')

def candle_digest(header, rows, frame_names):
    """Reproduce R95 canonical byte stream, including its footer."""
    h = hashlib.sha256(); whole = hashlib.sha256(); counts = dict.fromkeys(frame_names, 0)
    def add(obj):
        data = canonical(obj) + b'\n'; h.update(data); whole.update(data)
    add(header)
    for r in rows:
        counts[r['frame']] += 1; add(r)
    whole.update(canonical(dict(kind='END', counts=counts, content_sha256=h.hexdigest())) + b'\n')
    return whole.hexdigest()

def instant(ms):
    from datetime import timedelta
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(milliseconds=ms)

def millis(value):
    t = datetime.fromisoformat(value.replace('Z', '+00:00'))
    check(t.tzinfo is not None, 'naive warning time')
    d = t - instant(0)
    check(d.microseconds % 1000 == 0, 'sub-millisecond warning time')
    return d.days*86400000 + d.seconds*1000 + d.microseconds//1000

def warning_factory(oracle, audit, model_sha, latency_ms, warning_type, eligibility):
    """Use actual R88 eligibility callback; no model invocation or latency claim."""
    check(type(latency_ms) is int and latency_ms > 0, 'positive assumed inference latency required')
    check(oracle['kind'] == 'R97_ORACLE_REPLAY1' and oracle['decision'] == 'ORACLE_DIAGNOSTIC_ONLY' and oracle['live_trading_authorized'] is False, 'oracle not eligible')
    check(audit['decision'] == oracle['audit']['decision'] == 'OFFLINE_REPLAY_ELIGIBLE', 'upstream HOLD')
    for k in ('identity', 'candle_sha256', 'calendar_sha256', 'review_sha256'):
        check(audit[k] == oracle['audit'][k], 'warning evidence binding: '+k)
    check(oracle['model_sha256'] == model_sha, 'model binding mismatch')
    start, end = audit['identity'][3:]; expected = iter(range((start//HOUR+1)*HOUR, end+1, HOUR))
    times = []; warnings = []
    for w in oracle['warnings']:
        t = millis(w['at']); d = w['direction']; state = w['state']
        check(t == next(expected, None), 'missing, duplicate or unordered warning origin')
        check(type(d) is int and d in (-1, 0, 1) and state in STATES and (d == 0) == (state == 'SIDEWAYS'), 'invalid warning state')
        check(type(w['h1_available']) is bool and type(w['h4_available']) is bool and isinstance(w['reason'], str), 'warning evidence missing')
        check(state in ('SIDEWAYS', 'UNKNOWN') or w['h1_available'], 'warning without H1 evidence')
        times.append(t + latency_ms); warnings.append(warning_type(state, d, instant(t), w['reason']))
    check(next(expected, None) is None, 'incomplete warning schedule')
    def factor(signal, arm):
        check(arm in ARMS, 'unknown arm')
        if arm == 'technical': return 1
        i = bisect.bisect_right(times, signal.at)-1
        d = 1 if signal.sleeve.startswith('LONG') else -1
        regime = d if signal.sleeve.endswith('_B') else -d
        f, reason = eligibility(warnings[i] if i >= 0 else None, instant(signal.at), regime, signal.sleeve)
        if arm == 'availability_control' and reason in ('REVERSAL_WARNING','WEAKENING','STABLE','CORRECTION_UNCHANGED'): return 1
        return f
    return factor
