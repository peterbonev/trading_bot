#!/usr/bin/env python3
"""R182G offline, paired counterfactual screen. No API, broker or order authority."""
import argparse
import hashlib
import json
import math
from decimal import Decimal, localcontext
from pathlib import Path

MODEL = 'gpt-6-sol'
SYMBOLS = ('EUR/USD', 'GBP/USD', 'XAU/USD')
DAY = 86400000
HORIZON = 900000
MAX_GAP = 2000
RESERVE_NANO = 40960000
MAX_BYTES = 128 * 1024 * 1024
POLICY = {'days': 120, 'horizon_ms': HORIZON, 'max_quote_gap_ms': MAX_GAP,
          'min_accepted_per_symbol': 30, 'min_coverage': 0.5,
          'min_accuracy': 0.85, 'min_wilson_lower_95': 0.85}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def exact(obj, keys):
    return isinstance(obj, dict) and set(obj) == set(keys.split())


def integer(x):
    return type(x) is int and 0 <= x <= 2**53 - 1


def number(x):
    # Decimal strings only, bounded precision and magnitude; no exponent notation.
    require(isinstance(x, str) and 0 < len(x) <= 24 and x.count('.') <= 1
            and all(c in '0123456789.' for c in x) and any(c.isdigit() for c in x), 'DECIMAL')
    v = Decimal(x)
    require(v <= 1000000000 and v.as_tuple().exponent >= -9, 'DECIMAL_RANGE')
    return v


def unique(pairs):
    d = {}
    for k, v in pairs:
        require(k not in d, 'DUPLICATE_JSON_KEY')
        d[k] = v
    return d


def load(p):
    with open(p, 'rb') as f:
        raw = f.read(MAX_BYTES + 1)
    require(len(raw) <= MAX_BYTES, 'FILE_LIMIT')
    return json.loads(raw, object_pairs_hook=unique), hashlib.sha256(raw).hexdigest()


