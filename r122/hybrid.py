"""R122: R97 deterministic candidate/geometry + R121 pivots + R120 Timestral. Offline only."""
import os,sys,json,time,collections as C,bisect
from pathlib import Path
from dataclasses import replace
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load,aggregate,instant,START,END,P
from r97d.execution import contexts,proposals,Candidate,Quote,planned,trail,Open
from r117.follow import context,sign,M
from r119.switch import LongTimestral,slope
from r120.compare import ohlc
from r121.pivots import blocks,reference,stage,sustained_stage
from r88_trend_oracle import score
from r98a.account import replay as account_replay
from technical import Indicators,FRAMES,evidence
from fibonacci import Structure,Bar,Event,admit
from itertools import groupby
OUT=Path(os.environ.get('R122_OUTPUT_DIR','/tmp/timestral-r122'));OUT.mkdir(parents=True,exist_ok=True)
HORIZONS=range(15,21)
COSTS=(0,1,2,5)
ARMS=('deterministic','det_plus_pivots','det_plus_model','det_plus_both','full_hybrid')
def grid_state(bars,step,origins):
 """Persistent local direction; only observed opposite tier 3 flips it.
 Grid used for a candle must already be known at that candle's open."""
 rr=blocks(bars,step,5);wanted=set(origins);out={};hist=[];last=None;direction=0;prior=None;warning=0;epoch=None;flips=0
 for t,bar in bars.items():
  if last is not None and t-last!=step:hist=[];direction=0;prior=None;warning=0;epoch=None
  last=t;g=reference(rr,t,step,5);key=t//(5*step)
  if key!=epoch:warning=0;epoch=key
  if not direction and len(hist)==20:direction=sign(slope(hist))
  c=bar[3];cross=0;old_direction=direction
  if direction and g is not None and prior is not None:
   a=stage(prior,g,-direction);b=stage(c,g,-direction)
   # prior price is observed at candle open, with grid already available.
   if b>a:cross=b
   warning=b
   if cross==3:direction=-direction;warning=0;flips+=1
  else:warning=0
  hist=(hist+[c])[-20:];prior=c
  if t+step in wanted:
   # reference for future forecast can refresh at close; do not infer observed crossing on refresh.
   new=reference(rr,t+step,step,5)
   out[t+step]=dict(direction=direction,previous_direction=old_direction,warning=warning,cross=cross,grid=new,observed_grid=g,price=c,flips=flips)
 return out,flips
def model_evidence(past,q,prior,h,d,pivot):
 p=float(past[-1]);unit=max(float(np.mean(np.abs(np.diff(past)))),p*1e-8)
 med=np.asarray(q[1:h+1,10],float);old=np.asarray(prior[2:h+2,10],float)
 a=d*(med-p)/unit;b=d*(old-p)/unit
 sl=d*slope(np.r_[p,med])/unit;oldsl=d*slope(np.r_[p,old])/unit
 delta=float(np.mean(a[-3:]-b[-3:]))
 st=bool(sl>0 and np.all(a[-3:]>0))
 persistent=bool(st and oldsl>0 and np.all(b[-3:]>0))
 revision=bool(st and sl>oldsl and delta>0)
 return dict(dynamic=persistent or revision,static=st,projected=sustained_stage(med,pivot,d),slope=sl,revision=delta)
