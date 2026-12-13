"""Offline H1 paired-price admission. No synthetic spread or execution authority."""
import argparse
import calendar as monthcal
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import lzma
import math
import struct
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlencode
from anonymous_ticks import UTC, LIMIT, decode
from anonymous_acquisition import acquire, get, store
from anonymous_stream import records
from calendar_corpus import Calendar

SYMBOLS=('EURUSD','GBPUSD','XAUUSD','XAGUSD')
MIN_H1=101
HOUR_MS=3600000
CANDLE=struct.Struct('>IIIIIf')

def need(ok,msg):
    if not ok: raise ValueError(msg)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

@dataclass(frozen=True)
class Pair:
    start: int  # UTC minute, opening boundary
    bid: tuple  # O,H,L,C
    ask: tuple

def valid(p):
    need(type(p.start) is int and p.start>0 and p.start%60==0,'H1 UTC alignment')
    for s in (p.bid,p.ask):
        need(len(s)==4 and all(math.isfinite(x) and x>0 for x in s)
             and s[2]<=min(s[0],s[3])<=max(s[0],s[3])<=s[1],'OHLC geometry')
    need(all(b<=a for b,a in zip(p.bid,p.ask)),'crossed bid/ask OHLC')
    return p

def utc_minute(t):
    need(t.tzinfo is not None and t.utcoffset()==dt.timedelta(0)
         and t.second==t.microsecond==0,'UTC timestamp')
    return int(t.timestamp())//60

def month_bounds(year,month):
    a=dt.datetime(year,month,1,tzinfo=UTC)
    return utc_minute(a),utc_minute(a+dt.timedelta(days=monthcal.monthrange(year,month)[1]))

def duka_urls(symbol,year,month):
    need(symbol in SYMBOLS and type(year) is int and type(month) is int,'instrument/month')
    month_bounds(year,month)
    base=f'https://datafeed.dukascopy.com/datafeed/{symbol}/{year}/{month-1:02d}/'
    return tuple(base+s+'_candles_hour_1.bi5' for s in ('BID','ASK'))

def duka_side(raw,year,month,divisor):
    need(type(divisor) is int and divisor>0 and 0<len(raw)<=LIMIT,'price divisor/archive')
    a,b=month_bounds(year,month)
    with lzma.LZMAFile(io.BytesIO(raw)) as f: data=f.read(LIMIT+1)
    need(0<len(data)<=LIMIT and len(data)%CANDLE.size==0,'BI5 H1 length')
    out={};last=-1
    for sec,o,c,l,h,v in CANDLE.iter_unpack(data):
        t=a+sec//60
        need(sec%3600==0 and a<=t<b and t>last
             and math.isfinite(v) and v>=0,'BI5 H1 order/volume')
        last=t
        # Some archives contain zero-activity placeholders: never count them.
        if v==0: continue
        out[t]=(o/divisor,h/divisor,l/divisor,c/divisor)
    return out

def duka_pairs(bid,ask,year,month,divisor):
    b=duka_side(bid,year,month,divisor)
    a=duka_side(ask,year,month,divisor)
    need(b.keys()==a.keys(),'unmatched Dukascopy price side')
    return [valid(Pair(t,b[t],a[t])) for t in b]

def csv_pairs(raw,*,schema,stamp_format,offset_minutes=0):
    """Explicit audited header mapping only; no heuristic spread conversion."""
    need(schema in ('fxcm','candl','paired_csv') and type(offset_minutes) is int
         and -1440<offset_minutes<1440 and 0<len(raw)<=LIMIT,'CSV schema/clock')
    if raw.startswith(b'\x1f\x8b'):
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f: raw=f.read(LIMIT+1)
    need(0<len(raw)<=LIMIT,'CSV size')
    reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    need(reader.fieldnames is not None,'CSV header')
    names={x.strip().lower():x for x in reader.fieldnames}
    need(len(names)==len(reader.fieldnames),'duplicate header')
    if schema=='fxcm':
        stamp='datetime'; bid=('bidopen','bidhigh','bidlow','bidclose')
        ask=('askopen','askhigh','asklow','askclose')
    elif schema=='candl':
        stamp='time'; bid=('open','high','low','close')
        ask=('ask_open','ask_high','ask_low','ask_close')
    else:
        stamp='time'; bid=('bid_open','bid_high','bid_low','bid_close')
        ask=('ask_open','ask_high','ask_low','ask_close')
    need(set((stamp,)+bid+ask)<=names.keys(),'both explicit OHLC sides required')
    zone=dt.timezone(dt.timedelta(minutes=offset_minutes))
    out=[]
    for r in reader:
        need(None not in r and all(r[k] is not None for k in reader.fieldnames),'CSV row width')
        t=dt.datetime.strptime(r[names[stamp]],stamp_format)
        need(t.tzinfo is None,'conflicting time zone')
        p=valid(Pair(utc_minute(t.replace(tzinfo=zone).astimezone(UTC)),
                     tuple(float(r[names[k]]) for k in bid),
                     tuple(float(r[names[k]]) for k in ask)))
        need(not out or p.start>out[-1].start,'duplicate/reversed H1')
        out.append(p)
    return out