def canonical(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def hexid(x):
    return isinstance(x, str) and len(x) == 64 and all(c in '0123456789abcdef' for c in x)


def validate_cohort(rows, start, end):
    require(integer(start) and integer(end) and end - start == 120 * DAY, 'WINDOW_120_DAYS')
    require(isinstance(rows, list) and 0 < len(rows) <= 10000, 'COHORT_SIZE')
    ids, last = set(), {}
    for c in rows:
        require(exact(c, 'id symbol at direction bid ask stop target qty reduce_qty multiplier fee_per_qty'), 'CANDIDATE_SCHEMA')
        require(hexid(c['id']) and c['id'] not in ids and c['symbol'] in SYMBOLS and type(c['direction']) is int and c['direction'] in (-1, 1), 'CANDIDATE_ID')
        t, s, d = c['at'], c['symbol'], c['direction']
        require(integer(t) and t % HORIZON == 0 and start <= t and t + HORIZON < end and t >= last.get(s, 0), 'CANDIDATE_TIME_OR_OVERLAP')
        ids.add(c['id']); last[s] = t + HORIZON
        b, a, stop, target, qty, red, mult, fee = (number(c[k]) for k in ('bid', 'ask', 'stop', 'target', 'qty', 'reduce_qty', 'multiplier', 'fee_per_qty'))
        require(0 < b <= a and min(stop, target, qty, mult) > 0 and 0 <= red <= qty, 'CANDIDATE_NUMERIC')
        entry, exit_side = (a, b) if d == 1 else (b, a)
        with localcontext() as ctx:
            ctx.prec = 50
            risk = d * (entry - stop) * mult + fee
            reward = d * (target - entry) * mult - fee
            require(d * (exit_side - stop) > 0 and risk > 0 and reward >= risk, 'CANDIDATE_GEOMETRY')
    require(set(last) == set(SYMBOLS), 'SYMBOL_COVERAGE')


def freeze(rows, digest, start, end, source):
    require(source in ('SYNTHETIC', 'ICM_DEMO_CLAIMED') and hexid(digest), 'SOURCE_OR_DIGEST')
    validate_cohort(rows, start, end)
    return {'version': 'R182G1', 'source': source, 'model': MODEL, 'start': start, 'end': end,
            'policy': dict(POLICY), 'cohort_sha256': digest, 'count': len(rows)}


def index(bundle, manifest_id, ids):
    require(exact(bundle, 'manifest_id rows') and bundle['manifest_id'] == manifest_id and isinstance(bundle['rows'], list), 'BUNDLE_BINDING')
    out = {}
    for r in bundle['rows']:
        require(isinstance(r, dict) and hexid(r.get('id')) and r['id'] in ids and r['id'] not in out, 'ROW_ID')
        out[r['id']] = r
    require(set(out) == ids, 'MISSING_ROWS')
    return out


def decision(r, c):
    require(exact(r, 'id model decision at attempted reserved_nano_usd'), 'DECISION_SCHEMA')
    require(r['model'] == MODEL and r['decision'] in ('APPROVE', 'REDUCE', 'REJECT', 'HOLD') and type(r['attempted']) is bool, 'DECISION_VALUE')
    require(integer(r['at']) and c['at'] <= r['at'] and integer(r['reserved_nano_usd']), 'DECISION_TIME_COST')
    if r['attempted']:
        require(r['reserved_nano_usd'] >= RESERVE_NANO, 'COST_UNDERRESERVED')
    else:
        require(r['decision'] == 'HOLD' and r['reserved_nano_usd'] == 0, 'UNATTEMPTED_DECISION')
    if r['decision'] != 'HOLD':
        require(r['at'] - c['at'] < 15000 and r['attempted'], 'STALE_DECISION')
    return r['decision'], Decimal(r['reserved_nano_usd']) / 1000000000


def outcome(c, r):
    require(exact(r, 'id quotes') and isinstance(r['quotes'], list), 'OUTCOME_SCHEMA')
    quotes = r['quotes']; t = c['at']; d = c['direction']
    require(2 <= len(quotes) <= HORIZON + 1, 'QUOTE_COUNT')
    entry = number(c['ask' if d == 1 else 'bid']); stop = number(c['stop']); target = number(c['target'])
    mult = number(c['multiplier']); fee = number(c['fee_per_qty'])
    prev = None; hit = None; exit_price = None
    for q in quotes:
        require(exact(q, 'at bid ask') and integer(q['at']), 'QUOTE_SCHEMA')
        at = q['at']; b = number(q['bid']); a = number(q['ask'])
        require(0 < b <= a and t <= at <= t + HORIZON, 'QUOTE_RANGE')
        if prev is None:
            require(at == t and b == number(c['bid']) and a == number(c['ask']), 'ENTRY_QUOTE_BINDING')
        else:
            require(0 < at - prev <= MAX_GAP, 'QUOTE_GAP_OR_ORDER')
        prev = at; exit_price = b if d == 1 else a
        if hit is None and (d * (exit_price - stop) <= 0 or d * (exit_price - target) >= 0):
            hit = exit_price  # observed executable side, not assumed fill at SL/TP
    require(prev == t + HORIZON, 'MISSING_HORIZON')
    horizon_net = d * (exit_price - entry) * mult - fee
    trade_net = d * ((hit if hit is not None else exit_price) - entry) * mult - fee
    return horizon_net > 0, trade_net


def wilson(k, n):
    if not n:
        return 0.0
    z = 1.959963984540054; p = k / n
    return (p + z*z/(2*n) - z*math.sqrt(p*(1-p)/n + z*z/(4*n*n))) / (1 + z*z/n)


def aggregate(rows):
    n = len(rows); accepted = [r for r in rows if r['accepted']]; k = sum(r['correct'] for r in accepted)
    baseline = sum((r['base'] for r in rows), Decimal(0)); gated = sum((r['gated'] for r in rows), Decimal(0)); costs = sum((r['cost'] for r in rows), Decimal(0))
    return {'candidates': n, 'accepted': len(accepted), 'attempted': sum(r['attempted'] for r in rows),
            'coverage': len(accepted)/n if n else 0.0, 'baseline_accuracy': sum(r['correct'] for r in rows)/n if n else 0.0,
            'accepted_accuracy': k/len(accepted) if accepted else 0.0, 'accepted_correct': k,
            'wilson_lower_95': wilson(k, len(accepted)), 'baseline_net_usd': str(baseline),
            'gated_net_before_inference_usd': str(gated), 'reserved_inference_usd': str(costs),
            'gated_net_usd': str(gated-costs), 'incremental_net_usd': str(gated-costs-baseline)}


def score(manifest, cohort, digest, decisions, outcomes):
    require(exact(manifest, 'version source model start end policy cohort_sha256 count'), 'MANIFEST_SCHEMA')
    require(manifest == freeze(cohort, digest, manifest['start'], manifest['end'], manifest['source']), 'MANIFEST_MISMATCH')
    mid = canonical(manifest); ids = {c['id'] for c in cohort}
    ds, os = index(decisions, mid, ids), index(outcomes, mid, ids)
    rows = []
    with localcontext() as ctx:
        ctx.prec = 50
        for c in cohort:
            r = ds[c['id']]; verdict, cost = decision(r, c); correct, per_qty = outcome(c, os[c['id']])
            qty = number(c['qty']); chosen = qty if verdict == 'APPROVE' else number(c['reduce_qty']) if verdict == 'REDUCE' else Decimal(0)
            rows.append({'symbol': c['symbol'], 'accepted': chosen > 0, 'attempted': r['attempted'], 'correct': correct,
                         'base': per_qty*qty, 'gated': per_qty*chosen, 'cost': cost})
        total = aggregate(rows); groups = {s: aggregate([r for r in rows if r['symbol'] == s]) for s in SYMBOLS}
    blockers = []
    for s, m in groups.items():
        if m['accepted'] < POLICY['min_accepted_per_symbol']: blockers.append(s+':SAMPLE')
        if m['coverage'] < POLICY['min_coverage']: blockers.append(s+':COVERAGE')
        if m['accepted_accuracy'] < POLICY['min_accuracy']: blockers.append(s+':ACCURACY')
        if Decimal(m['gated_net_usd']) <= 0: blockers.append(s+':NET')
    if total['wilson_lower_95'] < POLICY['min_wilson_lower_95']: blockers.append('WILSON')
    if Decimal(total['incremental_net_usd']) <= 0: blockers.append('INCREMENTAL_NET')
    return {'status': 'SCREEN_PASS_UNQUALIFIED' if not blockers else 'SCREEN_FAIL', 'source': manifest['source'],
            'manifest_id': mid, 'total': total, 'by_symbol': groups, 'metric_blockers': blockers,
            'qualification': 'HOLD_EXTERNAL_PROVENANCE_LATENCY_PORTFOLIO', 'qualified': False, 'ordersAuthorized': False}


def main():
    p = argparse.ArgumentParser(description=__doc__); sub = p.add_subparsers(dest='cmd', required=True)
    f = sub.add_parser('freeze'); f.add_argument('cohort'); f.add_argument('start', type=int); f.add_argument('end', type=int); f.add_argument('source', choices=['SYNTHETIC','ICM_DEMO_CLAIMED']); f.add_argument('output')
    s = sub.add_parser('score'); s.add_argument('manifest'); s.add_argument('cohort'); s.add_argument('decisions'); s.add_argument('outcomes')
    a = p.parse_args()
    try:
        cohort, digest = load(a.cohort)
        if a.cmd == 'freeze':
            m = freeze(cohort, digest, a.start, a.end, a.source)
            with open(a.output, 'x') as out: json.dump(m, out, sort_keys=True, indent=2); out.write('\n')
            print(canonical(m))
        else:
            m, _ = load(a.manifest); d, _ = load(a.decisions); o, _ = load(a.outcomes)
            print(json.dumps(score(m, cohort, digest, d, o), indent=2, allow_nan=False))
    except (OSError, ValueError, TypeError, KeyError, ArithmeticError, RecursionError):
        print(json.dumps({'status': 'HOLD_INVALID_INPUT', 'qualified': False, 'ordersAuthorized': False})); return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
