"""Independently compare raw SDK quote rows, binary pages and completed sample candles.
Not a session-calendar, market-completeness or trading-profitability gate.
"""
import csv
import hashlib
import json
from collections import Counter
from decimal import Decimal
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'r93'))
from tick_store import Store, Stream
START=1795780800000
END=1795781400000
SCALE=10**8
DATASET='demo_sample_v1'
FRAMES={'M1':60000,'M5':300000}

def require(condition,reason):
    if not condition:raise ValueError(reason)

def scale(s):
    v=Decimal(s)*SCALE
    require(v.is_finite() and v==v.to_integral_value(),'nonexact quote')
    return int(v)

def ohlc(values):
    return [values[0],max(values),min(values),values[-1]] if values else None

def audit(root,raw_root,symbol,candle):
    name=f'{START}-{END}.csv'
    raw=(raw_root/symbol/DATASET/name).read_bytes()
    lines=raw.decode('ascii').splitlines()
    require(lines[0]==f'R94JFOREX1,dukascopy_demo,{symbol},{DATASET},{START},{END},SDK_RETURNED','raw identity')
    require(lines[1]=='epoch_ms,bid,ask,bid_volume,ask_volume','header')
    rows=[]
    prev=START
    for r in csv.reader(lines[2:-1],strict=True):
        require(len(r)==5,'row width')
        t=int(r[0]); b,a,bv,av=map(scale,r[1:])
        require(prev<=t<END and 0<b<=a and min(bv,av)>=0,'invalid quote or ordering')
        rows.append((t,b,a,bv,av));prev=t
    require(rows and lines[-1]==f'END,{len(rows)}','count')
    sha=hashlib.sha256(raw).hexdigest()
    for side,pi,vi in (('bid',1,3),('ask',2,4)):
        page=Store(root,Stream('dukascopy_demo',symbol,side,DATASET,SCALE,SCALE)).read(START,END)
        require(not page.has_more and page.source_sha256==sha,'page provenance')
        require(list(page.rows)==[(r[0],r[pi],r[vi]) for r in rows],'binary replay mismatch')
    receipt=json.loads((root/'dukascopy_demo'/symbol/DATASET/'receipts'/name.replace('.csv','.json')).read_text())
    require(receipt['source_sha256']==sha and receipt['paired_ticks']==len(rows) and receipt['market_coverage_verified'] is False,'receipt')
    data=candle.read_bytes().splitlines(keepends=True)
    header=json.loads(data[0]); footer=json.loads(data[-1])
    require(header['symbol']==symbol and header['paired'] is True and header['start_ms']==START and header['end_ms']==END,'candle identity')
    require(hashlib.sha256(b''.join(data[:-1])).hexdigest()==footer['content_sha256'],'candle digest')
    seen=set()
    counts=Counter()
    for line in data[1:-1]:
        bar=json.loads(line);f=bar['frame'];a=bar['start_ms'];b=bar['end_ms']
        require(f in FRAMES and START<=a<b<=END and a%FRAMES[f]==0 and b-a==FRAMES[f] and (f,a) not in seen,'bar geometry')
        seen.add((f,a));counts[f]+=1
        events=[r for r in rows if a<=r[0]<b]
        minutes=len({r[0]//60000 for r in events})
        for key,vals in [('bid',[r[1] for r in events]),('ask',[r[2] for r in events]),('mid2',[r[1]+r[2] for r in events])]:
            require(bar[key]==ohlc(vals),'OHLC mismatch')
        require(bar['bid_updates']==bar['ask_updates']==bar['mid_samples']==len(events),'event counts')
        require(bar['observed_minutes']==bar['mid_minutes']==minutes,'minute coverage')
        require(bar['available_at_ms']==b and bar['full_window'] is True and bar['market_coverage_verified'] is False,'availability')
        require(all(bar[k]==0 for k in ('missing_events','crossed_events','stale_events','ambiguous_batches')),'event quality')
    require(counts==Counter(M1=10,M5=2),'missing candles')
    require(footer['counts']=={'M1':10,'M5':2,'M15':0,'H1':0,'H4':0,'D1':0},'footer count')
    result={'symbol':symbol,'paired_ticks':len(rows),'observed_minutes':len({r[0]//60000 for r in rows}),
            'same_millisecond_adjacent':sum(a[0]==b[0] for a,b in zip(rows,rows[1:])),
            'candle_counts':dict(counts),'raw_sha256':sha,'candle_sha256':hashlib.sha256(candle.read_bytes()).hexdigest(),
            'sample_integrity':'PASS','market_coverage_verified':False}
    return result
if __name__=='__main__':
    base=ROOT/'local_data'/'r114k'
    symbol=sys.argv[1]
    require(symbol in ('XAUUSD','XAGUSD'),'symbol')
    raw_root=base/(sys.argv[2] if len(sys.argv)>2 else 'raw')
    print(json.dumps(audit(base/'store',raw_root,symbol,base/(symbol.lower()+'-candles.jsonl')),sort_keys=True))
