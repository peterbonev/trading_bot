"""Offline external research feed contracts. No network or order authority."""
import math
import re
from datetime import datetime, timezone
from bisect import bisect_right

METALS={'XAUUSDT':'XAU','XAGUSDT':'XAG','XPTUSDT':'XPT','XPDUSDT':'XPD','COPPERUSDT':'COPPER'}
COUNTRIES={'US','EMU','GB'}
IMPACT={'NONE':0,'LOW':1,'MEDIUM':2,'HIGH':3}
POTENCY={'ZERO':1,'K':1000,'M':1000000,'B':1000000000,'T':1000000000000,None:1}

def need(ok,msg):
    if not ok: raise ValueError(msg)

def integer(x):
    return type(x) is int and 0<x<2**64

def real(x):
    return type(x) in (int,float) and math.isfinite(x)

def utc_ms(s):
    need(type(s) is str and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,3})?(?:Z|\+00:00)',s),'UTC timestamp required')
    d=datetime.fromisoformat(s.replace('Z','+00:00'))
    delta=d-datetime(1970,1,1,tzinfo=timezone.utc)
    n=delta.days*86400000+delta.seconds*1000+delta.microseconds//1000
    need(integer(n),'timestamp bounds')
    return n

def catalogue(payload):
    """Discover candidates only; never equate contract with OTC spot/CFD."""
    rows=[];seen=set()
    for s in payload['symbols']:
        symbol=s['symbol']
        if symbol not in METALS:continue
        need(symbol not in seen,'duplicate contract');seen.add(symbol)
        need(s['baseAsset']==METALS[symbol] and s['quoteAsset']=='USDT' and
             s['underlyingType']=='COMMODITY' and s['contractType']=='TRADIFI_PERPETUAL' and
             integer(s['onboardDate']),'contract identity')
        if s['status']!='TRADING':continue
        rows.append(dict(venue='binance',feed='um_tradfi',instrument=symbol,settlement='USDT',
                         listed_ms=s['onboardDate'],execution_qualified=False,
                         historical_bbo_qualified=False))
    return sorted(rows,key=lambda x:x['instrument'])

def archive_plan(symbol,start_ms,end_ms,listed_ms):
    """Local operator discovery plan, not actual archive availability."""
    need(symbol in METALS and all(integer(v) for v in (start_ms,end_ms,listed_ms)) and
         listed_ms<=start_ms<end_ms,'archive scope')
    return dict(symbol=symbol,root='https://data.binance.vision/data/futures/um/',
                candidates=['daily/bookTicker/'+symbol+'/', 'monthly/bookTicker/'+symbol+'/'],
                start_ms=start_ms,end_ms=end_ms,minimum_paired_h1=101,
                actual_coverage_verified=False,execution_qualified=False)

def observed_book(rows,symbol,start_ms,end_ms,max_gap_ms):
    """Audit immutable observed full top-of-book rows, not trades or klines.
    Requires caller-authenticated exchange timestamps and archive continuity.
    Returns diagnostics only. No forward fill or artificial bid/ask.
    """
    need(symbol in METALS and all(integer(v) for v in (start_ms,end_ms,max_gap_ms)) and
         start_ms<end_ms,'quote scope')
    last=start_ms;previous_id=0;hours=set();count=0;gap=0
    for r in rows:
        need(set(r)=={'symbol','update_id','event_ms','bid','ask','bid_qty','ask_qty'} and
             r['symbol']==symbol and integer(r['update_id']) and integer(r['event_ms']) and
             r['update_id']>previous_id and last<=r['event_ms']<end_ms and
             all(real(r[k]) and r[k]>0 for k in ('bid','ask','bid_qty','ask_qty')) and
             r['bid']<=r['ask'],'invalid observed BBO')
        gap=max(gap,r['event_ms']-last)
        previous_id,last=r['update_id'],r['event_ms'];count+=1
        hours.add(last//3600000)
    gap=max(gap,end_ms-last)
    return dict(symbol=symbol,observed_quotes=count,observed_paired_h1=len(hours),
                max_gap_ms=gap,diagnostic_sample_pass=count>0 and len(hours)>=101 and gap<=max_gap_ms,
                historical_bbo_qualified=False,execution_qualified=False)

def macro_snapshot(event,observed_at,source_id):
    """Point-in-time macro observation. Capture time must be real and reviewed.
    Historical revised releases do not become known at the original event time.
    No publication availability is inferred from the economic calendar date.
    """
    need(type(source_id) is str and bool(source_id.strip()),'source identity')
    published=utc_ms(event['date']);known=utc_ms(observed_at)
    need(event['country'] in COUNTRIES and event['impact'] in IMPACT and
         type(event['name']) is str and event['name'].strip(),'event scope')
    potency=event.get('potency');need(potency in POTENCY,'unknown magnitude')
    vals={}
    for k in ('actual','consensus','previous','revised','surprise'):
        v=event.get(k)
        need(v is None or real(v),'invalid macro number')
        if k in ('actual','revised','surprise') and known<published:
            need(v is None,'future release value')
        vals[k]=None if v is None else v*(1 if k=='surprise' else POTENCY[potency])
        need(vals[k] is None or real(vals[k]),'scaled macro number')
    unit=event.get('surprise_unit')
    need(vals['surprise'] is None or unit in ('%','pp'),'surprise unit')
    return dict(source_id=source_id,country=event['country'],name=event['name'],
                period_date=event.get('period_date'),event_ms=published,known_ms=known,
                impact=IMPACT[event['impact']],metric_unit=event.get('metric_unit'),
                surprise_unit=unit,**vals)

def asof_macro(snapshots,decision_ms):
    """Latest actually observed version per event, strictly before decision."""
    need(integer(decision_ms),'decision time')
    seen=set();latest={}
    for x in snapshots:
        need(integer(x['known_ms']) and integer(x['event_ms']),'macro chronology')
        k=(x['source_id'],x['country'],x['name'],x['period_date'],x['event_ms'])
        v=(k,x['known_ms']);need(v not in seen,'ambiguous macro version');seen.add(v)
        if x['known_ms']>=decision_ms:continue
        if k not in latest or x['known_ms']>latest[k]['known_ms']:latest[k]=x
    return sorted(latest.values(),key=lambda x:(x['event_ms'],x['source_id'],x['country'],x['name'],str(x['period_date'])))
