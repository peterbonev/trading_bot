"""R119: standalone 15–20 bar reversal detection, not trading."""
import os,sys,json,time,collections as C
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load,P
from r117.follow import context,sign,M,SPLIT
from r118.minute import WINDOWS,bar_closes
from r116.detect import metrics,auc
from r88_trend_oracle import TrendTimestralCPU
from r84_timestral5m_adapter import CONTEXT,MIN_OBSERVED
OUT=Path(os.environ.get('R119_OUTPUT_DIR','/tmp/timestral-r119'));OUT.mkdir(parents=True,exist_ok=True)
HORIZONS=range(15,21)
RULES=('median_switch','slope_switch','sustained_switch','quartile_switch','recent_slope','always_switch','never_switch')
class LongTimestral(TrendTimestralCPU):
 def predict(self, context, horizon):
  x=np.asarray(context,np.float32)
  if x.ndim==1:x=x[None,:]
  if x.ndim!=2 or x.shape[1]!=CONTEXT or type(horizon) is not int or not 1<=horizon<=32:raise ValueError('forecast shape/horizon')
  mask=np.isfinite(x);n=len(x)
  if np.any(mask.sum(axis=1)<MIN_OBSERVED) or not mask[:,-1].all() or np.any(x[mask]<=0):raise ValueError('invalid observations')
  fill=np.zeros_like(x)
  for j in range(CONTEXT):fill[:,j]=np.where(mask[:,j],x[:,j],fill[:,j-1] if j else 0)
  v=np.concatenate([fill,-fill]);o=np.concatenate([mask,mask]);nr=2*n
  q,scale=self.session.run(['quantiles','last_scale'],{'x':v,'obs':o,'group_ids':np.arange(nr,dtype=np.int64),'role_ids':np.zeros(nr,dtype=np.int64),'known_future':np.zeros((nr,32),np.float32),'known_future_mask':np.zeros((nr,32),bool)})
  if q.shape!=(nr,32,21) or scale.shape!=(nr,) or not np.isfinite(scale).all() or np.any(scale<0):raise ValueError('invalid graph output')
  lo=np.min(np.where(o,v,np.inf),axis=1)-1e4*scale;hi=np.max(np.where(o,v,-np.inf),axis=1)+1e4*scale
  q=np.clip(q,lo[:,None,None],hi[:,None,None]);q=np.maximum(0,(q[:n,:horizon]-q[n:,:horizon,::-1])*.5)
  if not np.isfinite(q).all() or np.any(np.diff(q,axis=-1)<-1e-5):raise ValueError('invalid quantiles')
  return q
def slope(a):
 a=np.asarray(a,dtype=float);x=np.arange(len(a),dtype=float);x-=x.mean()
 return float(np.dot(x,a-a.mean())/np.dot(x,x))
def classify(past,future,q,h):
 d=sign(slope(past));p=float(past[-1]);f=np.asarray(future[:h],float);med=np.asarray(q[:h,10],float)
 if not d:raise ValueError('flat historical trend')
 def adverse(x):return -d*(x-p)/p*10000
 def sl(x):return -d*slope(np.r_[p,x])/p*10000
 # Operational reversal: opposite future slope, last 3 closes all across the decision price.
 label=bool(sl(f)>0 and np.all(adverse(f[-3:])>0))
 weak=bool(sl(f)>0)
 terminal=bool(adverse(f[-1])>0)
 qs=q[h-3:h,15 if d==1 else 5]
 alerts=dict(median_switch=bool(adverse(med[-1])>0),slope_switch=bool(sl(med)>0),sustained_switch=bool(sl(med)>0 and np.all(adverse(med[-3:])>0)),quartile_switch=bool(sl(med)>0 and np.all(adverse(qs)>0)),recent_slope=bool(-d*slope(past[-5:])>0),always_switch=True,never_switch=False)
 return dict(direction=d,reversal=label,slope_reversal=weak,terminal_reversal=terminal,alerts=alerts,score_terminal=float(adverse(med[-1])),score_slope=sl(med),score_persistence=float(min(adverse(med[-3:]))),score_recent=float(-d*slope(past[-5:])/p*10000),actual_terminal_bps=float(adverse(f[-1])))
def score(rows,step,h):
 out={}
 for period,ss in [('all',rows),('holdout',[r for r in rows if r['at']>=SPLIT]),('development',[r for r in rows if r['at']<SPLIT])]:
  out[period]={}
  for sample,sub in [('all_origins',ss),('nonoverlap',[r for r in ss if r['at']//step%h==0])]:
   out[period][sample]={label:dict(rules={rule:metrics(sub,rule,label) for rule in RULES},auc={k:auc(sub,label,lambda r:r[k]) for k in ('score_terminal','score_slope','score_persistence','score_recent')}) for label in ('reversal','slope_reversal','terminal_reversal')}
 return out
def run(symbol,model):
 b,digest=load(symbol);out={}
 for n in (1,5):
  step=n*M;closes=bar_closes(b,n);ts=[];xx=[];past_future={};counts=C.Counter()
  for start,end in WINDOWS:
   for t in range(start,end,step):
    counts['window_origins']+=1
    x=context(closes,t,step)
    if x is None:counts['missing_context']+=1;continue
    if t+20*step>end:counts['window_end']+=1;continue
    past=[closes.get(t-step*j) for j in range(20,0,-1)]
    future=[closes.get(t+step*j) for j in range(20)]
    if None in past or None in future:counts['gap']+=1;continue
    if not sign(slope(past)):counts['flat_past']+=1;continue
    ts.append(t);xx.append(x);past_future[t]=(past,future)
  pred={};times=[]
  for i in range(0,len(ts),16):
   st=time.perf_counter();q=model.predict(np.asarray(xx[i:i+16]),20);times.append(time.perf_counter()-st);pred.update(zip(ts[i:i+16],q))
  result=dict(model_origins=len(ts),coverage=dict(counts),inference_seconds=sum(times),median_batch_ms=float(np.median(times)*1000),horizons={})
  ledgers={}
  for h in HORIZONS:
   rows=[dict(at=t,**classify(*past_future[t],q,h)) for t,q in pred.items()]
   ledgers[str(h)]=rows;result['horizons'][str(h)]=dict(minutes=n*h,metrics=score(rows,step,h))
  out['M'+str(n)]=result
  (OUT/(symbol+'_M'+str(n)+'_ledger.json')).write_text(json.dumps(ledgers,allow_nan=False))
  (OUT/(symbol+'_partial.json')).write_text(json.dumps(dict(symbol=symbol,archive_sha256=digest,frames=out),indent=2,allow_nan=False))
  print(symbol,'M'+str(n),'origins',len(ts),flush=True)
 return dict(symbol=symbol,archive_sha256=digest,frames=out)
if __name__=='__main__':
 model=LongTimestral(P+'timestral-5m.onnx')
 x=np.linspace(1,1.01,256,dtype=np.float32)
 old=TrendTimestralCPU(P+'timestral-5m.onnx')
 assert np.array_equal(old.predict(x,4),model.predict(x,20)[:,:4,:])
 print('EXTENDED_DECODER_PREFIX_PARITY_PASS',flush=True)
 results=[]
 for s in ('eurusd','xauusd'):
  results.append(run(s,model));(OUT/'results.json').write_text(json.dumps(results,indent=2,allow_nan=False))
