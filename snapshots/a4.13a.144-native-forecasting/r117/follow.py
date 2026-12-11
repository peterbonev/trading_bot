"""Timestral-only directional and nonoverlapping trend-following replay; no orders."""
import os,sys,json,datetime as dt,collections as C,time
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load,aggregate,instant,START,END,P
from r88_trend_oracle import TrendTimestralCPU
from r84_timestral5m_adapter import CONTEXT,MIN_OBSERVED
OUT=Path(os.environ.get('R117_OUTPUT_DIR','/tmp/timestral-r117'));OUT.mkdir(parents=True,exist_ok=True)
SPLIT=int(dt.datetime(2025,11,1,tzinfo=dt.timezone.utc).timestamp()*1000); M=60000
SPECS=(('M15',15,4),('H1',60,4),('H4',240,3))
COSTS=(0,1,2,5)
def sign(x):return int(x>0)-int(x<0)
def context(closes,t,step):
 x=np.asarray([closes.get(t-step*j,np.nan) for j in range(CONTEXT,0,-1)],np.float32)
 return x if np.isfinite(x).sum()>=MIN_OBSERVED and np.isfinite(x[-1]) else None
def summarize(rows,rule,h,cost,carry):
 # Same notional for each interval, additive bps. Flat at start/end and across gaps.
 gross=fees=peak=dd=eq=0.;prev=0;last=None;wins=losses=0; trades=longs=shorts=0; netpos=netneg=0.;turnover=0
 for r in rows:
  d=r[rule]; a=r['at']; e=r['exit_at']; 
  if last!=a or not carry:
   if prev: eq-=cost/2;fees+=cost/2;turnover+=1;dd=max(dd,peak-eq)
   prev=0
  fee=abs(d-prev)*cost/2; turnover+=abs(d-prev);fees+=fee;trades+=int(d!=0 and d!=prev)
  g=d*r['actual_bps'];gross+=g;eq+=g-fee;peak=max(peak,eq);dd=max(dd,peak-eq)
  longs+=d==1;shorts+=d==-1;wins+=g>0;losses+=g<0
  if d:netpos+=max(g,0);netneg+=max(-g,0)
  prev=d;last=e
 if prev:fees+=cost/2;eq-=cost/2;turnover+=1;dd=max(dd,peak-eq)
 return dict(intervals=len(rows),active=longs+shorts,longs=longs,shorts=shorts,position_entries=trades,winning_intervals=wins,losing_intervals=losses,gross_bps=gross,cost_bps=fees,net_bps=gross-fees,drawdown_bps=dd,turnover_sides=turnover,gross_profit_factor=netpos/netneg if netneg else None)
def run(symbol,model):
 b,digest=load(symbol); _,frames=aggregate(b); out={}; ledger={}
 for name,minutes,hor in SPECS:
  step=minutes*M;closes={int(t.timestamp()*1000):v[3] for t,v in frames[name].items()}; eligible=[]; xx=[]
  for t in range((START+step-1)//step*step,END,step):
   x=context(closes,t,step)
   if x is not None:eligible.append(t);xx.append(x)
  pred={}; times=[]
  for i in range(0,len(xx),16):
   st=time.perf_counter();q=model.predict(np.asarray(xx[i:i+16]),hor);times.append(time.perf_counter()-st);pred.update(zip(eligible[i:i+16],q))
  result={'model_origins':len(eligible),'inference_seconds':sum(times),'horizons':{}}
  for h in range(1,hor+1):
   rows=[];exclusions=C.Counter()
   for t,q in pred.items():
    # fixed horizon trade: signal at t, executable proxy next minute open, exit after h slots next minute open.
    e=t+h*step; boundary=SPLIT if t<SPLIT else END
    if e+M>=boundary:exclusions['partition_end']+=1;continue
    if any(t+i*step not in closes for i in range(h)) or t+M not in b or e+M not in b:exclusions['missing_future_or_execution']+=1;continue
    p=closes[t-step]; prev=closes.get(t-(h+1)*step)
    if prev is None:exclusions['baseline_missing']+=1;continue
    median=float(q[h-1,10]); modeldir=sign(median-p); actualclose=closes[t+(h-1)*step]
    r=dict(at=t,exit_at=e,model=modeldir,path_consensus=modeldir if modeldir and all(sign(float(v)-p)==modeldir for v in q[:h,10]) else 0,momentum=sign(p-prev),always_long=1,always_short=-1,actual_bps=(b[e+M][0]/b[t+M][0]-1)*10000,actual_direction=sign(actualclose-p),predicted_bps=(median/p-1)*10000)
    rows.append(r)
   ledger[name+'_'+str(h)]=rows; metrics={}
   for period,ss in [('all',rows),('holdout',[r for r in rows if r['at']>=SPLIT])]:
    # fixed UTC phase, no selection based on outcomes; horizon grid prevents overlapping positions.
    trades=[r for r in ss if r['at']//step%h==0]
    nonflat=[r for r in ss if r['actual_direction']]
    accuracy={rule:dict(n=len(nonflat),active=sum(r[rule]!=0 for r in nonflat),correct=sum(r[rule]==r['actual_direction'] for r in nonflat),accuracy=sum(r[rule]==r['actual_direction'] for r in nonflat)/len(nonflat) if nonflat else None) for rule in ('model','path_consensus','momentum','always_long')}
    metrics[period]=dict(directional=accuracy,nonoverlap_intervals=len(trades),replay={rule:{str(c):summarize(trades,rule,h,c,True) for c in COSTS} for rule in ('model','path_consensus','momentum','always_long','always_short')})
   result['horizons'][str(h)]={'minutes':h*minutes,'exclusions':dict(exclusions),'metrics':metrics}
  out[name]=result;print(symbol,name,'origins',len(eligible),flush=True)
 (OUT/(symbol+'_ledger.json')).write_text(json.dumps(ledger,allow_nan=False))
 return dict(symbol=symbol,archive_sha256=digest,frames=out)
if __name__=='__main__':
 model=TrendTimestralCPU(P+'timestral-5m.onnx')
 output=[]
 for s in ('eurusd','xauusd'):
  output.append(run(s,model));(OUT/'results.json').write_text(json.dumps(output,indent=2,allow_nan=False))
