"""R120: causal successive forecasts + Fibonacci, research only."""
import os,sys,json,time,collections as C
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load,P
from r117.follow import context,sign,M,SPLIT
from r118.minute import WINDOWS,bar_closes
from r119.switch import LongTimestral,slope,classify,HORIZONS
from r116.detect import metrics,auc
OUT=Path(os.environ.get('R120_OUTPUT_DIR','/tmp/timestral-r120'));OUT.mkdir(parents=True,exist_ok=True)
RATIOS=(.236,.382,.5,.618,.786)
RULES=('static','revision','persistent','dynamic','dynamic_narrowing','fib236','fib382','fib500','fib618','fib786','fib_cross618','static_fib618','dynamic_fib236','dynamic_fib382','dynamic_fib500','dynamic_fib618','dynamic_fib786','dynamic_fib_forecast618','dynamic_fib382_narrowing','always','never')
SCORES=('static_slope','revision_score','dynamic_score','fib_score','combined_score','convergence_score')
def ohlc(b,n):
 step=n*M;g={}
 for t,v in b.items():
  k=t//step*step;o,h,l,c=v
  if k not in g:g[k]=[o,h,l,c,1]
  else:
   a=g[k];a[1]=max(a[1],h);a[2]=min(a[2],l);a[3]=c;a[4]+=1
 return {k:tuple(v[:4]) for k,v in g.items() if v[4]==n}
def swings(bars,step,origins):
 """Five-bar strict pivots; center known only at fifth close. Reset on gaps.
 Keep most recent alternating confirmed pair; same-side more extreme replaces."""
 wanted=set(origins);out={};hist=[];piv=[];last=None
 for t,v in bars.items():
  if last is not None and t-last!=step:hist=[];piv=[]
  last=t;hist=(hist+[(t,v)])[-5:]
  if len(hist)==5:
   k,x=hist[2];others=[v for j,v in hist if j!=k]
   hi=all(x[1]>z[1] for z in others);lo=all(x[2]<z[2] for z in others)
   if hi!=lo:
    p=(k,1 if hi else -1,x[1] if hi else x[2])
    if not piv or piv[-1][1]!=p[1]:piv=(piv+[p])[-2:]
    elif p[1]*(p[2]-piv[-1][2])>0:piv[-1]=p
  if t+step in wanted:out[t+step]=tuple(piv) if len(piv)==2 else None
 return out
def fib(past,d,pair):
 if not pair:return None
 a,b=pair;span=d*(b[2]-a[2])
 if b[1]!=d or span<=0:return None
 # Align with observed current trend. No swing-size or retracement magnitude gate.
 p,prev=map(float,past[-2:][::-1]);depth=d*(b[2]-p)/span;before=d*(b[2]-prev)/span
 return dict(depth=depth,previous=before,extreme=b[2],span=span)
def features(past,q,prior,h,pair):
 d=sign(slope(past));p=float(past[-1]);med=np.asarray(q[:h,10],float)
 prior_med=np.asarray(prior[1:h+1,10],float) # same absolute future timestamps
 unit=max(float(np.mean(np.abs(np.diff(past)))),p*1e-8)
 a=-d*(med-p)/unit;old=-d*(prior_med-p)/unit
 sl=-d*slope(np.r_[p,med])/unit;oldsl=-d*slope(np.r_[p,prior_med])/unit
 delta=float(np.mean(a[-3:]-old[-3:]));acc=sl-oldsl
 # Same-target central interval width. Narrowing is diagnostic, not probability.
 w=float(np.mean(q[h-3:h,15]-q[h-3:h,5])/unit)
 oldw=float(np.mean(prior[h-2:h+1,15]-prior[h-2:h+1,5])/unit)
 st=bool(sl>0 and np.all(a[-3:]>0))
 persistent=bool(st and oldsl>0 and np.all(old[-3:]>0))
 rev=bool(st and delta>0 and acc>0)
 dyn=bool(st and (persistent or rev))
 f=fib(past,d,pair);depth=f['depth'] if f else None
 preddepth=d*(f['extreme']-med[-1])/f['span'] if f else None
 gate=lambda r:bool(f and depth>=r)
 alerts=dict(static=st,revision=rev,persistent=persistent,dynamic=dyn,dynamic_narrowing=bool(dyn and w<oldw),fib236=gate(.236),fib382=gate(.382),fib500=gate(.5),fib618=gate(.618),fib786=gate(.786),fib_cross618=bool(f and f['previous']<.618<=depth),static_fib618=st and gate(.618),dynamic_fib236=dyn and gate(.236),dynamic_fib382=dyn and gate(.382),dynamic_fib500=dyn and gate(.5),dynamic_fib618=dyn and gate(.618),dynamic_fib786=dyn and gate(.786),dynamic_fib_forecast618=bool(dyn and f and depth>=.382 and preddepth>=.618),dynamic_fib382_narrowing=bool(dyn and gate(.382) and w<oldw),always=True,never=False)
 # Fixed unitless score, no fitting. Missing swing neutral contribution.
 score=sl+.25*acc+.05*delta
 fibscore=depth if f else 0.
 return dict(alerts=alerts,static_slope=sl,revision_score=delta,dynamic_score=score,fib_score=fibscore,combined_score=score+.25*fibscore,acceleration=acc,width_change=w-oldw,convergence_score=oldw-w,fib_available=f is not None,fib_depth=depth,predicted_depth=preddepth)
