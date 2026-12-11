"""MT5 flag-aware diagnostic candles. Never an R95 or execution admission artifact."""
import argparse
import json
from pathlib import Path
from r93.tick_store import bounds, canonical, immutable
from r105.mt5_capture import METALS, START, END, sha
from r105.import_mt5 import decode
from r106.audit import audit, freshness, BID, ASK

MINUTE = 60000
FRAMES = {'M1': 1, 'M5': 5, 'M15': 15, 'H1': 60, 'H4': 240, 'D1': 1440}
COUNTS = ('snapshots', 'bid_updates', 'ask_updates', 'trade_only', 'unknown_age', 'stale', 'mid_samples', 'observed_minutes', 'mid_minutes', 'minutes')
PRICES = ('bid', 'ask', 'mid2')


def blank(a, b):
    return dict(start_ms=a, end_ms=b, **dict.fromkeys(PRICES), **dict.fromkeys(COUNTS, 0))


def add(bar, key, value):
    old = bar[key]
    bar[key] = [value]*4 if old is None else [old[0], max(old[1], value), min(old[2], value), value]


def aggregate(bar, minute):
    for key in PRICES:
        x, y = bar[key], minute[key]
        if y is not None:
            bar[key] = y.copy() if x is None else [x[0], max(x[1],y[1]), min(x[2],y[2]), y[3]]
    for key in COUNTS:
        bar[key] += minute[key]


def candles(events, start, end, scale, max_age):
    """Ordered (UTC ms, bid units, ask units, native flags); no initial age assumption."""
    bounds(start,end)
    if start%MINUTE or end%MINUTE or type(scale) is not int or scale<=0 or type(max_age) is not int or max_age<0:
        raise ValueError('invalid candle parameters')
    stream=iter(events); ev=next(stream,None); times=[None,None]; prev=None; acc={}
    for t in range(start,end,MINUTE):
        m=blank(t,t+MINUTE);m['minutes']=1
        while ev is not None and ev[0]<t+MINUTE:
            ts,b,a,f=ev
            if any(type(x) is not int for x in ev) or ts<t or not 0<b<=a or f<=0 or f & ~126:
                raise ValueError('invalid event')
            if prev is not None and (ts<prev[0] or (b!=prev[1] and not f&BID) or (a!=prev[2] and not f&ASK)):
                raise ValueError('invalid sequence or flag')
            prev=ev;m['snapshots']+=1
            for i,(mask,key,price) in enumerate(((BID,'bid',b),(ASK,'ask',a))):
                if f&mask:
                    times[i]=ts;m[key+'_updates']+=1;add(m,key,price)
            if not f&(BID|ASK):m['trade_only']+=1
            if None in times:m['unknown_age']+=1
            elif ts-min(times)>max_age:m['stale']+=1
            elif f&(BID|ASK):m['mid_samples']+=1;add(m,'mid2',b+a)
            ev=next(stream,None)
        m['observed_minutes']=int(bool(m['bid_updates'] or m['ask_updates']))
        m['mid_minutes']=int(bool(m['mid_samples']))
        for frame,n in FRAMES.items():
            span=n*MINUTE;a=t//span*span;bar=acc.setdefault(frame,blank(a,a+span))
            aggregate(bar,m)
            if m['end_ms']==bar['end_ms']:
                yield dict(**acc.pop(frame),frame=frame,available_at_ms=bar['end_ms'],price_scale=scale,mid2_scale=2*scale,
                           full_window=bar['minutes']==n,all_minutes_mid_observed=bar['mid_minutes']==n,
                           status='OBSERVED' if bar['mid_samples'] else 'NO_FRESH_MID',market_coverage_verified=False)
    if ev is not None:raise ValueError('event outside half-open window')


def build(root, venue, dataset, expected, max_age, out):
    evidence=audit(root,venue,dataset,expected,max_age)
    result=dict(kind='R107_MT5_DIAGNOSTIC1',venue=venue,dataset=dataset,manifest_sha256=expected,
                start_ms=START,end_ms=END,max_age_ms=max_age,frame_alignment='UTC',market_coverage_verified=False,
                strategy_admission='HOLD',symbols={})
    for symbol in METALS:
        base=root/venue/symbol/dataset;raw_manifest=(base/'manifest.json').read_bytes()
        if sha(raw_manifest)!=expected:raise ValueError('manifest changed')
        m=json.loads(raw_manifest);raw=(base/'raw'/f'{START}-{END}.json').read_bytes()
        if sha(raw)!=m['pages'][symbol]['sha256']:raise ValueError('native source changed')
        page=json.loads(raw);scale,bid,ask=decode(page,m,symbol)
        observed=freshness(page['rows'],bid,ask,max_age)
        if any(evidence['symbols'][symbol][k]!=v for k,v in observed.items()):raise ValueError('audit mismatch')
        flags=(r[6] for r in page['rows'] if r[5]<END)
        rows=list(candles(((b[0],b[1],a[1],f) for b,a,f in zip(bid,ask,flags,strict=True)),START,END,scale,max_age))
        minute=[r for r in rows if r['frame']=='M1']
        for key in ('snapshots','bid_updates','ask_updates','trade_only','unknown_age','stale','mid_samples'):
            if sum(r[key] for r in minute)!=observed['fresh_quote_events' if key=='mid_samples' else key]:raise ValueError('candle reconciliation failed')
        result['symbols'][symbol]=dict(source_sha256=sha(raw),audit=evidence['symbols'][symbol],candles=rows)
    data=canonical(result);immutable(out,data)
    return dict(decision='DIAGNOSTIC_CANDLES_PASS',strategy_admission='HOLD',sha256=sha(data),counts={s:len(v['candles']) for s,v in result['symbols'].items()})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('root','output'):p.add_argument('--'+name,type=Path,required=True)
    for name in ('venue','dataset','manifest-sha'):p.add_argument('--'+name,required=True)
    p.add_argument('--max-age-ms',type=int,default=1000)
    a=p.parse_args();print(json.dumps(build(a.root,a.venue,a.dataset,a.manifest_sha,a.max_age_ms,a.output),indent=2))
