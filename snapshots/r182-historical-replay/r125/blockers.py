"""Entry-only, fail-closed research blockers derived from R124. No order interface."""
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class Policy:
    min_efficiency: float=.20
    shock_multiplier: float=4.
    shock_floor_bps: float=1.
    vol_ratio: float=2.5
    correction_efficiency: float=.30
    min_correction_bars: int=5
    min_observed: int=128
    required_recent: int=20

SAFETY=('DATA_INVALID','RECENT_SHOCK','VOLATILITY_EXPANSION','STOP_RANGE_CONFLICT')
SELECTIVITY=('CHOPPY','UNCONFIRMED_CORRECTION','ADVERSE_FORECAST','EDGE_BELOW_COST')
ALL=SAFETY+SELECTIVITY

def evidence(history,forecast,price,direction,sleeve,policy=Policy()):
    """History 256 completed M5 slots at decision, forecast five strictly future
    quantile rows from previously available model output. No future realized prices."""
    x=np.asarray(history,float); q=np.asarray(forecast,float)
    if (x.shape!=(256,) or q.shape!=(5,21) or direction not in (-1,1)
        or sleeve not in ('A','B') or not np.isfinite(price) or price<=0
        or np.isinf(x).any() or np.isfinite(x).sum()<policy.min_observed
        or np.any(x[np.isfinite(x)]<=0) or not np.isfinite(x[-policy.required_recent:]).all()
        or not np.isfinite(q).all() or np.any(q<=0) or np.any(np.diff(q,axis=1)<-1e-5)
        or not np.isclose(x[-1],price,rtol=1e-10,atol=0)):
        return {'valid':False,'flags':['DATA_INVALID']}
    r=np.diff(np.log(x))*10000
    recent=r[-19:]; total=float(np.sum(abs(recent)))
    efficiency=abs(float(np.sum(recent)))/total if total else 0.
    ref=r[-65:-5]; ref=ref[np.isfinite(ref)]
    if len(ref)<30:return {'valid':False,'flags':['DATA_INVALID']}
    typical=max(float(np.median(abs(ref))),policy.shock_floor_bps)
    shock=float(np.max(abs(r[-3:])))
    pastvol=float(np.sqrt(np.mean(ref**2)))
    recentvol=float(np.sqrt(np.mean(r[-5:]**2)))
    ratio=recentvol/max(pastvol,policy.shock_floor_bps)
    k=policy.min_correction_bars
    tail=r[-k:]; net=direction*float(np.sum(tail)); eff=net/max(float(np.sum(abs(tail))),1e-12)
    ten=direction*float(np.sum(r[-10:]))
    moves=direction*(q[:,10]/price-1)*10000
    flags=[]
    if shock>=policy.shock_multiplier*typical:flags.append('RECENT_SHOCK')
    if ratio>=policy.vol_ratio:flags.append('VOLATILITY_EXPANSION')
    if efficiency<policy.min_efficiency:flags.append('CHOPPY')
    if sleeve=='A' and (eff<policy.correction_efficiency or ten<=0):flags.append('UNCONFIRMED_CORRECTION')
    if moves[-1]<0 and np.sum(moves<0)>=3:flags.append('ADVERSE_FORECAST')
    return dict(valid=True,flags=flags,efficiency=efficiency,shock_bps=shock,shock_ref_bps=typical,vol_ratio=ratio,correction_efficiency=eff,correction_ten_bps=ten,median_moves_bps=moves.tolist(),quantiles=q.tolist())

def entry_flags(ev,entry,stop,direction,cost):
    """Add quote/plan-dependent checks. A marginal tail touching stop is an
    uncertainty veto, NOT a probability of stop execution."""
    flags=list(ev['flags'])
    if not ev['valid']:return flags
    if not all(np.isfinite(v) for v in (entry,stop,cost)) or min(entry,stop)<=0 or cost<0 or direction not in (-1,1) or direction*(entry-stop)<=0:
        return flags+['DATA_INVALID']
    q=np.asarray(ev['quantiles']);tail=q[:,1 if direction==1 else 19]
    if np.any(direction*(tail-stop)<=0):flags.append('STOP_RANGE_CONFLICT')
    median_edge=direction*(q[-1,10]/entry-1)*10000
    if median_edge<=cost:flags.append('EDGE_BELOW_COST')
    return flags

def restrict(factor,flags,enabled=ALL,*,protective_exit=False):
    """Never use entry blockers to suppress an existing protective exit."""
    if protective_exit:return factor
    if not np.isfinite(factor) or not 0<=factor<=1:raise ValueError('factor outside original risk allowance')
    return 0. if 'DATA_INVALID' in flags or set(flags).intersection(enabled) else factor