def decisions(c,states,models,h):
 """Only existing candidates may enter. Factors never exceed deterministic risk."""
 d=c.event.direction;v=c.event.variant
 if any(n not in states or states[n]['grid'] is None or not states[n]['direction'] for n in (1,5)):
  return dict(fib=0.,model=0.,both=0.,reason='MISSING_PIVOT_STATE')
 # Occupancy of the grid active during the last closed candle, not new-grid rollover.
 if any(states[n]['observed_grid'] is None for n in (1,5)):
  return dict(fib=0.,model=0.,both=0.,reason='MISSING_OBSERVED_GRID')
 adverse={n:stage(states[n]['price'],states[n]['observed_grid'],-d) for n in (1,5)}
 support={n:stage(states[n]['price'],states[n]['observed_grid'],d) for n in (1,5)}
 if v=='A': # correction sleeve: R2/S2 confirms movement in candidate direction
  fibfactor=1. if support[5]>=2 and adverse[1]<2 else 0.
 else: # continuation sleeve: opposing structural change vetoes, early signal reduces risk.
  fibfactor=0. if adverse[5]>=2 or adverse[1]>=3 or states[5]['direction']!=d else .5 if adverse[5]>=1 or adverse[1]>=1 else 1.
 if any(n not in models for n in (1,5)):
  return dict(fib=fibfactor,model=0.,both=0.,reason='MISSING_MODEL',adverse=adverse,support=support)
 ev={}
 for n in (1,5):
  past,q,prior=models[n];g=states[n]['grid']
  ev[n]={'for':model_evidence(past,q,prior,h,d,g),'against':model_evidence(past,q,prior,h,-d,g)}
 if v=='A':
  mf=1. if ev[5]['for']['dynamic'] and not ev[1]['against']['dynamic'] else 0.
  joint=mf if ev[5]['for']['projected']>=1 else 0.
 else:
  mf=.5 if ev[5]['against']['dynamic'] or ev[1]['against']['dynamic'] else 1.
  joint=0. if ev[5]['against']['dynamic'] and ev[5]['against']['projected']>=2 else mf
 return dict(fib=fibfactor,model=mf,both=min(fibfactor,joint),reason='OK',adverse=adverse,support=support,evidence=ev)
def settle(c,i,plan,en,keys,b,cx,j):
 pos=Open(i,c,plan,en,en+plan.horizon_minutes*M,plan.stop);d=c.event.direction
 for k in range(j,len(keys)):
  z=keys[k];o,h,l,cl=b[z]
  if z>=END:break
  if k>j and z-keys[k-1]>M:
   # Unknown interval: no assumed intragap fill; flatten at next observed open,
   # cap favorable price at target. This is a conservative proxy, not a broker fill.
   ex=min(o,plan.target) if d==1 else max(o,plan.target);why='GAP_EXIT_PROXY';e=z
  else:
   if z in cx:trail(pos,cx[z])
   if z>=pos.deadline:ex=min(o,plan.target) if d==1 else max(o,plan.target);why='TIME';e=z
   elif (l<=pos.stop if d==1 else h>=pos.stop):ex=min(o,pos.stop) if d==1 else max(o,pos.stop);why='STOP_FIRST';e=z+M
   elif (h>=plan.target if d==1 else l<=plan.target):ex=plan.target;why='TARGET';e=z+M
   else:continue
  if e>=END:return None
  return dict(ci=i,signal_ms=c.event.at,t=instant(en).isoformat(),exit=instant(e).isoformat(),free=instant(e+1).isoformat(),s=c.strategy,entry=plan.entry,level=c.event.level,initial_stop=plan.stop,final_stop=pos.stop,target=plan.target,exit_price=ex,gross=d*(ex/plan.entry-1)*10000,reason=why,trails=pos.trails)
 return None
def select(rows,factors,cost):
 chosen=[];free='';counts=C.Counter()
 for r in sorted(rows,key=lambda x:(x['t'],abs(x['entry']-x['level']),x['s'],x['ci'])):
  f=factors[r['ci']]
  if r['t']<free:counts['BUSY']+=1;continue
  if f<=0:counts['VETO']+=1;continue
  chosen.append(dict(r,factor=f));free=r['free']
 return dict(score(chosen,cost),rejections=dict(counts),selected=[r['ci'] for r in chosen])