def score(rows,step,h):
 out={}
 for period,ss in [('all',rows),('holdout',[r for r in rows if r['at']>=SPLIT]),('development',[r for r in rows if r['at']<SPLIT])]:
  out[period]={}
  for name,sub in [('all_origins',ss),('fib_available',[r for r in ss if r['fib_available']]),('nonoverlap',[r for r in ss if r['at']//step%h==0])]:
   out[period][name]=dict(rules={rule:metrics(sub,rule,'reversal') for rule in RULES},auc={k:auc(sub,'reversal',lambda r:r[k]) for k in SCORES},fib_count=sum(r['fib_available'] for r in sub))
 return out
def run(symbol,model):
 b,digest=load(symbol);out={}
 for n in (1,5):
  step=n*M;closes=bar_closes(b,n);ts=[];xx=[];past_future={};counts=C.Counter()
  for start,end in WINDOWS:
   for t in range(start,end,step):
    x=context(closes,t,step)
    if x is None or t+20*step>end:continue
    past=[closes.get(t-step*j) for j in range(20,0,-1)];future=[closes.get(t+step*j) for j in range(20)]
    if None in past or None in future or not sign(slope(past)):continue
    past_future[t]=(past,future)
  # Previous origin can be before evaluation window; no future data used in its input.
  needed=sorted(set(past_future)|{t-step for t in past_future})
  for t in needed:
   x=context(closes,t,step)
   if x is not None:ts.append(t);xx.append(x)
  pred={};times=[]
  for i in range(0,len(ts),16):
   st=time.perf_counter();q=model.predict(np.asarray(xx[i:i+16]),21);times.append(time.perf_counter()-st);pred.update(zip(ts[i:i+16],q))
  sw=swings(ohlc(b,n),step,past_future);eligible=[t for t in past_future if t in pred and t-step in pred]
  result=dict(model_origins=len(ts),scored_origins=len(eligible),missing_prior=len(past_future)-len(eligible),inference_seconds=sum(times),median_batch_ms=float(np.median(times)*1000),horizons={})
  for h in HORIZONS:
   rows=[]
   for t in eligible:
    past,future=past_future[t];q=pred[t];prev=pred[t-step]
    rows.append(dict(at=t,reversal=classify(past,future,q,h)['reversal'],**features(past,q,prev,h,sw.get(t))))
   result['horizons'][str(h)]=dict(minutes=n*h,metrics=score(rows,step,h))
  out['M'+str(n)]=result
  (OUT/(symbol+'_partial.json')).write_text(json.dumps(dict(symbol=symbol,archive_sha256=digest,frames=out),indent=2,allow_nan=False))
  print(symbol,'M'+str(n),'inferred',len(ts),'scored',len(eligible),flush=True)
 return dict(symbol=symbol,archive_sha256=digest,frames=out)
if __name__=='__main__':
 model=LongTimestral(P+'timestral-5m.onnx');results=[]
 for s in ('eurusd','xauusd'):
  results.append(run(s,model));(OUT/'results.json').write_text(json.dumps(results,indent=2,allow_nan=False))
