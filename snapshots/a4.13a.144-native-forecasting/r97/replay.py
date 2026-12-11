"""R97 admitted-candle oracle replay; no strategy orders or profitability claim."""
import argparse
import datetime as dt
import hashlib
import json
import math
import shutil
import sys
import tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'r96')]
from coverage_gate import audit
from r88_trend_oracle import contexts, Controller, TrendTimestralCPU
from r84_timestral5m_adapter import MODEL_SHA256

HOUR=3600000
UTC=dt.timezone.utc

def instant(ms): return dt.datetime.fromtimestamp(ms/1000, UTC)


def load_completed(path):
    """Use full UTC bars with observations; closed slots remain missing."""
    out={f: {} for f in ('H1','H4','D1')}
    with Path(path).open() as f:
        next(f)
        for line in f:
            r=json.loads(line); frame=r.get('frame')
            if frame not in out or not r['full_window'] or r['mid2'] is None: continue
            out[frame][instant(r['start_ms'])]=tuple(x/r['mid2_scale'] for x in r['mid2'])
    return out


def indicators(rows):
    """Provisional research proxy, not reconstructed R83. EMA and Wilder ATR on observed bars."""
    ema=None; prev=None; tr=[]; atr=None; out={}
    for t,(o,h,l,c) in sorted(rows.items()):
        ema=[c]*3 if ema is None else [x+2/(n+1)*(c-x) for x,n in zip(ema,(12,26,50))]
        v=h-l if prev is None else max(h-l,abs(h-prev),abs(l-prev));prev=c
        if atr is None:
            tr.append(v)
            if len(tr)==14:atr=sum(tr)/14
        else:atr=(13*atr+v)/14
        d=1 if ema[0]>ema[1] and c>ema[2] else -1 if ema[0]<ema[1] and c<ema[2] else 0
        out[t]=(c,atr,d if len(out)>=49 else 0)
    return out


def schedule(bars,start,end):
    """At each H1 close use only the last completed H4/D1 clock slot; no stale carry."""
    ind={f:indicators(rows) for f,rows in bars.items()}
    for ms in range((start//HOUR+1)*HOUR,end+1,HOUR):
        t=instant(ms); h=ind['H1'].get(t-dt.timedelta(hours=1))
        h4=ind['H4'].get(instant(ms//(4*HOUR)*(4*HOUR)-4*HOUR))
        d1=ind['D1'].get(instant(ms//(24*HOUR)*(24*HOUR)-24*HOUR))
        direction=h4[2] if h and h4 and d1 and h4[2]==d1[2] else 0
        yield dict(at=t,direction=direction,price=h[0] if h else None,atr=h[1] if h else None)


def forecast_rows(bars, origins, model, batch=16):
    if type(batch) is not int or not 1<=batch<=256:raise ValueError('invalid batch')
    times=[r['at'] for r in origins]
    if any(a>=b for a,b in zip(times,times[1:])):raise ValueError('unordered or duplicate origins')
    results={}
    for frame,minutes,horizon in [('H1',60,4),('H4',240,3)]:
        closes={t:x[3] for t,x in bars[frame].items()}
        eligible=[t for t in times if minutes==60 or t.hour%4==0]
        tt,xx=contexts(closes,eligible,minutes); predictions={}
        for i in range(0,len(tt),batch):
            q=model.predict(xx[i:i+batch],horizon)
            if q.shape!=(len(tt[i:i+batch]),horizon,21):raise ValueError('forecast shape mismatch')
            for t,z in zip(tt[i:i+batch],q):predictions[t]=z
        results[frame]=predictions
    ctl=Controller();out=[]
    for r in origins:
        t=r['at']; q=results['H1'].get(t); g=results['H4'].get(t)
        w=ctl.update(t,r['direction'],r['price'] or 0.,r['atr'] or 0.,q,g)
        out.append(dict(at=t.isoformat(),direction=w.direction,state=w.state,reason=w.reason,h1_available=q is not None,h4_available=g is not None))
    return out


def run(candles_path,calendar_path,calendar_sha,review_path,review_sha,model_path,model_factory=TrendTimestralCPU):
    # Audit and consume the same private snapshot, not a mutable source after audit.
    with tempfile.TemporaryDirectory() as d:
        snap=Path(d)/'candles.jsonl';shutil.copyfile(candles_path,snap)
        a=audit(snap,calendar_path,calendar_sha,review_path,review_sha)
        result=dict(kind='R97_ORACLE_REPLAY1',audit=a,baseline='R83_NOT_RECOVERED',regime='PROVISIONAL_EMA_ATR_PROXY',live_trading_authorized=False)
        if a['decision']!='OFFLINE_REPLAY_ELIGIBLE':return dict(result,decision='HOLD',warnings=[])
        bars=load_completed(snap);start,end=a['identity'][3:];origins=list(schedule(bars,start,end))
        # Production factory independently checks the pinned model digest.
        model=model_factory(model_path)
        return dict(result,decision='ORACLE_DIAGNOSTIC_ONLY',model_sha256=MODEL_SHA256,warnings=forecast_rows(bars,origins,model))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('candles','calendar','calendar-sha','review','review-sha','model','output'):p.add_argument('--'+k,required=True)
    a=p.parse_args();r=run(a.candles,a.calendar,a.calendar_sha,a.review,a.review_sha,a.model)
    with Path(a.output).open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(r['decision'],len(r['warnings']));raise SystemExit(2 if r['decision']=='HOLD' else 0)
