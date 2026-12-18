"""Independent diagnostic H1 reconstruction and exact native wire parity; never trains."""
import argparse
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import tempfile

RECORD = struct.Struct('<QQdd')
PAIR = struct.Struct('<Q8d')


def need(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def reference(src, start, end, sessions, maxgap):
    # Bounded by the 366-day caller window; actual observed minutes only.
    opened = {m for a, b in sessions for m in range(max(a, start), min(b, end))}
    expected = {h for h in range(start, end, 60)
                if all(m in opened for m in range(h, h+60))}
    count = 0
    def quotes():
        nonlocal count
        need(src.read(8) == b'TBQSEQ01', 'magic')
        last = 0
        while raw := src.read(RECORD.size):
            need(len(raw) == RECORD.size, 'truncation')
            i, t, b, a = RECORD.unpack(raw)
            need(i == count+1 and t > 0 and t >= last and t//60000 in opened and
                 math.isfinite(b) and math.isfinite(a) and 0 < b <= a, 'quote')
            count, last = i, t
            yield t, b, a
        need(count > 0, 'empty stream')
    pairs = []
    for h, group in itertools.groupby(quotes(), key=lambda q: q[0]//3600000*60):
        seen = set()
        first = True
        last = h*60000
        gap = 0
        for t, b, a in group:
            if first:
                bid, ask = [b]*4, [a]*4
                first = False
            for x, v in ((bid,b), (ask,a)):
                x[1], x[2], x[3] = max(x[1],v), min(x[2],v), v
            gap = max(gap, t-last)
            last = t
            seen.add(t//60000)
        if h in expected and len(seen) == 60 and max(gap,(h+60)*60000-last) <= maxgap:
            pairs.append(PAIR.pack(h,*bid,*ask))
    return count, len(expected), pairs


def run(report, calendar, stream, executable, output):
    report, calendar, stream, executable, output = map(Path,(report,calendar,stream,executable,output))
    raw_report, raw_calendar = report.read_bytes(), calendar.read_bytes()
    r, cal = json.loads(raw_report), json.loads(raw_calendar)
    c, h = r['corpus'], r['h1']
    need(r['schema']=='TBPROVIDEROFFLINE01' and r['status']=='DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD'
         and r['training_qualified'] is False and not r['blockers'] and
         c['schema']=='TBPROVIDERCORPUS01' and c['status']=='STRUCTURAL_PASS' and not c['blockers'], 'diagnostic report')
    canonical = json.dumps(cal,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    need(sha(canonical)==c['calendar_sha256'] and set(cal)=={'identity','start','end','sessions'}, 'calendar pin/schema')
    start,end,maxgap = c['start'],c['end'],c['max_gap_ms']
    need(all(type(x) is int for x in (start,end,maxgap,cal['start'],cal['end'],cal['identity'])) and
         0 < start < end <= (2**64-1)//60000 and start%60==end%60==0 and
         120*1440 <= end-start <= 366*1440 and 0<maxgap<2**64 and
         0<cal['identity'] and 0<=cal['start']<=start<end<=cal['end']<=(2**64-1)//60000, 'window')
    sessions=cal['sessions']
    need(type(sessions) is list and 0<len(sessions)<=1000000,'sessions')
    last=cal['start']
    for a,b in sessions:
        need(type(a) is int and type(b) is int and last<=a<b<=cal['end'],'session')
        last=b
    pin, exe_pin=digest(stream),digest(executable)
    need(pin==c['stream']['stream_sha256'],'stream pin')
    with stream.open('rb') as src:
        count, expected, pairs=reference(src,start,end,sessions,maxgap)
    need(count==c['stream']['count'] and h['schema']=='TBH1PAIRED01' and
         (h['provider'],h['symbol'],h['start'],h['end'],h['calendar_id'])==
         (c['provider'],c['symbol'],start,end,cal['identity']) and
         all(type(h[k]) is int for k in ('expected_h1','paired_h1','missing_h1')) and
         expected==h['expected_h1'] and len(pairs)==h['paired_h1'] and
         expected-len(pairs)==h['missing_h1']==0 and len(pairs)>=101,'reconstructed H1 coverage')
    wire=struct.pack('<Q',expected)+b''.join(pairs)
    with tempfile.TemporaryDirectory() as tmp:
        schedule=Path(tmp)/'calendar.bin'
        schedule.write_bytes(struct.pack('<QQQQ',start,end,len(sessions),maxgap)+
                             b''.join(struct.pack('<QQ',a,b) for a,b in sessions))
        native=Path(tmp)/'native.bin'
        with stream.open('rb') as src,native.open('wb') as dst:
            subprocess.run([str(executable.resolve()),str(schedule)],stdin=src,stdout=dst,check=True,timeout=3600)
        need(native.stat().st_size==len(wire) and native.read_bytes()==wire,'native H1 mismatch')
    need(digest(stream)==pin and digest(executable)==exe_pin and report.read_bytes()==raw_report and
         calendar.read_bytes()==raw_calendar,'input changed')
    result=dict(schema='TBH1NATIVEPARITY01',provider=c['provider'],symbol=c['symbol'],
                start=start,end=end,max_gap_ms=maxgap,stream_sha256=pin,calendar_sha256=c['calendar_sha256'],
                report_sha256=sha(raw_report),executable_sha256=exe_pin,paired_wire_sha256=sha(wire),
                quotes=count,expected_h1=expected,paired_h1=len(pairs),missing_h1=0,
                status='H1_BINARY_PARITY_PASS',source_authenticated=False,training_qualified=False)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        p=Path(tmp)/'result.json'
        with p.open('xb') as f:
            f.write(json.dumps(result,sort_keys=True).encode()+b'\n');f.flush();os.fsync(f.fileno())
        os.link(p,output)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('report','calendar','stream','executable','output'):
        p.add_argument('--'+k,type=Path,required=True)
    a=p.parse_args()
    run(a.report,a.calendar,a.stream,a.executable,a.output)
    return 2


if __name__=='__main__':raise SystemExit(main())
