"""Calendar ABI-2 expert supervision from qualified local quotes.

Uses the frozen eight expert definitions and causal ARIMA auxiliary teacher.
No data acquisition, synthetic market bars, fitting or trading. This is a
separate expert objective, NOT the four-arm economic objective or full bank.
"""
import argparse
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import numpy as np
from calendar_corpus import decode, WIRE_BYTES
from expert_targets import expert_targets, Bar, LabelPolicy
from arima_teacher import fit_teacher
from provider_ratio_qualification import replay, BAR, HEAD, BASES, canonical
from provider_real_parity import digest

HORIZONS=(5,15,30,60)
OBJECTIVE=dict(schema='TBCALENDAREXPERTOBJECTIVE01',target='frozen_eight_experts_and_causal_arima',
               horizons=list(HORIZONS),deadband_bps=1.,variance_low=.8,variance_high=1.25,onset_bars=3)


def need(ok,message):
    if not ok:raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def view(wire):
    p=decode(wire)
    return SimpleNamespace(origin=p.origin,values=np.array(p.ratios,dtype=np.float64).reshape(6,55),
        valid=np.array([(m>>i)&1 for m in p.masks for i in range(55)],dtype=bool).reshape(6,55))


def targets(origin,past,future,endpoints):
    """Frozen target semantics; independent native packet parity is upstream."""
    p=view(origin);end=[view(x) for x in endpoints]
    y,m=expert_targets(p,past,future,end,LabelPolicy())
    a=fit_teacher([(b.minute*60000,b.c) for b in past],p.origin*60000)
    need(a.fit_end_ms==p.origin*60000 and a.info_start_ms==past[0].minute*60000,
         'ARIMA dependency')
    return dict(expert_y=y.tolist(),expert_mask=m.tolist(),arima_forecast_bps=list(a.forecast_bps))


def collect_packets(path,needed):
    out={}
    with path.open('rb') as f:
        last=0
        while raw:=f.read(HEAD.size):
            need(len(raw)==HEAD.size,'teacher probe header')
            t,ready=HEAD.unpack(raw)
            need(t>last and t%5==0 and ready in (0,1),'teacher probe order')
            last=t
            if not ready:continue
            trend=f.read(32);wire=f.read(WIRE_BYTES)
            need(len(trend)==32 and len(wire)==WIRE_BYTES,'teacher packet size')
            if t in needed:
                need(decode(wire).origin==t,'teacher packet origin');out[t]=wire
    need(set(out)==needed,'missing independently qualified teacher endpoint')
    return out


def collect_bars(path,needed):
    out={}
    with path.open('rb') as f:
        last=0
        while raw:=f.read(BAR.size):
            need(len(raw)==BAR.size,'teacher bar size')
            t,o,h,l,c=BAR.unpack(raw)
            need(t>last,'teacher bar order');last=t
            if t in needed:out[t]=Bar(t,o,h,l,c)
    need(set(out)==needed,'missing observed teacher bar')
    return out


