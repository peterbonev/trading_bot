"""R95 causal observed-event candles; no trading or market completeness claim."""
import argparse
import hashlib
import itertools
import json
import os
import sys
import tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'r93'))
from tick_store import Store, Stream, bounds, identifier, canonical, digest, syncdir, mkdir_durable

MINUTE=60000
FRAMES={'M1':1,'M5':5,'M15':15,'H1':60,'H4':240,'D1':1440}


def checked(rows,start,end):
    prev=start
    for row in rows:
        if len(row)!=3 or any(type(x) is not int for x in row): raise ValueError('invalid record')
        t,p,v=row
        if not prev<=t<end or p<=0 or v < -1: raise ValueError('invalid record or ordering')
        prev=t;yield row


def events(bid,ask,start,end,paired):
    """Paired SDK quotes retain sequence. Independent sides only have batch-final midpoints."""
    b=checked(bid,start,end);a=checked(ask,start,end)
    if paired:
        for x,y in itertools.zip_longest(b,a):
            if x is None or y is None or x[0]!=y[0] or x[1]>y[1]: raise ValueError('broken paired SDK quote')
            yield x[0],(x[1],),(y[1],),False
    else:
        import heapq
        merged=heapq.merge(((t,0,p) for t,p,_ in b),((t,1,p) for t,p,_ in a),key=lambda x:x[0])
        for t,group in itertools.groupby(merged,key=lambda x:x[0]):
            sides=[[],[]]
            for _,s,p in group:sides[s].append(p)
            yield t,tuple(sides[0]),tuple(sides[1]),bool(sides[0] and sides[1])


def add(ohlc,p):
    if ohlc is None:return [p,p,p,p]
    o,h,l,c=ohlc;return [o,max(h,p),min(l,p),p]


def merge(x,y):
    if y is None:return x
    if x is None:return y.copy()
    return [x[0],max(x[1],y[1]),min(x[2],y[2]),y[3]]


def blank(start,end):
    return dict(start_ms=start,end_ms=end,bid=None,ask=None,mid2=None,bid_updates=0,ask_updates=0,mid_samples=0,missing_events=0,stale_events=0,crossed_events=0,ambiguous_batches=0,observed_minutes=0,mid_minutes=0,minutes=0)


COUNTS=('bid_updates','ask_updates','mid_samples','missing_events','stale_events','crossed_events','ambiguous_batches','observed_minutes','mid_minutes','minutes')


def minute_bars(bid,ask,start,end,max_age,paired=False):
    bounds(start,end)
    if start%MINUTE or end%MINUTE or type(max_age) is not int or max_age<0:raise ValueError('minute aligned interval and nonnegative age required')
    stream=iter(events(bid,ask,start,end,paired));ev=next(stream,None)
    latest=[None,None];times=[None,None]
    for t in range(start,end,MINUTE):
        bar=blank(t,t+MINUTE);bar['minutes']=1
        while ev is not None and ev[0]<t+MINUTE:
            ts,b,a,amb=ev
            for i,(name,values) in enumerate((('bid',b),('ask',a))):
                for p in values:bar[name]=add(bar[name],p)
                bar[name+'_updates']+=len(values)
                if values:latest[i]=values[-1];times[i]=ts
            bar['ambiguous_batches']+=int(amb)
            if None in latest:bar['missing_events']+=1
            elif ts-min(times)>max_age:bar['stale_events']+=1
            elif latest[0]>latest[1]:bar['crossed_events']+=1
            else:
                bar['mid2']=add(bar['mid2'],sum(latest));bar['mid_samples']+=1
            ev=next(stream,None)
        bar['observed_minutes']=int(bool(bar['bid_updates'] or bar['ask_updates']))
        bar['mid_minutes']=int(bool(bar['mid_samples']))
        yield bar


def finish(bar,frame,price_scale):
    expected=(bar['end_ms']-bar['start_ms'])//MINUTE
    return {**bar,'frame':frame,'available_at_ms':bar['end_ms'],'price_scale':price_scale,'mid2_scale':2*price_scale,
            'expected_minutes':expected,'full_window':bar['minutes']==expected,
            'all_minutes_mid_observed':bar['mid_minutes']==expected,
            'market_coverage_verified':False,
            'status':'OBSERVED' if bar['mid_samples'] else ('SIDE_ONLY' if bar['observed_minutes'] else 'NO_EVENTS')}


