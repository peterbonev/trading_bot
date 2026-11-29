"""Fibonacci pivot hierarchy plus R120 dynamic forecast. Research only."""
import os,sys,json,time,collections as C
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load,P
from r117.follow import context,sign,M,SPLIT
from r118.minute import WINDOWS,bar_closes
from r119.switch import LongTimestral,slope,classify,HORIZONS
from r120.compare import ohlc,features
from r116.detect import metrics,auc
OUT=Path(os.environ.get('R121_OUTPUT_DIR','/tmp/timestral-r121'));OUT.mkdir(parents=True,exist_ok=True)
RATIOS=(.382,.618,1.)
REFERENCE_BARS=(1,5,10,20)
def levels(high,low,close):
 if not 0<low<=close<=high or high<=low:raise ValueError('invalid pivot reference')
 p=(high+low+close)/3;span=high-low
 return p,span,tuple(p+r*span for r in RATIOS),tuple(p-r*span for r in RATIOS)
def blocks(bars,step,n=20):
 # Fixed non-overlapping UTC blocks, complete bars only. Never use current block.
 size=step*n;g={}
 for t,(o,h,l,c) in bars.items():
  k=t//size*size
  if k not in g:g[k]=[h,l,c,1]
  else:
   v=g[k];v[0]=max(v[0],h);v[1]=min(v[1],l);v[2]=c;v[3]+=1
 return {k:levels(*v[:3]) for k,v in g.items() if v[3]==n and v[0]>v[1]}
def reference(ref,t,step,n=20):
 size=n*step;return ref.get(t//size*size-size)
def stage(price,pivot,new_direction):
 if new_direction not in (-1,1):raise ValueError('invalid direction')
 line=pivot[2] if new_direction==1 else pivot[3]
 return sum(int(new_direction*(price-x)>=0) for x in line)
def sustained_stage(path,pivot,new_direction):
 if len(path)<3:raise ValueError('need three closes')
 return min(stage(p,pivot,new_direction) for p in path[-3:])
def features_at(past,future,q,prior,h,pivot,stable_reference=True):
 d=sign(slope(past));target=-d; p=past[-1]; med=q[:h,10]
 dyn=features(past,q,prior,h,None)['alerts']['dynamic']
 obs=stage(p,pivot,target);previous=stage(past[-2],pivot,target);crossed=obs if stable_reference and obs>previous else 0;pred=sustained_stage(med,pivot,target);actual=sustained_stage(future[:h],pivot,target)
 # Frozen reference at origin, stages never confused with refresh of pivot lines.
 # Observed and projected stage must remain separate; R3/S3 observed only.
 alerts={'static':classify(past,future,q,h)['alerts']['sustained_switch'],'dynamic':dyn,'always':True,'never':False}
 for i in (1,2,3):
  alerts.update({f'observed_{i}':obs>=i,f'forecast_{i}':dyn and pred>=i,f'combined_{i}':dyn and obs>=i and pred>=i,f'advance_{i}':dyn and obs<i<=pred,f'cross_{i}':stable_reference and previous<i<=obs,f'cross_forecast_{i}':dyn and stable_reference and previous<i<=obs and pred>=i})
 return dict(alerts=alerts,observed=obs,crossed=crossed,projected=pred,actual=actual,direction=target,reversal=classify(past,future,q,h)['reversal'],**{f'actual_{i}':actual>=i for i in (1,2,3)})
def summarize(rows,step,h):
 out={}
 for period,ss in [('all',rows),('holdout',[r for r in rows if r['at']>=SPLIT]),('development',[r for r in rows if r['at']<SPLIT])]:
  out[period]={}
  for name,sub in [('all_origins',ss),('nonoverlap',[r for r in ss if r['at']//step%h==0])]:
   rules=['static','dynamic','always','never']+[f'{k}_{i}' for k in ('observed','forecast','combined','advance','cross','cross_forecast') for i in (1,2,3)]
   out[period][name]=dict(n=len(sub),reversal={k:metrics(sub,k,'reversal') for k in rules},reach={str(i):{k:metrics(sub,k,f'actual_{i}') for k in (f'forecast_{i}',f'combined_{i}',f'observed_{i}')} for i in (1,2,3)},observed_stages=dict(C.Counter(r['observed'] for r in sub)),crossed_stages=dict(C.Counter(r['crossed'] for r in sub)),forecast_stages=dict(C.Counter(r['projected'] for r in sub)))
 return out
def run(symbol,model):
 b,digest=load(symbol);out={}
 for n in (1,5):
  step=n*M;closes=bar_closes(b,n);bars=ohlc(b,n);refs={k:blocks(bars,step,k) for k in REFERENCE_BARS};pf={};excluded=C.Counter()
  for start,end in WINDOWS:
   for t in range(start,end,step):
    x=context(closes,t,step)
    if x is None or t+20*step>end:continue
    past=[closes.get(t-step*j) for j in range(20,0,-1)];future=[closes.get(t+step*j) for j in range(20)]
    if None in past or None in future or not sign(slope(past)):continue
    pf[t]=(past,future)
  needed=sorted(set(pf)|{t-step for t in pf});ts=[];xx=[]
  for t in needed:
   x=context(closes,t,step)
   if x is not None:ts.append(t);xx.append(x)
  pred={};times=[]
  for i in range(0,len(ts),16):
   st=time.perf_counter();q=model.predict(np.asarray(xx[i:i+16]),21);times.append(time.perf_counter()-st);pred.update(zip(ts[i:i+16],q))
  elig=[t for t in pf if t in pred and t-step in pred]
  result=dict(model_origins=len(ts),scored_origins=len(elig),missing_prior=len(pf)-len(elig),inference_seconds=sum(times),references={})
  for k in REFERENCE_BARS:
   rr=refs[k];eligible=[t for t in elig if reference(rr,t,step,k) is not None]
   entry=dict(scored_origins=len(eligible),missing_pivot=len(elig)-len(eligible),horizons={})
   for h in HORIZONS:
    rows=[dict(at=t,**features_at(pf[t][0],pf[t][1],pred[t],pred[t-step],h,reference(rr,t,step,k),t//(step*k)==(t-step)//(step*k))) for t in eligible]
    entry['horizons'][str(h)]=dict(minutes=n*h,metrics=summarize(rows,step,h))
   result['references'][str(k)]=entry
  out['M'+str(n)]=result
  (OUT/(symbol+'_partial.json')).write_text(json.dumps(dict(symbol=symbol,archive_sha256=digest,frames=out),indent=2,allow_nan=False))
  print(symbol,'M'+str(n),'inferred',len(ts),'scored',len(elig),flush=True)
 return dict(symbol=symbol,archive_sha256=digest,frames=out)
if __name__=='__main__':
 model=LongTimestral(P+'timestral-5m.onnx');results=[]
 for s in ('eurusd','xauusd'):
  results.append(run(s,model));(OUT/'results.json').write_text(json.dumps(results,indent=2,allow_nan=False))
