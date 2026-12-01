"""Bounded diagnostic paired-tick replay through original R147/R95/R97 code."""
import argparse
from collections import Counter
from itertools import groupby
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'r147'))
from r147.events import Quote,Stream,Technical,MAX_GAP,MINUTE,FRAMES,TECH_FRAMES
from r147.forecast import Scheduler
from r166.histdata import audit,paired,require,SYMBOLS
from r166.window import months,START,END,DAY


def encoded(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()+b'\n'


def interval(start,evaluate,end):
    require(all(type(x) is int and x%MINUTE==0 for x in (start,evaluate,end)) and
            0<=start<=evaluate<end<=evaluate+120*DAY and evaluate-start<=120*DAY,'INTERVAL')


def sources(directory,symbol,pins,start,evaluate,end):
    interval(start,evaluate,end)
    require(symbol in SYMBOLS,'SYMBOL')
    # R166 month helper requires hour alignment; this input contract uses whole UTC hours.
    expected=months(evaluate,end)
    if start<evaluate:expected=tuple(dict.fromkeys(months(start,evaluate)+expected))
    require(type(pins) is dict and set(pins)==set(expected),'MONTH_SET')
    directory=Path(directory);receipts=[]
    for m in expected:
        path=directory/f'DAT_ASCII_{symbol}_T_{m}.zip'
        receipts.append((path,audit(path,symbol,m,pins[m])))
    def records():
        for path,r in receipts:
            for t,b,a in paired(path,r):
                if start<=t<end:yield t,b,a
    return records(),[r for _,r in receipts]


def scan(records,symbol,start,evaluate,end,*,predictor=None):
    """One symbol, one pass, no fills. Predictor is synchronous diagnostic only.
    Retain equal-time provider order. Reset original stream, indicators and forecast
    state on gaps > MAX_GAP. No unfinished final bar is flushed. Any exception
    prevents publication of a result. No qualification from caller-supplied rows.
    """
    interval(start,evaluate,end);require(symbol in SYMBOLS,'SYMBOL')
    label=symbol[:3]+'/'+symbol[3:];epoch=1;stream=Stream(epoch,label);tech=Technical()
    count=Counter();bars=Counter();good=Counter();ready=Counter();origins=Counter();h=hashlib.sha256();fh=hashlib.sha256();th=hashlib.sha256()
    def wrapped(n,t,x,horizon):
        count['forecast_attempts']+=1
        return predictor(n,t,x,horizon)
    scheduler=Scheduler(wrapped) if predictor is not None else None
    last=None;last_eval=None;sequence=0
    for item in records:
        require(isinstance(item,(tuple,list)) and len(item)==3 and all(type(x) is int for x in item),'TICK')
        t,b,a=item;require(start<=t<end and (last is None or t>=last),'TIME_ORDER')
        q=Quote(epoch,sequence+1,label,t,b,a);q.validate()
        if last is not None and t-last>MAX_GAP:
            count['long_gap_resets']+=1;count['long_gap_ms']+=t-last
            count['discarded_open_minutes']+=int(stream.minute is not None)
            count['discarded_higher_windows']+=len(stream.acc)
            if scheduler is not None:count['forecast_failures']+=scheduler.failures
            epoch+=1;stream=Stream(epoch,label);tech=Technical();scheduler=Scheduler(wrapped) if predictor is not None else None
            q=Quote(epoch,sequence+1,label,t,b,a)
        sequence+=1;count['ticks']+=1
        if t==last:count['duplicate_timestamps']+=1
        if t>=evaluate:
            count['evaluation_ticks']+=1
            if t//MINUTE!=last_eval:count['evaluation_observed_minutes']+=1;last_eval=t//MINUTE
        last=t
        rows=stream.push(q)
        for at,group in groupby(rows,key=lambda r:r['end_ms']):
            batch=list(group)
            # Completed bar's end is not a receipt time. Use observing quote stamp.
            require(all(r['observed_at_ms']==t and r['end_ms']==at<=t for r in batch),'OBSERVATION')
            noms=tech.push(batch)
            if scheduler is not None:scheduler.push(batch)
            for r in batch:
                f=r['frame'];bars[f]+=1
                complete=r['full_window'] and r['all_minutes_mid_observed'] and r['mid2'] is not None
                if complete:good[f]+=1
                h.update(encoded(r))
                if f in TECH_FRAMES:
                    feature=tech.features[f].get(at)
                    if feature is not None:
                        from dataclasses import asdict
                        th.update(encoded(dict(frame=f,epoch=epoch,observed_at=t,feature=asdict(feature))))
                        if feature.regime!=0:ready[f+'_regime']+=1
                        if feature.momentum is not None:ready[f+'_momentum']+=1
                n={'M1':1,'M5':5}.get(f)
                if scheduler is not None and n and at in scheduler.pred[n]:
                    seen,forecast=scheduler.pred[n][at];origins[f]+=1
                    fh.update(encoded(dict(epoch=epoch,frame=f,origin=at,observed_at=seen,forecast=forecast)))
            available=False
            if scheduler is not None and at>=evaluate and at% (5*MINUTE)==0 and t-at<=MINUTE:
                e=scheduler.evidence(at,t)
                # No use of two forecast origins first observed at the decision quote.
                available=e is not None and all(scheduler.pred[n][origin][0]<t for n in (1,5) for origin in (at-n*MINUTE,at-2*n*MINUTE))
                count['forecast_checks']+=1;count['forecast_ready']+=int(available)
            for nomination in noms:
                count['technical_nominations']+=1
                if at>=evaluate and t-at<=MINUTE:
                    count['timely_evaluation_nominations']+=1
                    count['nomination_forecast_ready']+=int(available)
                th.update(encoded(dict(epoch=epoch,nomination=nomination,quote_sequence=sequence,forecast_ready=available)))
    if scheduler is not None:count['forecast_failures']+=scheduler.failures
    count['terminal_open_minutes']=int(stream.minute is not None);count['terminal_higher_windows']=len(stream.acc)
    return dict(kind='R167_PAIRED_DIAGNOSTIC1',symbol=symbol,start_ms=start,evaluation_start_ms=evaluate,end_ms=end,
                counts=dict(count),candles={f:bars[f] for f in FRAMES},complete_candles={f:good[f] for f in FRAMES},technical_readiness=dict(ready),forecast_origins=dict(origins),
                candle_sha256=h.hexdigest(),technical_sha256=th.hexdigest(),forecast_sha256=fh.hexdigest(),
                predictor_invoked=bool(count['forecast_attempts']),forecast_availability='SYNCHRONOUS_DIAGNOSTIC_ONLY',data_qualified=False,forecast_qualified=False,execution_enabled=False,admission='HOLD')


def run(directory,symbol,pins,start,evaluate,end,*,model=None):
    predictor=None;model_status='NOT_REQUESTED'
    if model is not None:
        from r166.model_probe import probe
        status=probe(model);require(status['reason']=='CPU_SMOKE_PASS','MODEL_HOLD:'+status['reason'])
        from r119.switch import LongTimestral
        m=LongTimestral(model);require(m.session.get_providers()==['CPUExecutionProvider'],'CPU_ONLY')
        predictor=lambda n,t,x,h:m.predict(x,h)[0];model_status='PINNED_CPU_DIAGNOSTIC'
    records,receipts=sources(directory,symbol,pins,start,evaluate,end)
    out=scan(records,symbol,start,evaluate,end,predictor=predictor)
    out.update(venue='histdata_generic_ascii_ticks',source_receipts_sha256=hashlib.sha256(encoded(receipts)).hexdigest(),model_status=model_status)
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('directory','symbol','pins'):p.add_argument('--'+k,required=True)
    p.add_argument('--start-ms',type=int,required=True,help='warmup start in UTC ms, hour aligned')
    p.add_argument('--evaluation-start-ms',type=int,default=START);p.add_argument('--end-ms',type=int,default=END);p.add_argument('--model');a=p.parse_args()
    print(json.dumps(run(a.directory,a.symbol,json.loads(Path(a.pins).read_text()),a.start_ms,a.evaluation_start_ms,a.end_ms,model=a.model),sort_keys=True,indent=2))
