"""Local Binance BBO and funding qualification; no network or order submission."""
import csv
import hashlib
import io
import re
import zipfile
from decimal import Decimal
from pathlib import Path
from external_research_feeds import METALS, need, integer

HEADER=['update_id','best_bid_price','best_bid_qty','best_ask_price','best_ask_qty','transaction_time','event_time']

def decimal(v,positive=False):
    need(type(v) is str and re.fullmatch(r'-?\d+(?:\.\d+)?',v) is not None,'decimal field')
    d=Decimal(v)
    need(not positive or d>0,'positive decimal required')
    return d

def uint(v):
    need(type(v) is str and v.isascii() and v.isdigit() and integer(int(v)),'uint field')
    return int(v)

def archive_rows(path,sha256,symbol,start_ms,end_ms,max_uncompressed=2**30):
    """Read verified local ZIP, with known schema and filename; never repair time.
    Event time is the earliest observable exchange time, not local arrival.
    """
    path=Path(path)
    need(symbol in METALS and integer(start_ms) and integer(end_ms) and start_ms<end_ms,'scope')
    need(re.fullmatch(r'[0-9a-f]{64}',sha256) is not None,'checksum format')
    need(re.fullmatch(re.escape(symbol)+r'-bookTicker-\d{4}-\d{2}(?:-\d{2})?\.zip',path.name) is not None,'archive name')
    with path.open('rb') as raw:
        need(hashlib.file_digest(raw,'sha256').hexdigest()==sha256,'archive checksum')
        raw.seek(0)
        with zipfile.ZipFile(raw) as z:
            files=z.infolist()
            need(len(files)==1 and files[0].filename==path.stem+'.csv' and
                 0<files[0].file_size<=max_uncompressed,'archive member')
            with z.open(files[0]) as member,io.TextIOWrapper(member,encoding='utf-8',newline='') as f:
                rows=csv.reader(f)
                need(next(rows,None)==HEADER,'bookTicker header')
                prev_time=start_ms;prev_id=0;count=0
                for row in rows:
                    need(len(row)==7,'bookTicker row width')
                    u,b,bq,a,aq,t,e=row
                    u,t,e=map(uint,(u,t,e))
                    b,bq,a,aq=[decimal(x,True) for x in (b,bq,a,aq)]
                    need(start_ms<=t<=e<end_ms and prev_time<=e and prev_id<u and b<=a,'quote chronology or crossed book')
                    prev_time,prev_id=e,u;count+=1
                    yield dict(symbol=symbol,update_id=u,transaction_ms=t,event_ms=e,bid=b,ask=a,bid_qty=bq,ask_qty=aq)
                need(count>0,'empty archive')
        raw.seek(0)
        need(hashlib.file_digest(raw,'sha256').hexdigest()==sha256,'archive changed')

def coverage(rows,sessions,max_gap_ms):
    """Scheduled open intervals in UTC ms, sorted, hour aligned.
    Counts every scheduled H1; no fabricated quotes across closures.
    """
    hour=3600000
    need(integer(max_gap_ms) and bool(sessions),'coverage policy')
    expected=set();previous_end=0
    for a,b in sessions:
        need(integer(a) and integer(b) and a<b and previous_end<=a and a%hour==b%hour==0,'session bounds')
        expected.update(range(a,b,hour));previous_end=b
    hits={};previous=None;symbol=None
    for x in rows:
        t=x['event_ms'];key=t-t%hour
        need(integer(t) and key in expected and (previous is None or t>=previous),'unexpected session quote')
        need(symbol is None or x['symbol']==symbol,'mixed symbol')
        symbol=x['symbol'];previous=t
        if key not in hits:hits[key]=[t,t,t-key]
        else:
            h=hits[key];h[2]=max(h[2],t-h[1]);h[1]=t
    gaps=[max(h[2],k+hour-h[1]) for k,h in hits.items()]
    missing=expected-hits.keys()
    return dict(expected_h1=len(expected),paired_h1=len(hits),missing_h1=len(missing),
                max_observed_hour_gap_ms=max(gaps,default=None),
                diagnostic_pass=not missing and len(hits)>=101 and max(gaps,default=max_gap_ms+1)<=max_gap_ms,
                training_qualified=False,execution_qualified=False)

def settled_cost(side,qty,entry,exit,open_ms,close_ms,entry_fee,exit_fee,
                 expected_funding_ms,funding_rows,symbol):
    """Linear USDT settlement. Prices are actual side fills, fees are rates.
    Funding roster must be independently complete; equality with fill is HOLD.
    """
    need(side in ('LONG','SHORT') and symbol in METALS and integer(open_ms) and integer(close_ms) and open_ms<close_ms,'settlement scope')
    q,p0,p1=[decimal(v,True) for v in (qty,entry,exit)]
    f0,f1=[decimal(v) for v in (entry_fee,exit_fee)]
    need(0<=f0<1 and 0<=f1<1,'fee bounds')
    times=list(expected_funding_ms)
    need(all(integer(t) and open_ms<t<close_ms for t in times) and times==sorted(set(times)),'funding roster')
    rows=list(funding_rows)
    need([r['fundingTime'] for r in rows]==times and all(r['symbol']==symbol for r in rows),'missing or mixed funding')
    sign=Decimal(1 if side=='LONG' else -1)
    gross=sign*q*(p1-p0)
    fee=q*(p0*f0+p1*f1)
    funding=sum((sign*q*decimal(r['markPrice'],True)*decimal(r['fundingRate']) for r in rows),Decimal(0))
    net=gross-fee-funding
    return dict(gross_usdt=str(gross),fees_usdt=str(fee),funding_paid_usdt=str(funding),
                net_usdt=str(net),net_bps=str(net/(q*p0)*10000),execution_qualified=False)