def tick_pairs(quotes,cal,start,end,max_gap_ms):
    """Only full scheduled H1 windows, all 60 observed M1, gap and edges bounded.
    quotes: ordered (UTC ms,bid,ask), immutable verified source.
    """
    need(isinstance(cal,Calendar) and cal.start<=start<end<=cal.end
         and start%60==end%60==0 and type(max_gap_ms) is int and max_gap_ms>0,'tick bounds')
    out=[]; hour=None; seen=set(); last=-1; prev=-1; gap=0; b=a=None
    def finish():
        if hour is not None and len(seen)==60 and cal.expected(hour,hour+60)==60 and max(gap,(hour+60)*60000-last)<=max_gap_ms:
            out.append(valid(Pair(hour,tuple(b),tuple(a))))
    for t,bid,ask in quotes:
        need(type(t) is int and t>=prev and start*60000<=t<end*60000
             and cal.open(t//60000) and math.isfinite(bid) and math.isfinite(ask)
             and 0<bid<=ask,'tick order/calendar/price')
        h=t//HOUR_MS*60
        if h!=hour:
            finish();hour=h;seen=set();last=h*60000;gap=0
            b=[bid]*4;a=[ask]*4
        gap=max(gap,t-last);last=t;prev=t;seen.add(t//60000)
        for v,x in ((b,bid),(a,ask)):
            v[1]=max(v[1],x);v[2]=min(v[2],x);v[3]=x
    finish()
    return out

def qualify(pairs,cal,start,end,*,provider,symbol,lineage,raw_sha256,mode):
    """Structural sample gate only. No inference of feed identity or authenticity."""
    need(isinstance(cal,Calendar) and cal.start<=start<end<=cal.end
         and start%60==end%60==0 and end<=int(dt.datetime.now(UTC).timestamp())//60 and symbol in SYMBOLS and
         mode in ('tick-derived','native-paired-bar','mixed','unknown','sampled') and
         provider and lineage and raw_sha256 and all(isinstance(h,str) and len(h)==64
         and all(c in '0123456789abcdef' for c in h) for h in raw_sha256),'qualification identity')
    expected={t for t in range(start,end,60) if cal.expected(t,t+60)==60}
    seen=set();last=-1;partial=0
    for p in pairs:
        valid(p)
        need(start<=p.start<end and p.start>last and cal.expected(p.start,p.start+60)>0,
             'H1 chronology/window/calendar')
        last=p.start
        if p.start in expected:seen.add(p.start)
        else:partial+=1
    blockers=[]
    if len(seen)<MIN_H1:blockers.append('H1_COUNT_HOLD')
    if seen!=expected:blockers.append('H1_COVERAGE_HOLD')
    if mode in ('mixed','unknown','sampled'):blockers.append('LINEAGE_OR_SAMPLING_HOLD')
    return dict(schema='TBH1PAIRED01',provider=provider,symbol=symbol,lineage=lineage,mode=mode,
                start=start,end=end,calendar_id=cal.identity,raw_sha256=list(raw_sha256),
                expected_h1=len(expected),paired_h1=len(seen),partial_hours=partial,
                missing_h1=len(expected-seen),minimum=MIN_H1,blockers=blockers,
                status='H1_STRUCTURAL_PASS' if not blockers else 'HOLD',
                source_authenticated=False,execution_qualified=False,training_qualified=False)

def fetch_duka(root,symbol,year,month,divisor):
    urls=duka_urls(symbol,year,month)
    raws={};receipts={};failures={}
    # A missing BID must not suppress the ASK probe (and vice versa).
    # Never substitute the other side or publish a partial pair.
    for url,side in zip(urls,('bid','ask')):
        try:
            raw=get(url)
            receipts[side]=store(root,'dukascopy',symbol,raw,url,
                dict(kind='bar',interval='H1',year=year,month=month,side=side,divisor=divisor))
            raws[side]=raw
        except (OSError,ValueError) as e:
            failures[side]=f'{type(e).__name__}: {str(e)[:300]}'
    need(not failures,'Dukascopy side acquisition: '+json.dumps(
        dict(success={s:r['sha256'] for s,r in receipts.items()},failures=failures),
        sort_keys=True))
    pairs=duka_pairs(raws['bid'],raws['ask'],year,month,divisor)
    return pairs,[receipts[s]['sha256'] for s in ('bid','ask')]

def fetch_fxcm(root,symbol,year,week,stamp_format):
    need(symbol in SYMBOLS and 1<=week<=53,'symbol/week')
    day=dt.date(year,1,1).isoformat()
    url,raw=acquire('fxcm',symbol,day,kind='bar',interval='H1',week=week)
    r=store(root,'fxcm',symbol,raw,url,dict(start=day,end=day,kind='bar',interval='H1',hour=0,week=week))
    pairs=csv_pairs(raw,schema='fxcm',stamp_format=stamp_format)
    return pairs,[r['sha256']]

def ev_pairs(raw,year):
    """Documented EV .json.gz columns: ts,o,h,l,c,ao,ah,al,ac,v.
    Archive is a Dukascopy-derived H1 mirror, not a new execution feed.
    """
    need(type(year) is int and 2003<=year<dt.datetime.now(UTC).year
         and 0<len(raw)<=LIMIT and raw.startswith(b'\x1f\x8b'),'closed-year EV gzip')
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f: data=f.read(LIMIT+1)
    need(0<len(data)<=LIMIT,'EV payload bound')
    rows=json.loads(data)
    need(isinstance(rows,list) and rows,'EV row array')
    lo=utc_minute(dt.datetime(year,1,1,tzinfo=UTC))
    hi=utc_minute(dt.datetime(year+1,1,1,tzinfo=UTC))
    bkeys=('o','h','l','c');akeys=('ao','ah','al','ac')
    out=[];last=-1
    for r in rows:
        need(type(r) is dict and {'ts','v',*bkeys,*akeys}<=r.keys()
             and type(r['ts']) is int and r['ts']%3600==0
             and all(type(r[k]) in (int,float) and math.isfinite(r[k])
                     for k in ('v',)+bkeys+akeys) and r['v']>=0,'EV paired row schema')
        t=r['ts']//60
        need(lo<=t<hi and t>last,'EV year/order')
        last=t
        if r['v']==0:continue
        out.append(valid(Pair(t,tuple(r[k] for k in bkeys),tuple(r[k] for k in akeys))))
    return out

def fetch_ev(root,symbol,year):
    need(symbol in SYMBOLS and type(year) is int
         and 2003<=year<dt.datetime.now(UTC).year,'public closed-year EV H1 only')
    url=f'https://evtradelabs.com/api/simulator/data/{symbol}/H1/{year}.json.gz'
    raw=get(url)
    r=store(root,'evtradelabs',symbol,raw,url,dict(kind='bar',interval='H1',year=year))
    pairs=ev_pairs(raw,year)
    return pairs,[r['sha256']]

def fetch_candl(root,symbol,start,end):
    # The public UI exports inclusive dates (UTC milliseconds), one request
    # at a time. Mixed and synthetic lineage is always barred from admission.
    need(symbol in ('EURUSD','GBPUSD') and start%1440==end%1440==0
         and 0<end-start<=366*1440,'Candl supported symbol/date window')
    url='https://candlreplay.com/api/export?'+urlencode(
        dict(sym=symbol,tf='1H',**{'from':start*60000,'to':end*60000-1000}))
    raw=get(url)
    r=store(root,'candl',symbol,raw,url,dict(kind='bar',interval='H1',start=start,end=end))
    pairs=csv_pairs(raw,schema='candl',stamp_format='%Y-%m-%d %H:%M')
    return pairs,[r['sha256']]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('provider',choices=('dukascopy','fxcm','histdata','tickstream','candl','evtradelabs','paired_csv'))
    p.add_argument('--symbol',required=True,choices=SYMBOLS)
    p.add_argument('--calendar',required=True,help='JSON identity,start,end,sessions in UTC minutes')
    p.add_argument('--start',type=int,required=True);p.add_argument('--end',type=int,required=True)
    p.add_argument('--year',type=int);p.add_argument('--month',type=int);p.add_argument('--week',type=int)
    p.add_argument('--divisor',type=int);p.add_argument('--stamp-format',default='%Y-%m-%d %H:%M:%S')
    p.add_argument('--max-gap-ms',type=int,default=60000)
    p.add_argument('--file',type=Path);p.add_argument('--root',default='data/raw')
    p.add_argument('--pairs-out',type=Path,help='write paired CSV only on structural PASS; no overwrite')
    p.add_argument('--terms-reviewed',action='store_true')
    a=p.parse_args()
    need(a.terms_reviewed,'review provider terms first')
    c=json.loads(Path(a.calendar).read_text());c['sessions']=tuple(map(tuple,c['sessions']))
    cal=Calendar(**c)
    mode='native-paired-bar';lineage=a.provider
    if a.provider=='dukascopy':
        need((a.start,a.end)==month_bounds(a.year,a.month) and
             a.end<=int(dt.datetime.now(UTC).timestamp())//60,'completed archive month window')
        pairs,pins=fetch_duka(a.root,a.symbol,a.year,a.month,a.divisor)
    elif a.provider=='fxcm':
        pairs,pins=fetch_fxcm(a.root,a.symbol,a.year,a.week,a.stamp_format)
    elif a.provider=='histdata':
        need(a.year and a.month,'archive month required')
        start=dt.date(a.year,a.month,1).isoformat()
        url,raw=acquire('histdata',a.symbol,start)
        r=store(a.root,'histdata',a.symbol,raw,url,dict(start=start,end=start,kind='tick',interval='M1',hour=0,week=1))
        lo,hi=a.start*60000,a.end*60000
        quotes=((t.timestamp_ms,t.bid,t.ask) for t in decode('histdata',raw,symbol=a.symbol)
                if lo<=t.timestamp_ms<hi)
        pairs=tick_pairs(quotes,cal,a.start,a.end,a.max_gap_ms)
        pins=[r['sha256']];mode='unknown';lineage='histdata-unknown-upstream'
    elif a.provider=='tickstream':
        need(a.file is not None,'TBQSEQ01 input required')
        with a.file.open('rb') as src:
            h=hashlib.sha256()
            for chunk in iter(lambda:src.read(1024*1024),b''):h.update(chunk)
            src.seek(0)
            pairs=tick_pairs(((t,b,a) for _,t,b,a in records(src)),cal,a.start,a.end,a.max_gap_ms)
        pins=[h.hexdigest()];mode='unknown';lineage='unverified-tickstream'
    elif a.provider=='evtradelabs':
        need(type(a.year) is int and 2003<=a.year<dt.datetime.now(UTC).year,'EV archive year')
        lo=utc_minute(dt.datetime(a.year,1,1,tzinfo=UTC))
        hi=utc_minute(dt.datetime(a.year+1,1,1,tzinfo=UTC))
        need(lo<=a.start<a.end<=hi,'EV window inside archive year')
        if a.file is None:pairs,pins=fetch_ev(a.root,a.symbol,a.year)
        else:
            need(a.file.stat().st_size<=LIMIT,'EV raw bound')
            raw=a.file.read_bytes();pairs=ev_pairs(raw,a.year);pins=[digest(raw)];mode='unknown'
        pairs=[x for x in pairs if a.start<=x.start<a.end]
        lineage='dukascopy'
    elif a.provider=='candl' and a.file is None:
        pairs,pins=fetch_candl(a.root,a.symbol,a.start,a.end)
        mode='mixed';lineage='mixed-synthetic'
    else:
        need(a.file is not None and a.file.stat().st_size<=LIMIT,'bounded CSV input')
        raw=a.file.read_bytes()
        pairs=csv_pairs(raw,schema='candl' if a.provider=='candl' else 'paired_csv',stamp_format=a.stamp_format)
        pins=[digest(raw)];mode='mixed' if a.provider=='candl' else 'unknown'
        lineage='mixed-synthetic' if a.provider=='candl' else 'dukascopy' if a.provider=='evtradelabs' else 'unverified'
    report=qualify(pairs,cal,a.start,a.end,provider=a.provider,symbol=a.symbol,
                   lineage=lineage,raw_sha256=pins,mode=mode)
    report['count_pass']=report['paired_h1']>=MIN_H1
    report['coverage_pass']=report['missing_h1']==0 and report['expected_h1']>0
    report['mirror']=a.provider=='evtradelabs'
    cal_bytes=json.dumps(dict(identity=cal.identity,start=cal.start,end=cal.end,sessions=cal.sessions),sort_keys=True,separators=(',',':')).encode()
    report['calendar_sha256']=digest(cal_bytes)
    if a.pairs_out is not None and report['status']=='H1_STRUCTURAL_PASS':
        buf=io.StringIO();w=csv.writer(buf,lineterminator='\n')
        w.writerow(('utc_start_minute','bid_open','bid_high','bid_low','bid_close','ask_open','ask_high','ask_low','ask_close'))
        for x in pairs:
            if cal.expected(x.start,x.start+60)==60:w.writerow((x.start,*x.bid,*x.ask))
        raw=buf.getvalue().encode('ascii')
        with a.pairs_out.open('xb') as f:f.write(raw)
        report['paired_csv_sha256']=digest(raw)
    print(json.dumps(report,indent=2))
    return 0 if report['status']=='H1_STRUCTURAL_PASS' else 2

if __name__=='__main__':raise SystemExit(main())
