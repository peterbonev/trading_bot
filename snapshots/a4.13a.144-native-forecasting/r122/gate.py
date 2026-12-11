"""Pure R122 model/pivot factor functions; no inference runtime."""
import numpy as np
from r119.math_core import slope
from r121.pivot_core import stage,sustained_stage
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
