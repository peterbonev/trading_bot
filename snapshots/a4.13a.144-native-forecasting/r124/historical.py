"""Stratify saved R123 actual forecasts, no new model fitting or trading."""
import os,sys,json
from pathlib import Path
import numpy as np
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from r115.diagnostic import load
from r118.minute import bar_closes
from r123.forecast import STEP,SPLIT
from r117.follow import context
from r124.stress import OUT
SRC=Path(os.environ.get('R124_R123_LEDGER_DIR','/tmp/timestral-r123'))
def stats(p,y,q,m):
 if not m.any():return {'n':0}
 p=p[m,None];y=y[m];q=q[m];f=q[:,:,10];err=np.abs(f-y)/p*10000;b=np.abs(y-p)/p*10000
 d=np.sign(y-p);pd=np.sign(f-p);valid=d!=0
 step_y=np.diff(np.concatenate([p,y],axis=1),axis=1);step_f=np.diff(np.concatenate([p,f],axis=1),axis=1)
 sv=step_y!=0
 return dict(n=int(m.sum()),mae_bps=float(err.mean()),naive_bps=float(b.mean()),skill=float(1-err.mean()/b.mean()) if b.mean() else None,direction=float((pd[valid]==d[valid]).mean()) if valid.any() else None,step_direction=float((np.sign(step_y[sv])==np.sign(step_f[sv])).mean()) if sv.any() else None,coverage90=float(np.mean((y>=q[:,:,1])&(y<=q[:,:,19]))),width90_bps=float(np.mean((q[:,:,19]-q[:,:,1])/p*10000)))
def run(symbol):
 b,digest=load(symbol);cl=bar_closes(b,5);a=np.load(SRC/(symbol+'_ledger.npz'));t=a['origins'];p=a['last'];y=a['actual'];q=a['quantiles']
 # Past 20 consecutive closes only for past trend/volatility classification; no interpolation.
 past=np.array([[cl.get(int(v)-STEP*j,np.nan) for j in range(20,0,-1)] for v in t]);complete=np.isfinite(past).all(axis=1)
 r=np.diff(np.log(past),axis=1)*10000;vol=np.std(r,axis=1);move=np.log(past[:,-1]/past[:,0])*10000
 strength=abs(move)/np.maximum(np.sum(abs(r),axis=1),1e-12)
 dev=(t<SPLIT)&complete;ho=t>=SPLIT;lo,hi=np.quantile(vol[dev],[1/3,2/3])
 # fixed causal thresholds, plus retrospective future-outcome labels clearly separated.
 observed={'all':np.ones(len(t),bool),'complete_past20':complete,'strong_up':complete&(move>0)&(strength>=.45),'strong_down':complete&(move<0)&(strength>=.45),'choppy':complete&(strength<.2),'moderate':complete&(strength>=.2)&(strength<.45),'low_vol':complete&(vol<=lo),'medium_vol':complete&(vol>lo)&(vol<=hi),'high_vol':complete&(vol>hi),'asia_00_08':(t//3600000%24)<8,'europe_08_13':((t//3600000%24)>=8)&((t//3600000%24)<13),'overlap_13_17':((t//3600000%24)>=13)&((t//3600000%24)<17),'late_17_24':(t//3600000%24)>=17}
 future=np.log(y[:,-1]/p)*10000;shock=np.max(np.abs(np.diff(np.log(np.column_stack([p,y])),axis=1)*10000),axis=1)
 sh=np.quantile(shock[t<SPLIT],.95)
 retrospective={'future_continuation':complete&(move*future>0),'future_reversal':complete&(move*future<0),'future_large_jump':shock>=sh,'future_small_move':abs(future)<=1}
 return dict(symbol=symbol,archive_sha256=digest,vol_thresholds_bps=[float(lo),float(hi)],shock_threshold_bps=float(sh),causal={k:stats(p,y,q,ho&m) for k,m in observed.items()},retrospective={k:stats(p,y,q,ho&m) for k,m in retrospective.items()})
if __name__=='__main__':
 results=[run(s) for s in ('eurusd','xauusd')];(OUT/'historical.json').write_text(json.dumps(results,indent=2,allow_nan=False))
