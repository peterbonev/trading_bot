"""Diagnostic cTrader reconstructed-state parity; never an admission report."""
import hashlib
import itertools
import json
import math
from pathlib import Path
import struct
import subprocess
import tempfile

ROW=struct.Struct('<QQdd')
BAR=struct.Struct('<Qdddd')
PAIR=struct.Struct('<Q8d')


def need(ok,msg):
    if not ok:raise ValueError(msg)


def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def pin(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


def run(bundle,calendar,m1,h1,trusted):
    bundle=Path(bundle);calendar,m1,h1=map(Path,(calendar,m1,h1))
    paths=dict(report=bundle/'report.json',stream=bundle/'quotes.tbq',sidecar=bundle/'quotes.evidence.jsonl',calendar=calendar,m1=m1,h1=h1)
    need({k:digest(v) for k,v in paths.items()}==trusted,'artifact pins')
    r=json.loads(paths['report'].read_bytes());cal=json.loads(calendar.read_bytes());d=r['diagnostic']
    need(r['schema']=='TBCTRADERSTATESTREAM01' and r['status']=='RECONSTRUCTED_STREAM_DIAGNOSTIC_ONLY' and
         all(r[k] is False for k in ('source_authenticated','execution_qualified','training_qualified','production_qualified')) and
         r['stream_sha256']==trusted['stream'] and r['sidecar_sha256']==trusted['sidecar'] and
         r['calendar_sha256']==pin(cal) and d['paired_h1']>=101,'diagnostic scope')
    start,end=r['start_ms']//60000,r['end_ms']//60000;gap=r['gap_ms']
    need(r['start_ms']==start*60000 and r['end_ms']==end*60000 and 0<start<end and start%60==end%60==0 and
         end-start<=366*1440 and type(gap) is int and 0<gap<=60000 and cal['start']<=start<end<=cal['end'],'window')
    sessions=[];last=cal['start']
    for a,b in cal['sessions']:
        need(type(a) is int and type(b) is int and last<=a<b<=cal['end'],'calendar');last=b
        if max(a,start)<min(b,end):sessions.append((max(a,start),min(b,end)))
    opened={m for a,b in sessions for m in range(a,b)}
    hours={h for h in range(start,end,60) if all(m in opened for m in range(h,h+60))}
    need(len(hours)==d['paired_h1'] and bool(opened),'paired H1 calendar')
    def quotes():
        seq=last=0
        with paths['stream'].open('rb') as f:
            need(f.read(8)==b'TBQSEQ01','magic')
            while raw:=f.read(ROW.size):
                need(len(raw)==ROW.size,'truncated quote');i,t,b,a=ROW.unpack(raw)
                need(i==seq+1 and t>last and t//60000 in opened and math.isfinite(b) and math.isfinite(a) and 0<b<=a,'quote')
                seq,last=i,t;yield t,b,a
        need(seq==d['quotes'],'quote count')
    def native(exe,schedule,args,expected):
        with paths['stream'].open('rb') as src:
            z=subprocess.run([str(exe.resolve()),str(schedule),*args],stdin=src,stdout=subprocess.PIPE,check=True,timeout=600)
        need(z.stdout==expected,'native wire mismatch');return hashlib.sha256(expected).hexdigest()
    def ohlc(x):return x[0],max(x),min(x),x[-1]
    m1rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        schedule=Path(tmp)/'calendar.bin';intervals=b''.join(struct.pack('<QQ',a,b) for a,b in sessions)
        schedule.write_bytes(struct.pack('<QQQ',start,end,len(sessions))+intervals)
        for basis,name in enumerate(('bid','ask','midpoint')):
            expected=bytearray();seen=set()
            for m,group in itertools.groupby(quotes(),key=lambda x:x[0]//60000):
                values=[(b,a,b+(a-b)*.5)[basis] for _,b,a in group]
                expected.extend(BAR.pack(m+1,*ohlc(values)));seen.add(m)
            need(seen==opened,'missing M1')
            m1rows.append(dict(basis=name,bars=len(seen),sha256=native(m1,schedule,[str(basis)],expected)))
        schedule.write_bytes(struct.pack('<QQQQ',start,end,len(sessions),gap)+intervals)
        expected=bytearray(struct.pack('<Q',len(hours)));seen=set()
        for h,group in itertools.groupby(quotes(),key=lambda x:x[0]//3600000*60):
            rows=list(group)
            if h not in hours:continue
            times=[h*60000]+[t for t,_,_ in rows]+[(h+60)*60000]
            need(len({t//60000 for t,_,_ in rows})==60 and max(b-a for a,b in zip(times,times[1:]))<=gap,'H1 coverage')
            expected.extend(PAIR.pack(h,*ohlc([b for _,b,_ in rows]),*ohlc([a for _,_,a in rows])));seen.add(h)
        need(seen==hours,'missing H1');h1pin=native(h1,schedule,[],expected)
    need({k:digest(v) for k,v in paths.items()}==trusted,'inputs changed')
    return dict(schema='TBCTRADERDIAGNOSTICPARITY01',pins=trusted,quotes=d['quotes'],m1=m1rows,paired_h1=len(hours),h1_sha256=h1pin,
                status='NATIVE_BAR_PARITY_PASS_ADMISSION_HOLD',mathematical_ratio_parity_verified=False,
                source_authenticated=False,execution_qualified=False,training_qualified=False,production_qualified=False)
