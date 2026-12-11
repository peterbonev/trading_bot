"""Replay frozen R123 counterfactual entry plans with R125 entry blockers."""
import sys,os,json,datetime as dt,collections as C
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load,P
from r118.minute import bar_closes
from r117.follow import context,M,SPLIT
from r119.switch import LongTimestral
from r122.hybrid import select,account_stress
from r125.blockers import evidence,entry_flags,restrict,SAFETY,SELECTIVITY,ALL
OUT=Path(os.environ.get('R125_OUTPUT_DIR','/tmp/timestral-r125'));OUT.mkdir(parents=True,exist_ok=True)
STEP=5*M
ARMS={'baseline':None,'data_only':(), 'observed_only':('RECENT_SHOCK','VOLATILITY_EXPANSION','CHOPPY','UNCONFIRMED_CORRECTION'),'safety':SAFETY,'safety_plus_regime':SAFETY+SELECTIVITY[:2],'all':ALL,**{k:(k,) for k in ALL if k!='DATA_INVALID'}}
def millis(t):return int(dt.datetime.fromisoformat(t).timestamp()*1000)
def run(d,model):
 symbol=d['symbol'];b,digest=load(symbol);assert digest==d['archive_sha256']
 cl=bar_closes(b,5);cs=d['candidates'];origins=sorted({millis(c['at'])-STEP for c in cs});xs=[];ts=[]
 for t in origins:
  x=context(cl,t,STEP)
  if x is not None:xs.append(x);ts.append(t)
 pred={}
 for i in range(0,len(xs),16):pred.update(zip(ts[i:i+16],model.predict(np.asarray(xs[i:i+16]),6)))
 ev={}
 for c in cs:
  t=millis(c['at']);x=np.array([cl.get(t-j*STEP,np.nan) for j in range(256,0,-1)],float)
  q=pred.get(t-STEP);q=q[1:6] if q is not None else []
  ev[c['ci']]=evidence(x,q,x[-1],c['d'],c['s'][-1])
 res={'symbol':symbol,'archive_sha256':digest,'contexts':len(ts),'candidate_count':len(cs),'costs':{}}
 for cost,cd in d['costs'].items():
  cost=float(cost);rows=cd['ledgers']['augmented'];factors={r['ci']:cs[r['ci']]['decisions']['5']['both'] for r in rows}
  flags={r['ci']:entry_flags(ev[r['ci']],r['entry'],r['initial_stop'],cs[r['ci']]['d'],cost) for r in rows}
  # full replay preserves occupancy. Partition replay independently flattens at boundaries;
  # exclude trades spanning split rather than pretending truncated fills.
  parts={'all':rows,'development':[r for r in rows if millis(r['t'])<SPLIT and millis(r['exit'])<SPLIT],'holdout':[r for r in rows if millis(r['t'])>=SPLIT]}
  out={'flags':{str(k):v for k,v in flags.items()},'eligible_flag_counts':dict(C.Counter(f for r in rows if factors[r['ci']]>0 for f in flags[r['ci']])),'parts':{}}
  for period,rr in parts.items():
   runs={}
   for arm,enabled in ARMS.items():
    f={r['ci']:factors[r['ci']] if enabled is None else restrict(factors[r['ci']],flags[r['ci']],enabled) for r in rr}
    a=select(rr,f,cost)
    a['blocked_preoccupancy']=sum(factors[i]>0 and f[i]==0 for i in f)
    if period=='all' and arm in ('baseline','observed_only','safety','safety_plus_regime','all'):
     account=account_stress(rr,f,cost,symbol,d['synthetic_fee_reference_price'])
     a['account']={k:account[k] for k in ('initial_usd','final_usd','closed_drawdown_usd','evidence')}
     a['account']['trades']=len(account['settled']);a['account']['risk_breaches']=sum(x['risk_breach'] for x in account['settled'])
    runs[arm]=a
   out['parts'][period]=runs
  old=cd['horizons']['5']['full_hybrid'];new=out['parts']['all']['baseline']
  assert old['selected']==new['selected'] and abs(old['weighted_bps']-new['weighted_bps'])<1e-9
  res['costs'][str(int(cost))]=out
 # No realized outcomes in evidence file; flags by candidate and cost stored separately.
 res['candidate_evidence']={str(k):{a:b for a,b in v.items() if a!='quantiles'} for k,v in ev.items()}
 return res
if __name__=='__main__':
 model=LongTimestral(P+'timestral-5m.onnx')
 src=json.loads((Path(__file__).resolve().parents[1]/'r123/hybrid_results.json').read_text())
 results=[]
 for d in src:
  results.append(run(d,model));print(d['symbol'],'PASS baseline parity',flush=True)
  (OUT/'results.json').write_text(json.dumps(results,indent=2,allow_nan=False))
