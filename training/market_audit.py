"""Read-only audit of local R94 JForex paired ticks. Never certifies provenance."""
import argparse
import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import hashlib
import io
import json
from pathlib import Path
import re

M = 60000
DAY = 1440*M
MAX_BYTES = 256*1024*1024
MAX_PAGES = 200000
SYMBOLS = ('EURUSD','GBPUSD','XAUUSD','XAGUSD')
HEADER = ['epoch_ms','bid','ask','bid_volume','ask_volume']


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def fixed(text, positive):
    try:
        n = Decimal(text)*100000000
        need(n.is_finite() and int(positive)<=n<=2**63-1 and n==n.to_integral_value(), 'fixed point domain')
        return int(n)
    except InvalidOperation as e:
        raise ValueError('invalid decimal') from e


@dataclass
class Session:
    start: int
    end: int
    ticks: int = 0
    minutes: int = 0
    last_ms: int | None = None
    last_min: int | None = None
    run_start: int = 0
    max_run: int = 0
    max_h4: int = 0
    max_gap: int = 0

    def add(self,t):
        self.max_gap=max(self.max_gap,t-(self.start if self.last_ms is None else self.last_ms))
        self.last_ms=t;self.ticks+=1;m=t//M
        if m==self.last_min:return
        self.minutes+=1
        if self.last_min is None or m!=self.last_min+1:self.run_start=m
        self.last_min=m
        self.max_run=max(self.max_run,m-self.run_start+1)
        # Completed native UTC H4 buckets: starts aligned at minute % 240 == 0.
        self.max_h4=max(self.max_h4,(m+1)//240-(self.run_start+239)//240)

    def finish(self):
        self.max_gap=max(self.max_gap,self.end-(self.start if self.last_ms is None else self.last_ms))


def audit(root,manifest,*,max_gap_ms=60000,min_days=120):
    """Manifest pins page bytes and declares UTC open sessions, not authenticity.

    All hourly (or configured span) pages required, even empty closed pages.
    Count occupied open minutes and consecutive complete H4 bars, never fill gaps.
    Distinct same-ms bid/ask values are ambiguous for current strict replay.
    """
    m=manifest;symbol=m['symbol'];dataset=m['dataset'];start,end,span=(m[x] for x in ('start_ms','end_ms','span_ms'))
    need(m['source']=='dukascopy_demo' and symbol in SYMBOLS and isinstance(dataset,str) and re.fullmatch('[A-Za-z0-9_-]{1,80}',dataset),'dataset identity')
    need(all(type(v) is int for v in (start,end,span,max_gap_ms,min_days)) and 0<start<end<2**63 and start%M==end%M==0 and M<=span<=3600000 and span%M==0 and max_gap_ms>0 and min_days>=1,'window/policy')
    need((end-start+span-1)//span<=MAX_PAGES,'page count limit')
    sessions=[];prev=start
    for a,b in m['open_sessions']:
        need(type(a) is int and type(b) is int and prev<=a<b<=end and a%M==b%M==0,'session calendar')
        # Merge adjacent intervals; only real closed gaps should reset history.
        if sessions and sessions[-1].end==a:sessions[-1].end=b
        else:sessions.append(Session(a,b))
        prev=b
    need(bool(sessions),'empty session calendar')
    pins=m['sha256'];need(isinstance(pins,dict),'page pins')
    expected={f'{a}-{min(a+span,end)}.csv' for a in range(start,end,span)}
    need(set(pins)<=expected and all(isinstance(v,str) and re.fullmatch('[0-9a-f]{64}',v) for v in pins.values()),'unexpected page pin')
    root=Path(root)/symbol/dataset;missing=[];unpinned=[];verified=empty=ticks=identical=ambiguous=outside=0;last=None;s=0
    for a in range(start,end,span):
        b=min(a+span,end);name=f'{a}-{b}.csv';path=root/name
        if not path.is_file():missing.append(name);continue
        if name not in pins:unpinned.append(name);continue
        with path.open('rb') as f:raw=f.read(MAX_BYTES+1)
        need(len(raw)<=MAX_BYTES and hashlib.sha256(raw).hexdigest()==pins[name],f'{name}: page size/hash')
        stream=io.StringIO(raw.decode('ascii'),newline='');r=csv.reader(stream,strict=True)
        need(next(r,None)==['R94JFOREX1','dukascopy_demo',symbol,dataset,str(a),str(b),'SDK_RETURNED'] and next(r,None)==HEADER,f'{name}: header')
        count=0;last_t=a;footer=False
        for row in r:
            if row and row[0]=='END':
                need(row==['END',str(count)] and next(r,None) is None,f'{name}: footer');footer=True;break
            need(len(row)==5 and row[0].isdigit(),f'{name}: tick row')
            t=int(row[0]);bid,ask=fixed(row[1],True),fixed(row[2],True);fixed(row[3],False);fixed(row[4],False)
            need(last_t<=t<b and bid<=ask and count<2000000,f'{name}: time/quote domain')
            last_t=t;count+=1;ticks+=1
            while s<len(sessions) and t>=sessions[s].end:s+=1
            if s==len(sessions) or t<sessions[s].start:outside+=1;continue
            if last is not None and t==last[0]:
                if (bid,ask)==last[1:]:identical+=1
                else:ambiguous+=1
                last=(t,bid,ask);continue
            last=(t,bid,ask);sessions[s].add(t)
        need(footer,f'{name}: missing footer');verified+=1;empty+=count==0
    for x in sessions:x.finish()
    open_minutes=sum((x.end-x.start)//M for x in sessions);seen=sum(x.minutes for x in sessions)
    max_h4=max(x.max_h4 for x in sessions);max_gap=max(x.max_gap for x in sessions)
    reasons=[]
    if missing:reasons.append('MISSING_PAGES')
    if unpinned:reasons.append('UNPINNED_PAGES')
    if outside:reasons.append('CALENDAR_MISMATCH')
    if ambiguous:reasons.append('AMBIGUOUS_SAME_MS')
    if seen!=open_minutes:reasons.append('MISSING_OPEN_MINUTES')
    if max_gap>max_gap_ms:reasons.append('OPEN_QUOTE_GAP')
    if end-start<min_days*DAY:reasons.append('SHORT_HISTORY')
    if max_h4<50:reasons.append('NATIVE_H4_50_BLOCKED')
    if max_h4<200:reasons.append('NATIVE_H4_MA200_BLOCKED')
    return dict(symbol=symbol,dataset=dataset,expected_pages=len(expected),verified_pages=verified,empty_pages=empty,missing_pages=missing,unpinned_pages=unpinned,raw_ticks=ticks,identical_same_ms=identical,ambiguous_same_ms=ambiguous,outside_session_ticks=outside,open_minutes=open_minutes,observed_open_minutes=seen,max_open_gap_ms=max_gap,max_contiguous_m1=max(x.max_run for x in sessions),max_contiguous_h4=max_h4,calendar_days=(end-start)/DAY,reasons=reasons,status='HOLD' if reasons else 'STRUCTURAL_PASS',market_qualified=False)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('root',type=Path);p.add_argument('manifest',type=Path);p.add_argument('--max-gap-ms',type=int,default=60000);p.add_argument('--min-days',type=int,default=120)
    a=p.parse_args();report=audit(a.root,json.loads(a.manifest.read_text()),max_gap_ms=a.max_gap_ms,min_days=a.min_days);print(json.dumps(report,indent=2));return 2 if report['status']=='HOLD' else 0


if __name__=='__main__':raise SystemExit(main())
