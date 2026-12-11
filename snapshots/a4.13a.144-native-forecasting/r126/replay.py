"""Continuous historical M5 recovery-state replay + frozen R123 entry plans."""
import sys,json,os,collections as C,datetime as dt
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load,START,END
from r118.minute import bar_closes
from r117.follow import SPLIT
from r122.hybrid import select,account_stress
from r126.recovery import Policy,State,observe,update,flags,STEP
OUT=Path(os.environ.get('R126_OUTPUT_DIR','/tmp/timestral-r126'));OUT.mkdir(parents=True,exist_ok=True)
ROOT=Path(__file__).resolve().parents[1]
def millis(t):return int(dt.datetime.fromisoformat(t).timestamp()*1000)
def stream(cl,policy):
 s=State();out={};counts=C.Counter();episodes=C.defaultdict(list);starts={};prev=set()
 # Include 256 slots before evaluation, so startup at START is not fabricated.
 for t in range(START-256*STEP,END,STEP):
  x=np.array([cl.get(t-j*STEP,np.nan) for j in range(256,0,-1)],float)
  obs=observe(x,policy);s=update(s,t,obs,policy)
  f=set(flags(s))
  if t<START:continue
  out[t]=tuple(sorted(f))
  counts['slots']+=1;counts['observed_close']+=int(t-STEP in cl);counts['valid_market']+=int(obs is not None)
  counts['suspended']+=bool(f)
  if obs is not None:
   counts['valid_suspended']+=bool(f)
   counts['valid_instant_abnormal']+=obs[0]>=policy.shock_on or obs[1]>=policy.volatility_on
  for k in f:counts[k]+=1
  for k in f-prev:starts[k]=t
  for k in prev-f:episodes[k].append((t-starts.pop(k))//STEP)
  prev=f
 return out,dict(counts),{k:dict(completed=len(v),median_slots=float(np.median(v)),max_slots=max(v)) for k,v in episodes.items()},sorted(prev)

def run(d,r125):
 b,digest=load(d['symbol']);assert digest==d['archive_sha256']==r125['archive_sha256']
 cl=bar_closes(b,5);states={};stats={}
 for n in (1,3,5):
  ss,counts,episodes,open_end=stream(cl,Policy(calm_bars=n));states[n]=ss
  stats[str(n)]=dict(counts=counts,episodes=episodes,open_at_end=open_end)
 cs={r['ci']:r for r in d['candidates']};out={}
 for cost,cd in d['costs'].items():
  c=float(cost);rows=cd['ledgers']['augmented'];old=r125['costs'][cost]
  base={r['ci']:cs[r['ci']]['decisions']['5']['both'] for r in rows}
  fl={int(k):v for k,v in old['flags'].items()}
  arms={'baseline':lambda i:False,
        'instant_shock_vol':lambda i:bool(set(fl[i])&{'DATA_INVALID','RECENT_SHOCK','VOLATILITY_EXPANSION'}),
        'instant_observed':lambda i:bool(set(fl[i])&{'DATA_INVALID','RECENT_SHOCK','VOLATILITY_EXPANSION','CHOPPY','UNCONFIRMED_CORRECTION'})}
  def suspended(i,n,extra=()):
   f=states[n].get(millis(cs[i]['at']),('DATA_RECOVERY',))
   return bool(f or set(fl[i])&({'DATA_INVALID'}|set(extra)))
  for n in (1,3,5):
   arms['recovery_'+str(n)]=lambda i,n=n:suspended(i,n)
   arms['recovery_regime_'+str(n)]=lambda i,n=n:suspended(i,n,('CHOPPY','UNCONFIRMED_CORRECTION'))
  # Isolate each latch with data mandatory.
  for k in ('SHOCK_SUSPENSION','VOLATILITY_SUSPENSION'):
   arms[k]=lambda i,k=k: 'DATA_INVALID' in fl[i] or bool(set(states[3].get(millis(cs[i]['at']),('DATA_RECOVERY',)))&{'DATA_RECOVERY',k})
  parts={'all':rows,'development':[r for r in rows if millis(r['t'])<SPLIT and millis(r['exit'])<SPLIT],'holdout':[r for r in rows if millis(r['t'])>=SPLIT]}
  results={}
  for p,rr in parts.items():
   runs={}
   for arm,blocked in arms.items():
    f={r['ci']:0. if blocked(r['ci']) else base[r['ci']] for r in rr}
    v=select(rr,f,c);v['blocked_preoccupancy']=sum(base[i]>0 and f[i]==0 for i in f)
    if p=='all':
     a=account_stress(rr,f,c,d['symbol'],d['synthetic_fee_reference_price'])
     v['account']={k:a[k] for k in ('initial_usd','final_usd','closed_drawdown_usd')}
     v['account']['risk_breaches']=sum(r['risk_breach'] for r in a['settled'])
    runs[arm]=v
   results[p]=runs
  for a,barm in [('baseline','baseline'),('instant_observed','observed_only')]:
   for k in ('selected','weighted_bps'):
    assert results['all'][a][k]==old['parts']['all'][barm][k],(d['symbol'],cost,a,k)
  out[cost]=dict(parts=results,candidate_states={str(i):{str(n):states[n].get(millis(cs[i]['at']),('DATA_RECOVERY',)) for n in states} for i in base})
 return dict(symbol=d['symbol'],archive_sha256=digest,stream=stats,costs=out)
if __name__=='__main__':
 a=json.loads((ROOT/'r123/hybrid_results.json').read_text());b=json.loads((ROOT/'r125/results.json').read_text())
 result=[]
 for d,r in zip(a,b):
  assert d['symbol']==r['symbol'];result.append(run(d,r));print(d['symbol'],'baseline parity PASS',flush=True)
  (OUT/'results.json').write_text(json.dumps(result,indent=2,allow_nan=False))
