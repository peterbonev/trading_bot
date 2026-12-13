"""7k: offline ratio formula and route parity, independent split reconstruction.

Inputs must be locally acquired, immutable diagnostic corpus files. No downloads,
labels, fitting or trading; generated packets are candidate features only.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import tempfile

from calendar_corpus import Calendar, decode, WIRE_BYTES
from anonymous_coverage import audit
from provider_real_parity import reference, digest
from ratio_formula_reference import Observer

ROW=struct.Struct('<QQdd')
BAR=struct.Struct('<Qdddd')
HEAD=struct.Struct('<QB')
BASES=('bid','ask','midpoint')


def need(ok,msg):
    if not ok:raise ValueError(msg)


def sha(raw):return hashlib.sha256(raw).hexdigest()


def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def clip(stream,target,start,end):
    """Filter original ordered ticks; preserve equal-ms order, reset ordinal."""
    count=seq=last=0
    with stream.open('rb') as src,target.open('xb') as out:
        need(src.read(8)==b'TBQSEQ01','magic');out.write(b'TBQSEQ01')
        while raw:=src.read(ROW.size):
            need(len(raw)==ROW.size,'truncated quote')
            i,t,b,a=ROW.unpack(raw)
            need(i==seq+1 and t>0 and t>=last and math.isfinite(b) and math.isfinite(a) and 0<b<=a,'quote')
            seq,last=i,t
            if start<=t//60000<end:
                count+=1;out.write(ROW.pack(count,t,b,a))
    need(count>0,'empty quote range')
    return count,seq


def equal_files(a,b):
    with a.open('rb') as x,b.open('rb') as y:
        while True:
            p,q=x.read(1048576),y.read(1048576)
            need(p==q,'quote-to-ratio route mismatch')
            if not p:return


def same(x,y):
    # Fixed tolerances, never tune to observed test results. Masks and all
    # integer metadata are exact. This is floating-point formula parity.
    return math.isclose(x,y,rel_tol=1e-8,abs_tol=1e-10)


def compare(bars,wire,sessions,identity,minimum,cadence,horizon,output=None):
    observer=Observer(sessions,identity,minimum);probes=ready=0;rows=[]
    opens=observer.open
    with bars.open('rb') as f,wire.open('rb') as native:
        while raw:=f.read(BAR.size):
            need(len(raw)==BAR.size,'bar size')
            bar=BAR.unpack(raw);observer.push(bar);t=bar[0]
            if t%cadence:continue
            probes+=1;head=native.read(HEAD.size)
            need(len(head)==HEAD.size,'missing native probe')
            origin,flag=HEAD.unpack(head);ref=observer.packet()
            need(origin==t and flag in (0,1) and bool(flag)==(ref is not None),'readiness mismatch at '+str(t))
            if not flag:continue
            raw_trend=native.read(32)
            need(len(raw_trend)==32 and struct.unpack('<4Q',raw_trend)==observer.trend(),'native trend mismatch')
            payload=native.read(WIRE_BYTES);packet=decode(payload)
            masks,ratios,trailing,meta=ref
            need(packet.origin==t and packet.masks==masks,'ratio masks/origin mismatch at '+str(t))
            need(all(same(a,b) for a,b in zip(packet.ratios,ratios)),'ratio formula mismatch at '+str(t))
            need(all(same(a,b) for a,b in zip(packet.trailing,trailing)),'trailing formula mismatch at '+str(t))
            need(all(a==b if i!=7 else same(a,b) for i,(a,b) in enumerate(zip(packet.calendar,meta))),'calendar metadata mismatch at '+str(t))
            ready+=1
            if output is not None and all(m+1 in opens for m in range(t,t+horizon)):
                # Conservative, fixed, intraday-only maximum future dependency.
                rows.append(dict(decision=t,feature_start=meta[1],label_end=t+horizon,packet_sha256=sha(payload)))
                output.write(payload)
        need(not native.read(1),'extra native output')
    need(probes>0 and ready>0,'no independently qualified ratio packets')
    return dict(probes=probes,ready=ready,rows=rows)


def replay(stream,executable,work,sessions,identity,start,end,basis,minimum,cadence,horizon,output=None):
    clipped=work/'quotes.bin';bars=work/'bars.bin';schedule=work/'calendar.bin'
    q,source_count=clip(stream,clipped,start,end)
    schedule.write_bytes(struct.pack('<6Q',start,end,identity,len(sessions),cadence,minimum)+
                         b''.join(struct.pack('<2Q',a,b) for a,b in sessions))
    with clipped.open('rb') as src,bars.open('wb') as dst:
        observed,bar_count=reference(src,dst,start,end,sessions,basis)
    need(observed==q and bar_count==sum(b-a for a,b in sessions),'actual M1 coverage')
    direct,native=work/'direct.bin',work/'native.bin'
    for mode,source,target in (('bars',bars,direct),(str(basis),clipped,native)):
        with source.open('rb') as src,target.open('wb') as dst:
            subprocess.run([str(executable.resolve()),str(schedule),mode],stdin=src,stdout=dst,check=True,timeout=7200)
    equal_files(direct,native)
    result=compare(bars,native,sessions,identity,minimum,cadence,horizon,output)
    return dict(result,quotes=q,source_quotes=source_count,bars=bar_count,wire_sha256=digest(native))


def run(report,calendar,stream,executable,output,train_end,calibration_end,embargo,horizon,minimum=50,cadence=60):
    report,calendar,stream,executable,output=map(Path,(report,calendar,stream,executable,output))
    raw_report,raw_cal=report.read_bytes(),calendar.read_bytes()
    r,cal=json.loads(raw_report),json.loads(raw_cal);c=r['corpus'];h=r['h1']
    need(r['schema']=='TBPROVIDEROFFLINE01' and r['status']=='DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD'
         and r['training_qualified'] is False and not r['blockers'] and c['status']=='STRUCTURAL_PASS' and
         not c['blockers'] and h['paired_h1']>=101 and h['missing_h1']==0,'diagnostic corpus')
    start,end,identity=c['start'],c['end'],cal['identity']
    need(all(type(v) is int for v in (start,end,identity,train_end,calibration_end,embargo,horizon,minimum,cadence)) and
         0<start<train_end<calibration_end<end<=(2**64-1)//60000 and 120*1440<=end-start<=366*1440 and
         0<identity<2**64 and 0<=embargo and 1<=horizon<=240 and 50<=minimum<=200 and cadence in (60,240)
         and all(t%cadence==0 for t in (start,end,train_end,calibration_end)),'partition policy')
    need(set(cal)=={'identity','start','end','sessions'} and sha(canonical(cal))==c['calendar_sha256']
         and cal['start']<=start<end<=cal['end'],'calendar pin')
    last=cal['start']
    for a,b in cal['sessions']:
        need(type(a) is int and type(b) is int and last<=a<b<=cal['end'],'calendar chronology');last=b
    def sessions(lo,hi):
        need(lo<hi,'empty split')
        out=[(max(lo,a),min(hi,b)) for a,b in cal['sessions'] if max(lo,a)<min(hi,b)]
        need(out,'empty split calendar')
        return out
    pin,exe_pin=digest(stream),digest(executable)
    need(pin==c['stream']['stream_sha256'],'stream pin')
    with stream.open('rb') as src:
        coverage=audit(src,Calendar(identity,cal['start'],cal['end'],tuple(map(tuple,cal['sessions']))),start,end,c['max_gap_ms'])
    need(coverage==c['coverage'] and coverage['structural_ready'],'independent full-window coverage recheck')
    basis=BASES.index(c['price_basis'])
    bounds=(('train',start,train_end),('calibration',train_end+embargo,calibration_end),('test',calibration_end+embargo,end))
    output.mkdir(exist_ok=False)
    summaries=[];splits=[]
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        tmp=Path(tmp)
        for i,name in enumerate(BASES):
            work=tmp/name;work.mkdir()
            x=replay(stream,executable,work,sessions(start,end),identity,start,end,i,minimum,cadence,horizon)
            need(x['source_quotes']==x['quotes']==c['stream']['count'] and x['bars']==c['coverage']['observed_open_minutes'],'whole corpus counts')
            summaries.append(dict(basis=name,**x))
        for name,lo,hi in bounds:
            work=tmp/('split-'+name);work.mkdir();target=work/'features.bin'
            with target.open('xb') as dst:
                x=replay(stream,executable,work,sessions(lo,hi),identity,lo,hi,basis,minimum,cadence,horizon,dst)
            need(x['rows'] and all(lo<=z['feature_start']<=z['decision']<z['label_end']<=hi for z in x['rows']),'split dependencies')
            splits.append(dict(name=name,start=lo,end=hi,features_sha256=digest(target),**x))
        need(digest(stream)==pin and digest(executable)==exe_pin and report.read_bytes()==raw_report and calendar.read_bytes()==raw_cal,'input changed')
        result=dict(schema='TBRATIOOFFLINE01',provider=c['provider'],symbol=c['symbol'],price_basis=c['price_basis'],
                    start=start,end=end,stream_sha256=pin,report_sha256=sha(raw_report),calendar_sha256=c['calendar_sha256'],
                    executable_sha256=exe_pin,minimum=minimum,cadence=cadence,horizon=horizon,embargo=embargo,
                    status='RATIO_FORMULA_AND_ROUTE_PASS',whole=summaries,splits=splits,
                    feature_dependencies_verified=True,labels_verified=False,source_authenticated=False,training_qualified=False)
        for s in splits:os.link(tmp/('split-'+s['name'])/'features.bin',output/(s['name']+'.bin'))
        marker=tmp/'result.json'
        with marker.open('xb') as f:f.write(canonical(result)+b'\n');f.flush();os.fsync(f.fileno())
        os.link(marker,output/'result.json')
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('report','calendar','stream','executable','output'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('train-end','calibration-end','embargo','horizon'):p.add_argument('--'+k,type=int,required=True)
    p.add_argument('--minimum',type=int,default=50);p.add_argument('--cadence',type=int,choices=(60,240),default=60)
    a=p.parse_args()
    run(a.report,a.calendar,a.stream,a.executable,a.output,a.train_end,a.calibration_end,a.embargo,a.horizon,a.minimum,a.cadence)
    return 2


if __name__=='__main__':raise SystemExit(main())