def generate(ratio,split,calendar,stream,features,executable,cost,objective,output):
    ratio,calendar,stream,features,executable,cost,objective,output=map(Path,
        (ratio,calendar,stream,features,executable,cost,objective,output))
    raw_ratio,raw_cal,raw_objective=ratio.read_bytes(),calendar.read_bytes(),objective.read_bytes()
    r,cal=json.loads(raw_ratio),json.loads(raw_cal)
    need(json.loads(raw_objective)==OBJECTIVE,'frozen expert objective required')
    need(r['schema']=='TBRATIOOFFLINE01' and r['status']=='RATIO_FORMULA_AND_ROUTE_PASS' and
         r['feature_dependencies_verified'] is True and r['training_qualified'] is False and
         r['horizon']>=60 and r['cadence'] in (60,240) and sha(canonical(cal))==r['calendar_sha256'],
         'qualified ratio scope')
    s,=[x for x in r['splits'] if x['name']==split]
    lo,hi=s['start'],s['end'];rows=s['rows']
    pins=dict(stream=digest(stream),features=digest(features),executable=digest(executable),cost=digest(cost))
    need(pins['stream']==r['stream_sha256'] and pins['features']==s['features_sha256'] and
         pins['executable']==r['executable_sha256'] and rows and
         features.stat().st_size==len(rows)*WIRE_BYTES,'actual artifact pins')
    sessions=[(max(lo,a),min(hi,b)) for a,b in cal['sessions'] if max(lo,a)<min(hi,b)]
    need(sessions and cal['start']<=lo<hi<=cal['end'],'fold calendar')
    origins=[x['decision'] for x in rows]
    need(origins==sorted(set(origins)) and all(lo<=x['feature_start']<=x['decision']-60 and
         x['decision']%r['cadence']==0 and x['decision']+60<=x['label_end']<=hi for x in rows),
         'purged expert dependency')
    packet_times={t+h for t in origins for h in (0,*HORIZONS)}
    bar_times={t+j for t in origins for j in range(-60,61)}
    output.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        tmp=Path(tmp)
        qualification=replay(stream,executable,tmp,sessions,cal['identity'],lo,hi,
                              BASES.index(r['price_basis']),r['minimum'],5,1)
        need(qualification['source_quotes']==s['source_quotes'] and
             qualification['quotes']==s['quotes'] and qualification['bars']==s['bars'],
             'teacher fold coverage mismatch')
        packets=collect_packets(tmp/'native.bin',packet_times)
        bars=collect_bars(tmp/'bars.bin',bar_times)
        out=[]
        with features.open('rb') as f:
            for x in rows:
                t=x['decision'];wire=f.read(WIRE_BYTES)
                need(wire==packets[t] and sha(wire)==x['packet_sha256'] and
                     decode(wire).calendar[1]==x['feature_start'],'native teacher origin parity')
                past=[bars[j] for j in range(t-60,t+1)]
                future=[bars[j] for j in range(t+1,t+61)]
                target=targets(wire,past,future,[packets[t+h] for h in HORIZONS])
                out.append(dict(decision=t,packet_sha256=x['packet_sha256'],label_end=t+60,target=target))
            need(not f.read(1),'extra feature bytes')
        packet_path=output/'teacher_packets.bin';bar_path=output/'teacher_bars.bin'
        with packet_path.open('xb') as f:
            for t in sorted(packets):f.write(packets[t])
        with bar_path.open('xb') as f:
            for t in sorted(bars):
                b=bars[t];f.write(BAR.pack(b.minute,b.o,b.h,b.l,b.c))
        need(all(digest(p)==pins[k] for k,p in (('stream',stream),('features',features),
             ('executable',executable),('cost',cost))) and ratio.read_bytes()==raw_ratio and
             calendar.read_bytes()==raw_cal and objective.read_bytes()==raw_objective,'teacher input changed')
        receipt=dict(schema='TBEXPERTTEACHERRECEIPT01',split=split,provider=r['provider'],symbol=r['symbol'],
            ratio_sha256=sha(raw_ratio),objective_sha256=sha(raw_objective),calendar_sha256=r['calendar_sha256'],
            **{k+'_sha256':v for k,v in pins.items()},teacher_packets_sha256=digest(packet_path),
            teacher_bars_sha256=digest(bar_path),native_qualification=qualification,
            candidates=len(out),training_qualified=False)
        receipt_path=output/'teacher_receipt.json'
        with receipt_path.open('xb') as f:f.write(canonical(receipt))
        receipt_pin=digest(receipt_path)
        for x in out:x['replay_receipt_sha256']=receipt_pin
        result=dict(schema='TBLABELS01',provider=r['provider'],symbol=r['symbol'],split=split,
            stream_sha256=pins['stream'],features_sha256=pins['features'],cost_sha256=pins['cost'],
            objective_sha256=sha(raw_objective),generator_sha256=digest(Path(__file__)),rows=out)
        with (output/'labels.json').open('xb') as f:f.write(canonical(result))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ('ratio','calendar','stream','features','executable','cost','objective','output'):
        p.add_argument('--'+key,type=Path,required=True)
    p.add_argument('--split',choices=('train','calibration','test'),required=True)
    a=p.parse_args()
    generate(a.ratio,a.split,a.calendar,a.stream,a.features,a.executable,a.cost,a.objective,a.output)
    return 2


if __name__=='__main__':raise SystemExit(main())