def new_candidates(b,rows,cx):
 # Build original causal technical features and H1 structural swings; only completed data.
 states={f:Indicators(f) for f in FRAMES};fs={f:{} for f in FRAMES};struct=Structure();swings={}
 for at,group in groupby(rows,key=lambda r:r['available_at_ms']):
  for r in group:
   f=r['frame'];v=tuple(p/r['mid2_scale'] for p in r['mid2']);x=states[f].push(at,*v);fs[f][at]=x
   if f=='H1' and x.atr and x.atr>0:swings[at]=struct.update(Bar(at,*v),x.atr)
 bars=ohlc(b,5);step=5*M;refs=blocks(bars,step,5);out=[];counts=C.Counter();last=None;prior=None;local_ctx={}
 for t,bar in bars.items():
  at=t+step;g=reference(refs,t,step,5);p=bar[3]
  if last is None or t-last!=step:prior=None
  last=t
  if START<=at<END and g is not None and prior is not None:
   for d in (-1,1):
    old=stage(prior,g,d);new=stage(p,g,d)
    if new<2 or new<=old:continue
    counts['R2_R3_CROSS']+=1
    ht=at//FRAMES['H1']*FRAMES['H1'];mt=at//FRAMES['M15']*FRAMES['M15']
    ev=evidence(ht,fs);f=fs['H1'].get(ht);m=fs['M15'].get(mt);s=swings.get(ht);x=cx.get(ht)
    if ev is None or f is None or m is None or m.momentum is None or s is None or x is None:
     counts['MISSING_ORIGINAL_EVIDENCE']+=1;continue
    if not ev.d1 or ev.d1!=ev.h4:counts['REGIME_REJECT']+=1;continue
    variant='B' if d==ev.d1 else 'A'
    # Existing R97 swing still required for target/stop geometry; new pivot level is nomination only.
    ratio=(618 if new==2 else 1000);level=(g[2] if d==1 else g[3])[new-1]
    event=Event(at,s,ratio,d,variant,level)
    e=replace(ev,at=at,m15_momentum=m.momentum)
    sleeve=admit(event,e)
    if not sleeve:counts['TECHNICAL_ADMISSION_REJECT']+=1;continue
    out.append(Candidate(event,sleeve,replace(f,at=at)))
    local_ctx[at]=replace(x,at=at)
    counts['DETERMINISTIC_ADMITTED']+=1
  prior=p
 return out,local_ctx,dict(counts)

def account_stress(rows,factors,cost,symbol,ref):
 identity=('HISTDATA_PROXY',symbol,'SYNTHETIC_UNITS',START,END)
 spec=dict(identity=identity[:3],quote_currency='USD',account_currency='USD',
  valid_from_ms=START,valid_to_ms=END,evidence='SYNTHETIC',
  source='R122 hypothetical fractional-unit contract, not Dukascopy terms',
  units_per_lot=1,min_lot=.001,lot_step=.001,max_lot=100000,
  margin_rate=.1,commission_per_lot_side_usd=ref*cost/20000,
  minimum_commission_side_usd=0,other_cost_reserve_usd=0)
 return account_replay(rows,factors,spec,identity)

