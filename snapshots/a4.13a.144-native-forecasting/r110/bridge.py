"""Pinned MT5 diagnostic binary pages. No execution or coverage admission."""
import argparse
import json
import re
import struct
from decimal import Decimal, localcontext
from pathlib import Path
from r108.coverage import canonical, sha, windows, read_page, publish

MAGIC = b'R110MT51'
HEADER = struct.Struct('<8sII')
ROW = struct.Struct('<QqqI')  # timestamp, bid, ask, native flags; zero is unavailable
MAX_ROWS = 500000
KNOWN_FLAGS = 126


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pinned(path, expected):
    raw = path.read_bytes()
    require(sha(raw) == expected, 'evidence pin mismatch')
    return json.loads(raw)


def decimal_value(s):
    require(isinstance(s, str) and 0 < len(s) <= 64, 'invalid decimal field')
    d = Decimal(s)
    require(d.is_finite() and d >= 0, 'invalid decimal value')
    return d


def price(s, scale):
    with localcontext() as ctx:
        ctx.prec = 80
        n = decimal_value(s) * scale
        require(n <= 2**63-1 and n == n.to_integral_value(), 'unrepresentable price')
        return int(n)


def native_rows(rows, a, b, scale):
    prev = a
    for sec, bid, ask, last, vol, t, flags, real in rows:
        require(all(type(x) is int for x in (sec, vol, t, flags)) and prev <= t < b and sec == t//1000 and vol >= 0 and 0 <= flags <= 2**32-1, 'invalid native tick')
        decimal_value(last); decimal_value(real)
        yield t, price(bid, scale), price(ask, scale), flags
        prev = t


def encode(meta, rows):
    head = canonical(meta)
    return HEADER.pack(MAGIC, len(head), len(rows)) + head + b''.join(ROW.pack(*r) for r in rows)


def decode(raw, meta):
    require(len(raw) >= HEADER.size, 'short binary page')
    magic, size, count = HEADER.unpack_from(raw)
    require(magic == MAGIC and 0 < size <= 8192 and count <= MAX_ROWS and len(raw) == HEADER.size+size+count*ROW.size, 'invalid binary layout')
    require(raw[HEADER.size:HEADER.size+size] == canonical(meta), 'binary metadata mismatch')
    rows = tuple(ROW.iter_unpack(raw[HEADER.size+size:]))
    require((meta['state'] == 'RETURNED') == bool(rows), 'page state mismatch')
    prev = meta['start_ms']
    for t,b,a,f in rows:
        require(prev <= t < meta['end_ms'] and b >= 0 and a >= 0, 'invalid binary tick')
        prev = t
    return rows


def freeze(source, target, binding_sha, audit_file, audit_sha):
    p = json.loads((source/'plan.json').read_bytes())
    intervals = list(windows(p)); plan_sha = sha(canonical(p))
    binding = pinned(source/'binding.json', binding_sha)
    require(binding['kind'] == 'R109_BINDING1' and binding['plan_sha256'] == plan_sha, 'binding mismatch')
    instrument = binding['instrument']; digits = instrument['digits']
    require(type(digits) is int and 0 <= digits <= 8 and instrument['currency_base'] == p['symbol'][:3] and instrument['currency_profit'] == 'USD', 'instrument mismatch')
    scale = 10**digits
    audit = pinned(audit_file, audit_sha)
    require(audit['kind'] == 'R108_COVERAGE_DIAGNOSTIC1' and audit['plan_sha256'] == plan_sha and audit['market_coverage_verified'] is False and audit['strategy_admission'] == 'HOLD', 'coverage audit mismatch')
    pins = audit['page_sha256']
    names = {f'{a}-{b}.json' for a,b in intervals}
    require(isinstance(pins, dict) and set(pins) <= names and all(isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) for v in pins.values()), 'invalid page inventory')
    manifest = dict(kind='R110_MT5_BINARY1',plan=p,binding_sha256=binding_sha,audit_sha256=audit_sha,price_scale=scale,pages=[],market_coverage_verified=False,strategy_admission='HOLD')
    for a,b in intervals:
        name = f'{a}-{b}.json'; path = source/'pages'/name
        source_sha = pins.get(name)
        require(path.exists() == (source_sha is not None), 'page inventory changed since audit')
        if source_sha is None:
            rows=(); state='MISSING'
        else:
            obj, actual = read_page(path,p,a,b)
            require(actual == source_sha, 'native page pin mismatch')
            rows = tuple(native_rows(obj['rows'],a,b,scale)); state='RETURNED' if rows else 'EMPTY'
        meta = dict(plan_sha256=plan_sha,binding_sha256=binding_sha,start_ms=a,end_ms=b,state=state,source_sha256=source_sha,price_scale=scale)
        raw = encode(meta,rows)
        publish(target/'pages'/f'{a}-{b}.bin',raw)
        manifest['pages'].append(dict(meta=meta,sha256=sha(raw),rows=len(rows)))
    raw=canonical(manifest);publish(target/'manifest.json',raw)
    return dict(decision='BINARY_DIAGNOSTIC_PASS',strategy_admission='HOLD',manifest_sha256=sha(raw),pages=len(intervals))


def replay(root, manifest_sha):
    """Explicit page markers followed by ordered native quote events; diagnostic only."""
    m=pinned(root/'manifest.json',manifest_sha);p=m['plan'];intervals=list(windows(p))
    require(m['kind']=='R110_MT5_BINARY1' and m['market_coverage_verified'] is False and m['strategy_admission']=='HOLD' and len(m['pages'])==len(intervals),'manifest mismatch')
    for (a,b),entry in zip(intervals,m['pages'],strict=True):
        meta=entry['meta'];state=meta['state'];source=meta['source_sha256']
        require((meta['start_ms'],meta['end_ms'],meta['plan_sha256'],meta['binding_sha256'],meta['price_scale'])==(a,b,sha(canonical(p)),m['binding_sha256'],m['price_scale']) and state in ('MISSING','EMPTY','RETURNED') and (source is None)==(state=='MISSING'),'page identity mismatch')
        raw=(root/'pages'/f'{a}-{b}.bin').read_bytes();require(sha(raw)==entry['sha256'],'binary page pin mismatch')
        rows=decode(raw,meta);require(len(rows)==entry['rows'],'binary count mismatch')
        yield ('PAGE',a,b,state)
        for t,bid,ask,flags in rows:
            status='UNAVAILABLE' if not bid or not ask else 'CROSSED' if bid>ask else 'UNKNOWN_FLAGS' if not flags or flags & ~KNOWN_FLAGS else 'QUOTE_SNAPSHOT'
            yield (status,t,bid,ask,flags)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ('source','target','audit-file'):parser.add_argument('--'+k,type=Path,required=True)
    for k in ('binding-sha','audit-sha'):parser.add_argument('--'+k,required=True)
    a=parser.parse_args();print(json.dumps(freeze(a.source,a.target,a.binding_sha,a.audit_file,a.audit_sha),indent=2))


if __name__=='__main__':main()
