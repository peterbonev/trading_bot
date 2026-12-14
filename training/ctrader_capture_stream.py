"""Bind reviewed local historical side captures to diagnostic TBQSEQ01 evidence."""
import hashlib
import json
from pathlib import Path
from heapq import merge
from ctrader_capture_review import verify
from ctrader_historical_sides import decode, pin
from ctrader_quote_state import reconstruct, tbq_bytes, require


def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def build(root, account, trusted_review_sha256, freshness_ms, gap_ms, output):
    root, output = Path(root), Path(output)
    require(not output.exists() and output.parent.is_dir(), 'exclusive output')
    review = verify(root, account)
    require(pin(review) == trusted_review_sha256, 'review pin')
    require(review['report']['status'] == 'SIDE_DIAGNOSTIC_PASS_BBO_HOLD', 'side coverage')
    def read(name):
        p = root/name
        require(p.is_file() and not p.is_symlink(), 'artifact path')
        raw = p.read_bytes()
        require(sha(raw) == review['artifacts'][name], 'artifact pin')
        return json.loads(raw)
    scope = read('scope.json')
    identity = scope['identity']
    require(pin(identity) == review['identity_sha256'], 'identity pin')
    start, end = scope['start'], scope['end']
    sessions = [(max(a*60000, start), min(b*60000, end))
                for a,b in scope['calendar']['sessions'] if a*60000 < end and b*60000 > start]
    sides = {'BID': [], 'ASK': []}
    for name in sorted(review['artifacts']):
        if not name.startswith('page-'):
            continue
        page = read(name)
        req, res = page['request'], page['response']['payload']
        if res['hasMore']:
            continue
        rows = decode(identity, req, res, account)
        side = req['type']
        for i,(t,p) in enumerate(rows):
            v = sides[side]
            require(not v or t > v[-1][0], 'same-side timestamp ambiguity or regression')
            v.append((t,p,review['artifacts'][name],len(rows)-1-i))
    by_time = {}
    def tagged(side):
        for t,p,h,i in sides[side]:
            yield t,side,p,h,i
    def events():
        for t,side,p,page,i in merge(tagged('BID'), tagged('ASK'), key=lambda x:x[0]):
            require(t not in by_time, 'cross-side timestamp ambiguity')
            by_time[t] = (page,i)
            yield t, p if side=='BID' else None, p if side=='ASK' else None
    rows, diag = reconstruct(events(), sessions, freshness_ms, gap_ms, identity['digits'], 'independent_sides')
    require(diag['paired_h1'] >= 101 and diag['paired_h1'] == review['report']['paired_h1'], 'paired H1')
    stream = tbq_bytes(rows)
    sidecar = b''.join(canonical(dict(sequence=i, timestamp_ms=t, bid=b, ask=a,
                           bid_ms=bt, ask_ms=at, bid_ref=by_time[bt], ask_ref=by_time[at]))+b'\n'
                       for i,(t,b,a,bt,at) in enumerate(rows,1))
    require(verify(root, account) == review, 'capture changed')
    report = dict(schema='TBCTRADERSTATESTREAM01', identity_sha256=pin(identity),
                  review_sha256=trusted_review_sha256, calendar_sha256=pin(scope['calendar']),
                  start_ms=start,end_ms=end,freshness_ms=freshness_ms,gap_ms=gap_ms,
                  stream_sha256=sha(stream),sidecar_sha256=sha(sidecar),diagnostic=diag,
                  status='RECONSTRUCTED_STREAM_DIAGNOSTIC_ONLY', source_authenticated=False,
                  execution_qualified=False,training_qualified=False,production_qualified=False)
    output.mkdir()
    for name,raw in [('quotes.tbq',stream),('quotes.evidence.jsonl',sidecar),('report.json',canonical(report)+b'\n')]:
        with (output/name).open('xb') as f:
            f.write(raw)
    return report