def run(symbol,model,mode='frozen'):
 b,digest=load(symbol);rows,_=aggregate(b);cx={x.at:x for x in contexts(rows)}
 ref_price=b[max(t for t in b if t<START)][3]
 cand=[Candidate(*x) for x in proposals(rows) if START<=x[0].at<END];source=['original']*len(cand);nomination={}
 if mode=='expanded':
  additional,local,nomination=new_candidates(b,rows,cx)
  # Original candidate IDs first; occupancy selection remains chronological. Separate source tracked.
  cand+=additional;source+=['pivot_nominated']*len(additional)
  # Only extra candidates need copied H1 structural context, not a trailing update.
 else:local={}
 ts=sorted(set(c.event.at for c in cand));keys=sorted(b)
 states={};models={};n_infer=0
 for n in (1,5):
  step=n*M;bars=ohlc(b,n);closes={t:v[3] for t,v in bars.items()}
  # Evaluate the latest already-completed forecast strictly before H1 decision to avoid zero latency.
  origins=sorted({t-step for t in ts});state,flips=grid_state(bars,step,ts+origins)
  needed=sorted(set(origins)|{t-step for t in origins});xx=[];valid=[]
  for t in needed:
   x=context(closes,t,step)
   if x is not None:xx.append(x);valid.append(t)
  pred={}
  for k in range(0,len(xx),16):
   q=model.predict(np.asarray(xx[k:k+16]),22);pred.update(zip(valid[k:k+16],q))
  n_infer+=len(valid);states[n]=state;models[n]={}
  for t in origins:
   past=[closes.get(t+step-step*j) for j in range(20,0,-1)]
   if t in pred and t-step in pred and None not in past:
    models[n][t+step]=(past,pred[t],pred[t-step])
 result=dict(symbol=symbol,mode=mode,nomination=nomination,synthetic_fee_reference_price=ref_price,archive_sha256=digest,window=[instant(START).isoformat(),instant(END).isoformat()],proposals=len(cand),model_contexts=n_infer,candidates=[],costs={})
 # Pivot state at candidate, forecasts at last strictly earlier candle; forecast grid known at forecast origin.
 # Re-evaluate predicted levels against current decision grid, which is now known; not future information.
 for i,c in enumerate(cand):
  t=c.event.at;ss={n:states[n][t] for n in (1,5) if t in states[n]};mm={n:models[n][t] for n in (1,5) if t in models[n]}
  result['candidates'].append(dict(ci=i,source=source[i],at=instant(t).isoformat(),s=c.strategy,d=c.event.direction,level=c.event.level,states=ss,decisions={str(h):decisions(c,ss,mm,h) for h in HORIZONS}))
 for cost in COSTS:
  ledgers={'baseline':[],'augmented':[]};counts={k:C.Counter() for k in ledgers}
  for i,c in enumerate(cand):
   t=c.event.at;j=bisect.bisect_right(keys,t);x=(cx if source[i]=='original' else local).get(t)
   for kind in ledgers:
    if j==len(keys) or keys[j]-t>M or x is None:counts[kind]['NO_NEXT_BAR_OR_CONTEXT']+=1;continue
    en=keys[j];p=b[en][0];ctx=x
    if kind=='augmented':
     ls=[]
     for n in (1,5):
      s=states[n].get(t);g=s['grid'] if s else None
      if g:ls.extend(g[2]+g[3])
     ctx=replace(x,levels=x.levels+tuple(ls))
    plan=planned(c,Quote(en,(p,),(p,),True,False,p,p),ctx,cost)
    if plan is None:counts[kind]['GEOMETRY_REJECT']+=1;continue
    row=settle(c,i,plan,en,keys,b,cx,j)
    if row is None:counts[kind]['UNRESOLVED']+=1;continue
    ledgers[kind].append(row);counts[kind]['SETTLED']+=1
  cr=dict(geometry={k:dict(v) for k,v in counts.items()},ledgers=ledgers,horizons={})
  for h in HORIZONS:
   fac={i:r['decisions'][str(h)] for i,r in enumerate(result['candidates'])}
   arms={}
   for arm in ARMS:
    rs=ledgers['augmented' if arm=='full_hybrid' else 'baseline']
    if arm=='deterministic':rs=[r for r in rs if source[r['ci']]=='original']
    key={'det_plus_pivots':'fib','det_plus_model':'model','det_plus_both':'both','full_hybrid':'both'}.get(arm)
    factors={r['ci']:fac[r['ci']][key] if key else 1. for r in rs}
    arms[arm]=dict(select(rs,factors,cost),candidate_factor_counts=dict(C.Counter(str(fac[i][key] if key else 1.) for i in fac if arm!='deterministic' or source[i]=='original')))
    if h==20:arms[arm]['synthetic_account']=account_stress(rs,factors,cost,symbol,ref_price)
   cr['horizons'][str(h)]=arms
  result['costs'][str(cost)]=cr
 print(symbol,'proposals',len(cand),'contexts',n_infer,'5bp',result['costs']['5']['geometry'],flush=True)
 return result
if __name__=='__main__':
 model=LongTimestral(P+'timestral-5m.onnx');results=[]
 for s in ('eurusd','xauusd'):
  results.append(run(s,model,os.environ.get('R122_MODE','frozen')));(OUT/'results.json').write_text(json.dumps(results,indent=2,allow_nan=False))
