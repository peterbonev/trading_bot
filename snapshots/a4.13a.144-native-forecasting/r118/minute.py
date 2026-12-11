"""R118 standalone minute-scale fixed-window diagnostic, no order interface."""
import os,sys,json,datetime as dt,collections as C,time
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load,P
from r117.follow import context,sign,summarize,M,COSTS,SPLIT
from r88_trend_oracle import TrendTimestralCPU
OUT=Path(os.environ.get('R118_OUTPUT_DIR','/tmp/timestral-r118'));OUT.mkdir(parents=True,exist_ok=True)
DATES=('2025-09-09','2025-09-23','2025-10-07','2025-10-21','2025-11-04','2025-11-18','2025-12-02','2025-12-16')
WINDOWS=[(int(dt.datetime.fromisoformat(d+'T08:00:00+00:00').timestamp()*1000),int(dt.datetime.fromisoformat(d+'T20:00:00+00:00').timestamp()*1000)) for d in DATES]
RULES=('model','path_consensus','momentum','always_long','always_short')
def bar_closes(b,n):
 if n==1:return {t:v[3] for t,v in b.items()}
 step=n*M;counts=C.Counter();last={}
 for t,v in b.items():
  k=t//step*step;counts[k]+=1;last[k]=v[3]
 return {k:v for k,v in last.items() if counts[k]==n}
def score_rows(rows,h,step):
 out={}
 for period,ss in [('all',rows),('holdout',[r for r in rows if r['at']>=SPLIT])]:
  nonflat=[r for r in ss if r['actual_direction']]
  a={rule:dict(n=len(nonflat),active=sum(r[rule]!=0 for r in nonflat),correct=sum(r[rule]==r['actual_direction'] for r in nonflat),accuracy=sum(r[rule]==r['actual_direction'] for r in nonflat)/len(nonflat) if nonflat else None) for rule in RULES}
  replay={}
  for lag in (0,1):
   trades=[dict(r,actual_bps=r['return_'+str(lag)]) for r in ss if r['at']//step%h==0 and r['return_'+str(lag)] is not None]
   replay[str(lag)]={rule:{str(c):summarize(trades,rule,h,c,True) for c in COSTS} for rule in RULES}
  out[period]=dict(directional=a,replay=replay)
 return out
def run(symbol,model):
 b,digest=load(symbol);out={}
 for n in (1,5):
  step=n*M;closes=bar_closes(b,n);ts=[];xx=[];bounds={}
  for start,end in WINDOWS:
   for t in range(start,end,step):
    x=context(closes,t,step)
    if x is not None:ts.append(t);xx.append(x);bounds[t]=end
  pred={};times=[]
  for i in range(0,len(ts),16):
   st=time.perf_counter();q=model.predict(np.asarray(xx[i:i+16]),4);times.append(time.perf_counter()-st);pred.update(zip(ts[i:i+16],q))
  result=dict(model_origins=len(ts),inference_seconds=sum(times),median_batch_ms=float(np.median(times)*1000),horizons={})
  ledgers={}
  for h in range(1,5):
   rows=[];missing=C.Counter()
   for t,q in pred.items():
    e=t+h*step
    if e+M>=bounds[t]:missing['window_end']+=1;continue
    if any(t+i*step not in closes for i in range(h)):missing['future_gap']+=1;continue
    p=closes[t-step];prev=closes.get(t-(h+1)*step)
    if prev is None:missing['baseline_missing']+=1;continue
    median=float(q[h-1,10]);d=sign(median-p);actual=sign(closes[t+(h-1)*step]-p)
    returns={str(lag):((b[e+lag*M][0]/b[t+lag*M][0]-1)*10000 if t+lag*M in b and e+lag*M in b else None) for lag in (0,1)}
    rows.append(dict(at=t,exit_at=e,model=d,path_consensus=d if d and all(sign(float(v)-p)==d for v in q[:h,10]) else 0,momentum=sign(p-prev),always_long=1,always_short=-1,actual_direction=actual,return_0=returns['0'],return_1=returns['1']))
   ledgers[str(h)]=rows;result['horizons'][str(h)]=dict(minutes=n*h,exclusions=dict(missing),metrics=score_rows(rows,h,step))
  out['M'+str(n)]=result
  (OUT/(symbol+'_M'+str(n)+'_ledger.json')).write_text(json.dumps(ledgers,allow_nan=False))
  (OUT/(symbol+'_partial.json')).write_text(json.dumps(dict(symbol=symbol,archive_sha256=digest,frames=out),indent=2,allow_nan=False))
  print(symbol,'M'+str(n),'origins',len(ts),flush=True)
 return dict(symbol=symbol,archive_sha256=digest,frames=out)
if __name__=='__main__':
 model=TrendTimestralCPU(P+'timestral-5m.onnx');results=[]
 for s in ('eurusd','xauusd'):
  results.append(run(s,model));(OUT/'results.json').write_text(json.dumps(results,indent=2,allow_nan=False))
