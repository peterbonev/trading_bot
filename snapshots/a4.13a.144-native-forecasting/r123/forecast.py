"""Five direct M5 closing-price forecasts; full historical evaluation."""
import sys,os,json,time,collections as C
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load,P,START,END,instant
from r117.follow import context,M,SPLIT
from r118.minute import bar_closes
from r119.switch import LongTimestral
OUT=Path(os.environ.get('R123_OUTPUT_DIR','/tmp/timestral-r123'));OUT.mkdir(parents=True,exist_ok=True)
STEP=5*M
def metrics(p,y,q,trend):
 med=q[:,:,10];err=med-y;base=p[:,None]-y
 move=np.sign(y-p[:,None]);pred=np.sign(med-p[:,None]);nz=move!=0
 ans=[]
 for h in range(5):
  e=err[:,h];b=base[:,h];scale=10000/p
  a=float(np.mean(abs(e)));v=float(np.mean(abs(b)))
  ans.append(dict(period=h+1,n=len(p),mae=a,rmse=float(np.sqrt(np.mean(e**2))),mae_bps=float(np.mean(abs(e)*scale)),bias_bps=float(np.mean(e*scale)),baseline_mae=v,baseline_mae_bps=float(np.mean(abs(b)*scale)),skill_mae=1-a/v if v else None,trend_mae_bps=float(np.mean(abs(trend[:,h]-y[:,h])*scale)),direction_n=int(nz[:,h].sum()),direction_accuracy=float(np.mean(pred[nz[:,h],h]==move[nz[:,h],h])) if nz[:,h].any() else None,up_prevalence=float(np.mean(move[nz[:,h],h]>0)) if nz[:,h].any() else None,coverage_q25_q75=float(np.mean((y[:,h]>=q[:,h,5])&(y[:,h]<=q[:,h,15]))),coverage_q05_q95=float(np.mean((y[:,h]>=q[:,h,1])&(y[:,h]<=q[:,h,19])))))
 return ans
def run(symbol,model):
 b,digest=load(symbol);cl=bar_closes(b,5);ts=[];xx=[];ys=[];ps=[];tr=[];excluded=C.Counter()
 for t in range(START,END,STEP):
  x=context(cl,t,STEP)
  if x is None:excluded['context']+=1;continue
  bound=SPLIT if t<SPLIT else END
  if t+5*STEP>bound:excluded['boundary']+=1;continue
  y=[cl.get(t+i*STEP) for i in range(5)]
  prev=cl.get(t-6*STEP)
  if None in y or prev is None:excluded['gap']+=1;continue
  p=cl[t-STEP]
  ts.append(t);xx.append(x);ys.append(y);ps.append(p);tr.append([p+(i+1)*(p-prev)/5 for i in range(5)])
 q=[];tim=[]
 for i in range(0,len(xx),16):
  st=time.perf_counter();q.append(model.predict(np.asarray(xx[i:i+16]),5));tim.append(time.perf_counter()-st)
  if i%4096==0:print(symbol,i,'/',len(xx),flush=True)
 q=np.concatenate(q).astype(float);ts=np.asarray(ts);p=np.asarray(ps);y=np.asarray(ys);tr=np.asarray(tr)
 out={}
 for name,mask in [('all',ts>=START),('development',ts<SPLIT),('holdout',ts>=SPLIT),('holdout_nonoverlap',(ts>=SPLIT)&(ts//STEP%5==0))]:
  out[name]=metrics(p[mask],y[mask],q[mask],tr[mask])
 ix=int(np.flatnonzero(ts>=SPLIT)[0])
 example=dict(origin=instant(int(ts[ix])).isoformat(),last=float(p[ix]),forecast=q[ix,:,10].tolist(),actual=y[ix].tolist(),lower=q[ix,:,1].tolist(),upper=q[ix,:,19].tolist())
 np.savez_compressed(OUT/(symbol+'_ledger.npz'),origins=ts,last=p,actual=y,quantiles=q)
 return dict(symbol=symbol,archive_sha256=digest,contexts=len(ts),excluded=dict(excluded),metrics=out,example=example,median_batch_ms=float(np.median(tim)*1000),inference_seconds=sum(tim))
if __name__=='__main__':
 model=LongTimestral(P+'timestral-5m.onnx');results=[]
 for s in ('eurusd','xauusd'):
  results.append(run(s,model));(OUT/'results.json').write_text(json.dumps(results,indent=2,allow_nan=False))