def candles(bid,ask,start,end,max_age,price_scale,paired=False):
    if type(price_scale) is not int or price_scale<=0:raise ValueError('invalid price scale')
    acc={}
    for m in minute_bars(bid,ask,start,end,max_age,paired):
        for f,n in FRAMES.items():
            span=n*MINUTE;t=m['start_ms']//span*span
            bar=acc.setdefault(f,blank(t,t+span))
            for key in ('bid','ask','mid2'):bar[key]=merge(bar[key],m[key])
            for key in COUNTS:bar[key]+=m[key]
            if m['end_ms']==bar['end_ms']:
                yield finish(acc.pop(f),f,price_scale)
    # Never publish an unfinished higher timeframe as a completed candle.
    # The leading partial window may finish on-grid but is flagged full_window=false.


def open_stream(root,venue,symbol,contract,side):
    base=Path(root)/venue/symbol/contract/side
    data=json.loads((base/'stream.json').read_text())
    s=Stream(**data)
    if (s.venue,s.symbol,s.contract,s.side)!=(venue,symbol,contract,side):raise ValueError('stream identity mismatch')
    return Store(root,s)


def check_pairs(bid,ask,start,end,span):
    """R94 requires an immutable pair receipt linked to both leaves and raw export."""
    base=bid.root.parent
    for a in range(start,end,span):
        b=min(a+span,end);stem=f'{a}-{b}'
        r=json.loads((base/'receipts'/f'{stem}.json').read_text())
        x,y=bid.read(a,b),ask.read(a,b)
        raw=base/'raw'/f'{stem}.csv'
        with raw.open('rb') as f: sha=hashlib.file_digest(f,'sha256').hexdigest()
        if (r.get('symbol'),r.get('dataset'),r.get('start'),r.get('end'))!=(bid.stream.symbol,bid.stream.contract,a,b) or r.get('sdk_returned') is not True or x.has_more or y.has_more or r.get('source_sha256')!=sha or x.source_sha256!=sha or y.source_sha256!=sha or r.get('paired_ticks')!=len(x.rows) or len(x.rows)!=len(y.rows):raise ValueError('invalid pair receipt')


def build(root,venue,symbol,contract,start,end,span,max_age,out):
    bounds(start,end)
    if start%MINUTE or end%MINUTE or not 1<=span<=604800000:raise ValueError('invalid aligned interval or page span')
    for s in (venue,symbol,contract):identifier(s)
    if venue not in ('dukascopy_demo','pepperstone_demo'):raise ValueError('venue pairing semantics not defined')
    bid,ask=(open_stream(root,venue,symbol,contract,s) for s in ('bid','ask'))
    if bid.stream.price_scale!=ask.stream.price_scale:raise ValueError('price scale mismatch')
    paired=venue=='dukascopy_demo'
    if paired:check_pairs(bid,ask,start,end,span)
    out=Path(out);mkdir_durable(out.parent)
    header=dict(kind='R95_CANDLES1',venue=venue,symbol=symbol,contract=contract,start_ms=start,end_ms=end,span_ms=span,max_age_ms=max_age,paired=paired,market_coverage_verified=False,frame_alignment='UTC',price_scale=bid.stream.price_scale)
    counts=dict.fromkeys(FRAMES,0);h=hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=out.parent,prefix='.pending-',delete=False) as f:
        tmp=Path(f.name)
        try:
            def write(obj):
                data=canonical(obj)+b'\n';f.write(data);h.update(data)
            write(header)
            for row in candles(bid.replay(start,end,span),ask.replay(start,end,span),start,end,max_age,bid.stream.price_scale,paired):
                counts[row['frame']]+=1;write(row)
            f.write(canonical(dict(kind='END',counts=counts,content_sha256=h.hexdigest()))+b'\n');f.flush();os.fsync(f.fileno())
        except BaseException:tmp.unlink(missing_ok=True);raise
    try:
        try:os.link(tmp,out)
        except FileExistsError:
            with tmp.open('rb') as a,out.open('rb') as b:
                if hashlib.file_digest(a,'sha256').digest()!=hashlib.file_digest(b,'sha256').digest():raise ValueError('immutable output conflict')
        syncdir(out.parent)
    finally:tmp.unlink(missing_ok=True)
    return counts


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ('root','venue','symbol','contract','output'):p.add_argument('--'+name,required=True)
    for name in ('start-ms','end-ms','span-ms'):p.add_argument('--'+name,type=int,required=True)
    p.add_argument('--max-age-ms',type=int,default=1000)
    a=p.parse_args();print(build(a.root,a.venue,a.symbol,a.contract,a.start_ms,a.end_ms,a.span_ms,a.max_age_ms,a.output))
