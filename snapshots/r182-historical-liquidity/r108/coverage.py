"""R108 bounded historical page ledger and calendar diagnostics; never replay admission."""
import hashlib
import json
import os
import tempfile
from pathlib import Path

M = 60000
DAY = 1440*M
START, END = 1785456000000, 1795824000000
VENUES = ('dukascopy_mt5_demo', 'pepperstone_mt5_demo')
SYMBOLS = ('XAUUSD', 'XAGUSD')


def canonical(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def sha(data): return hashlib.sha256(data).hexdigest()


def plan(venue, symbol, dataset, start=START, end=END, span=60*M):
    if venue not in VENUES or symbol not in SYMBOLS or not isinstance(dataset,str) or not dataset.isascii() or not dataset.replace('_','').isalnum() or len(dataset)>80:
        raise ValueError('invalid dataset identity')
    if any(type(x) is not int for x in (start,end,span)) or not 0<=start<end or start%M or end%M or not M<=span<=DAY or span%M:
        raise ValueError('invalid aligned history window')
    return dict(kind='R108_PLAN1',venue=venue,symbol=symbol,dataset=dataset,start_ms=start,end_ms=end,span_ms=span)


def windows(p):
    if p != plan(p['venue'],p['symbol'],p['dataset'],p['start_ms'],p['end_ms'],p['span_ms']):
        raise ValueError('plan mismatch')
    for a in range(p['start_ms'],p['end_ms'],p['span_ms']):yield a,min(a+p['span_ms'],p['end_ms'])


def publish(path, raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        try:f.write(raw);f.flush();os.fsync(f.fileno())
        except BaseException:tmp.unlink(missing_ok=True);raise
    try:
        try:os.link(tmp,path)
        except FileExistsError:
            if path.read_bytes()!=raw:raise ValueError('immutable ledger conflict')
    finally:tmp.unlink(missing_ok=True)


def page(p,a,b,rows):
    # Native response is preserved. No inference that a returned page is complete.
    if not isinstance(rows,list) or len(rows)>500000:raise ValueError('missing or oversized response')
    prev=a
    for r in rows:
        if not isinstance(r,list) or len(r)!=8 or type(r[5]) is not int or not prev<=r[5]<b:
            raise ValueError('invalid native row shape or time order')
        prev=r[5]
    body=dict(kind='R108_RETURNED1',plan_sha256=sha(canonical(p)),start_ms=a,end_ms=b,rows=rows)
    return dict(**body,payload_sha256=sha(canonical(body)))


def read_page(path,p,a,b):
    raw=path.read_bytes();obj=json.loads(raw)
    if raw!=canonical(page(p,a,b,obj['rows'])):raise ValueError('page identity or encoding mismatch')
    return obj,sha(raw)


def collect(root,p,fetch):
    """Callback supplies native in-window rows, or raises on failure. No login here."""
    intervals=list(windows(p));publish(root/'plan.json',canonical(p))
    stats=dict(fetched=0,cached=0,empty=0)
    for a,b in intervals:
        path=root/'pages'/f'{a}-{b}.json'
        if path.exists():obj,_=read_page(path,p,a,b);stats['cached']+=1
        else:
            obj=page(p,a,b,fetch(a,b));publish(path,canonical(obj));stats['fetched']+=1
        stats['empty']+=not obj['rows']
    return stats


def calendar(p, intervals):
    cursor=p['start_ms']
    for r in intervals:
        a,b,state,source=(r[k] for k in ('start_ms','end_ms','state','source'))
        if type(a) is not int or type(b) is not int or a!=cursor or not a<b<=p['end_ms'] or a%M or b%M or state not in ('OPEN','CLOSED','UNKNOWN') or not isinstance(source,str) or not source.strip():
            raise ValueError('invalid calendar partition')
        cursor=b
    if cursor!=p['end_ms']:raise ValueError('calendar incomplete')
    return dict(kind='R108_CALENDAR1',plan_sha256=sha(canonical(p)),intervals=intervals)


def audit(root,p,cal,expected_calendar_sha):
    intervals=list(windows(p))
    if (root/'plan.json').read_bytes()!=canonical(p):raise ValueError('plan changed')
    if sha(canonical(cal))!=expected_calendar_sha or cal!=calendar(p,cal['intervals']):raise ValueError('calendar pin mismatch')
    states=iter(cal['intervals']);state=next(states)
    counts=dict.fromkeys(('open_observed','open_empty','open_missing_page','closed_empty','closed_observed','closed_missing_page','unknown'),0)
    pins={}
    for a,b in intervals:
        path=root/'pages'/f'{a}-{b}.json';observed=set();present=path.exists()
        if present:
            obj,digest=read_page(path,p,a,b);pins[path.name]=digest
            observed={r[5]//M*M for r in obj['rows']}
        for t in range(a,b,M):
            while t>=state['end_ms']:state=next(states)
            s=state['state']
            k='unknown' if s=='UNKNOWN' else s.lower()+('_observed' if t in observed else '_empty' if present else '_missing_page')
            counts[k]+=1
    return dict(kind='R108_COVERAGE_DIAGNOSTIC1',plan_sha256=sha(canonical(p)),calendar_sha256=expected_calendar_sha,
                page_sha256=pins,quality_minutes=counts,calendar_days=(p['end_ms']-p['start_ms'])/DAY,
                market_coverage_verified=False,strategy_admission='HOLD')
