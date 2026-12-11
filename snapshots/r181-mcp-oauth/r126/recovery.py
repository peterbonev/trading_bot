"""Pure entry-suspension state transitions on completed M5 candles.
No polling, order submission, or protective-exit modification."""
from dataclasses import dataclass
import numpy as np

@dataclass(frozen=True)
class Policy:
    shock_on: float=4.
    shock_off: float=2.
    volatility_on: float=2.5
    volatility_off: float=1.5
    floor_bps: float=1.
    calm_bars: int=3

@dataclass(frozen=True)
class State:
    at: int|None=None
    data: bool=True
    shock: bool=False
    volatility: bool=False
    data_calm: int=0
    shock_calm: int=0
    volatility_calm: int=0

STEP=300000

def observe(x,policy=Policy()):
    """R125-compatible causal market quality, independent of forecast availability."""
    x=np.asarray(x,float)
    if (x.shape!=(256,) or np.isinf(x).any() or np.isfinite(x).sum()<128
        or np.any(x[np.isfinite(x)]<=0) or not np.isfinite(x[-20:]).all()):
        return None
    r=np.diff(np.log(x))*10000
    ref=r[-65:-5];ref=ref[np.isfinite(ref)]
    if len(ref)<30:return None
    shock=float(np.max(abs(r[-3:])))/max(float(np.median(abs(ref))),policy.floor_bps)
    vol=float(np.sqrt(np.mean(r[-5:]**2)))/max(float(np.sqrt(np.mean(ref**2))),policy.floor_bps)
    return shock,vol

def latch(active,count,value,on,off,n):
    if value>=on:return True,0
    if not active:return False,0
    count=count+1 if value<=off else 0
    return (False,0) if count>=n else (True,count)

def update(s,at,obs,policy=Policy()):
    if type(at)!=int or at%STEP:raise ValueError('unaligned timestamp')
    if s.at is not None and at<=s.at:raise ValueError('duplicate or reversed event')
    if not 0<policy.shock_off<policy.shock_on or not 0<policy.volatility_off<policy.volatility_on or policy.calm_bars<1:raise ValueError('invalid hysteresis')
    gap=s.at is None or at-s.at!=STEP
    if gap:s=State(at=s.at,data=True,shock=s.shock,volatility=s.volatility)
    if obs is None or len(obs)!=2 or not all(np.isfinite(v) and v>=0 for v in obs):
        return State(at,True,s.shock,s.volatility)
    shock,vol=obs
    dc=s.data_calm+1 if s.data else 0
    data=s.data and dc<policy.calm_bars
    a,ac=latch(s.shock,s.shock_calm,shock,policy.shock_on,policy.shock_off,policy.calm_bars)
    b,bc=latch(s.volatility,s.volatility_calm,vol,policy.volatility_on,policy.volatility_off,policy.calm_bars)
    return State(at,data,a,b,dc if data else 0,ac,bc)

def flags(s):
    return tuple(k for k,v in (('DATA_RECOVERY',s.data),('SHOCK_SUSPENSION',s.shock),('VOLATILITY_SUSPENSION',s.volatility)) if v)

def restrict(factor,s,*,protective_exit=False):
    if protective_exit:return factor
    if not np.isfinite(factor) or not 0<=factor<=1:raise ValueError('invalid risk factor')
    return 0. if flags(s) else factor
