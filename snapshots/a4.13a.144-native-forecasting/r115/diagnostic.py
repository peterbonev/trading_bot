"""R115 exploratory M1 bid-only diagnostic. NOT an R96-qualified replay; no live interface.
Run with DATA_DIR containing pinned archives and model. This does not reproduce quote-side or account execution.
"""
import sys,os,zipfile,datetime as dt,collections as C,math,time,json,hashlib,bisect
import numpy as np
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r97d.execution import contexts,proposals, Candidate, Quote, planned, trail, Open
from r97.replay import schedule
from r88_trend_oracle import TrendTimestralCPU, contexts as model_contexts, Controller, eligibility, Warning, score
UTC=dt.timezone.utc; M=60000; H=60*M; P=str(Path(os.environ.get('R115_DATA_DIR','/tmp/timestral-r115')).resolve())+'/'
START=int(dt.datetime(2025,9,3,tzinfo=UTC).timestamp()*1000); END=int(dt.datetime(2026,1,1,tzinfo=UTC).timestamp()*1000)
# HistData fixed EST (UTC-5); bid-only minute bars, no invented quote stream.
def instant(t):return dt.datetime.fromtimestamp(t/1000,UTC)
def load(symbol):
 p=P+symbol+'.zip'; bars={}; prev=-1; dup=set(); reversals=[]
 with zipfile.ZipFile(p) as z, z.open(next(n for n in z.namelist() if n.endswith('.csv'))) as f:
  for line in f:
   a=line.decode().strip().split(';'); t=int(dt.datetime.strptime(a[0],'%Y%m%d %H%M%S').replace(tzinfo=dt.timezone(dt.timedelta(hours=-5))).timestamp()*1000); v=tuple(map(float,a[1:5])); assert t%M==0 and 0<v[2]<=min(v[0],v[3])<=max(v[0],v[3])<=v[1];
   if t<=prev:reversals.append((t,prev))
   if t in bars:dup.add(t)
   prev=t; bars[t]=v
 bad_hours={t//H*H for t in dup}; bad_hours.update(t//H*H for t,_ in reversals); bad_hours.update(p//H*H for _,p in reversals); bars={t:v for t,v in sorted(bars.items()) if t//H*H not in bad_hours}; print(symbol,'excluded ambiguous hours',len(bad_hours),'duplicate timestamps',len(dup),flush=True); return bars,hashlib.sha256(open(p,'rb').read()).hexdigest()
def aggregate(bars):
 rows=[]; frames={}; scale=1000000
 for k,step in [('M15',15*M),('H1',H),('H4',4*H),('D1',24*H)]:
  g={}
  for t,(o,h,l,c) in bars.items():
   x=t//step*step
   if x not in g:g[x]=[o,h,l,c,1]
   else:
    a=g[x];a[1]=max(a[1],h);a[2]=min(a[2],l);a[3]=c;a[4]+=1
  # Only full observed 15m/H1/H4; D1 requires >=18h observed (explicit diagnostic convention).
  out={x:tuple(a[:4]) for x,a in g.items() if a[4]>=(1080 if k=='D1' else step//M)}
  frames[k]={instant(t):v for t,v in out.items()}
  for t,v in out.items(): rows.append(dict(frame=k,start_ms=t,end_ms=t+step,available_at_ms=t+step,full_window=True,mid2=[round(x*scale) for x in v],mid2_scale=scale))
 return sorted(rows,key=lambda r:r['available_at_ms']),frames

def infer(model,frames,origins):
 out={}; latency={}; ncall={}; per={}
 for f,mins,hor in [('H1',60,4),('H4',240,3)]:
  tt,xx=model_contexts({t:v[3] for t,v in frames[f].items()},[r['at'] for r in origins if mins==60 or r['at'].hour%4==0],mins); preds={}; times=[]
  for i in range(0,len(tt),16):
   x=xx[i:i+16]; st=time.perf_counter(); q=model.predict(x,hor); times.append((time.perf_counter()-st)*1000); preds.update(zip(tt[i:i+16],q))
  out[f]=preds; latency[f]={'batches':len(times),'median_batch_ms':float(np.median(times)) if times else None,'p95_batch_ms':float(np.percentile(times,95)) if times else None,'total_ms':sum(times),'contexts':len(tt)}
 return out,latency

def run(symbol,model):
 b,digest=load(symbol); rows,frames=aggregate(b); ctx=list(contexts(rows)); cx={r.at:r for r in ctx}; cand=[Candidate(*x) for x in proposals(rows) if START<=x[0].at<END]; print(symbol,'minute rows',len(b),'proposals',len(cand),flush=True)
 origins=list(schedule({k:frames[k] for k in ('H1','H4','D1')},START-24*H,END)); pred,lat=infer(model,frames,origins); ctl=Controller(); warnings=[]
 for r in origins:
  t=r['at']; w=ctl.update(t,r['direction'],r['price'] or 0.,r['atr'] or 0.,pred['H1'].get(t),pred['H4'].get(t));warnings.append(w)
 # Positive latency: select strictly older forecast at exact H1 decision, never use current origin.
 wt=[w.at for w in warnings]; outcome=[]; counts=C.Counter(); keys=sorted(b)
 for i,c in enumerate(cand):
  t=c.event.at; d=c.event.direction; j=bisect.bisect_right(keys,t); x=cx.get(t)
  if j==len(keys) or keys[j]-t>M or x is None: counts['NO_NEXT_BAR_OR_CONTEXT']+=1;continue
  en=keys[j]; p=b[en][0]; plan=planned(c,Quote(en,(p,),(p,),True,False,p,p),x,5.)
  if plan is None: counts['GEOMETRY_REJECT']+=1;continue
  # Diagnostic only: bid open as entry proxy for both directions, no synthetic spread.
  pos=Open(i,c,plan,en,en+plan.horizon_minutes*M,plan.stop); ex=None; reason=None; e=None
  for k in range(j,len(keys)):
   z=keys[k]; o,h,l,cl=b[z]
   if z>=END or (k>j and z-keys[k-1]>M):break
   if z in cx:trail(pos,cx[z])
   if z>=pos.deadline:ex=o;reason='TIME';e=z;break
   if (l<=pos.stop if d==1 else h>=pos.stop):ex=min(o,pos.stop) if d==1 else max(o,pos.stop);reason='STOP_FIRST';e=z+M;break
   if (h>=plan.target if d==1 else l<=plan.target):ex=plan.target;reason='TARGET';e=z+M;break
  if ex is None:counts['UNRESOLVED_GAP_OR_END']+=1;continue
  regime=d if c.event.variant=='B' else -d; wi=bisect.bisect_left(wt,instant(t))-1; w=warnings[wi] if wi>=0 else None; factor,why=eligibility(w,instant(t),regime,c.strategy)
  outcome.append(dict(ci=i,t=instant(en).isoformat(),exit=instant(e).isoformat(),free=instant(e+1).isoformat(),s=c.strategy,entry=p,level=c.event.level,gross=d*(ex/p-1)*10000,factor=factor,why=why,reason=reason)); counts['SETTLED_PROXY']+=1
 def select(mode):
  chosen=[];free=''; rejects=C.Counter()
  for r in sorted(outcome,key=lambda r:(r['t'],r['s'],abs(r['entry']-r['level']),r['ci'])):
   if r['t']<free:rejects['BUSY']+=1;continue
   f=r['factor'] if mode=='oracle' else (1 if mode=='technical' or r['why'] in ('REVERSAL_WARNING','WEAKENING','STABLE','CORRECTION_UNCHANGED') else 0)
   if f<=0:rejects[r['why']]+=1;continue
   chosen.append(dict(r,factor=f));free=r['free']
  return dict(score(chosen,5.),rejections=dict(rejects),sleeves=dict(C.Counter(r['s'] for r in chosen)))
 result=dict(symbol=symbol,archive_sha256=digest,minutes=len(b),window=[instant(START).isoformat(),instant(END).isoformat()],proposals=len(cand),geometry=dict(counts),forecast_latency=lat,warning_states=dict(C.Counter(w.state for w in warnings if instant(START)<=w.at<instant(END))),arms={m:select(m) for m in ['technical','availability_control','oracle']},warning_at_candidates=dict(C.Counter(r['why'] for r in outcome)),qualification='HOLD',data='HistData M1 bid-only diagnostic; no broker quotes or account replay');print(json.dumps(result),flush=True);return result
if __name__=='__main__':
 model=TrendTimestralCPU(P+'timestral-5m.onnx'); print('MODEL_LOADED',model.session.get_providers(),flush=True)
 results=[]
 for sym in ('eurusd','xauusd'):
  results.append(run(sym,model));open(P+'results.json','w').write(json.dumps(results,indent=2,allow_nan=False))
