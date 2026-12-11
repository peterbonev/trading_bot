"""Causal abnormality classification and bounded entry exception, offline research."""
from dataclasses import dataclass
import numpy as np
from r126.recovery import observe, flags, State, Policy as RecoveryPolicy

@dataclass(frozen=True)
class Policy:
    efficiency: float=.65
    max_impulse_share: float=.65
    followthrough_bars: int=3
    min_breakout_bps: float=1.
    fresh_shock: float=4.
    exception_factor: float=.5

@dataclass(frozen=True)
class Evidence:
    label: str
    direction: int=0
    efficiency: float=0.
    impulse_share: float=0.
    fresh_ratio: float=0.
    boundary: float=0.
    breakout_bps: float=0.

def classify(history,state,policy=Policy()):
    """256 completed M5 closes; no future data. Breakout reference excludes
    the five recent returns and is a 20-close range, not intrabar OHLC."""
    x=np.asarray(history,float)
    if observe(x) is None or state.data or not np.isfinite(x[-25:]).all():
        return Evidence('DATA_UNREADY')
    r=np.diff(np.log(x))*10000
    ref=r[-65:-5];ref=ref[np.isfinite(ref)]
    typical=max(float(np.median(abs(ref))),1.)
    tail=r[-5:];total=float(np.sum(abs(tail)))
    net=float(np.sum(tail));d=int(net>0)-int(net<0)
    eff=abs(net)/total if total else 0.
    share=float(np.max(abs(tail)))/total if total else 0.
    fresh=abs(float(tail[-1]))/typical
    old=x[-25:-5];boundary=float(max(old) if d==1 else min(old)) if d else float(x[-1])
    dist=d*float(np.log(x[-1]/boundary))*10000
    e=lambda label:Evidence(label,d,eff,share,fresh,boundary,dist)
    if fresh>=policy.fresh_shock:return e('FRESH_SHOCK')
    if not (state.shock or state.volatility):return e('NORMAL')
    # All last three closes outside the old range, with direction on at least
    # two of three returns; prohibit one-spike dominated paths.
    if (d and eff>=policy.efficiency and share<=policy.max_impulse_share
        and dist>=policy.min_breakout_bps
        and np.all(d*(x[-policy.followthrough_bars:]-boundary)>0)
        and np.sum(d*r[-policy.followthrough_bars:]>0)>=2):
        return e('DIRECTIONAL_BREAKOUT')
    return e('UNSTABLE_ABNORMALITY')

def admission(factor,state,ev,candidate,entry_flags,*,strict=True,policy=Policy(),protective_exit=False):
    """Only existing positively admitted continuation trades may receive a
    reduced-risk exception. Never clears a suspension or creates a signal."""
    if protective_exit:return factor,'PROTECTIVE_EXIT'
    if not np.isfinite(factor) or not 0<=factor<=1:raise ValueError('factor outside original allowance')
    if factor==0:return 0.,'ORIGINAL_VETO'
    if state is None or state.data or 'DATA_INVALID' in entry_flags or ev.label=='DATA_UNREADY':
        return 0.,'DATA_BLOCK'
    if set(entry_flags)&{'CHOPPY','UNCONFIRMED_CORRECTION'}:return 0.,'REGIME_BLOCK'
    if not (state.shock or state.volatility):return factor,'NORMAL_ADMISSION'
    if ev.label!='DIRECTIONAL_BREAKOUT':return 0.,'ABNORMAL_BLOCK'
    if candidate['s'][-1]!='B' or candidate['d']!=ev.direction:return 0.,'DIRECTION_OR_SLEEVE_BLOCK'
    z=candidate['decisions']['5'];s=candidate.get('states',{}).get('5',{})
    if z.get('reason')!='OK' or s.get('direction')!=ev.direction:return 0.,'STRUCTURE_BLOCK'
    if strict and (z.get('support',{}).get('5',0)<2 or z.get('adverse',{}).get('1',3)>=2 or 'ADVERSE_FORECAST' in entry_flags):
        return 0.,'CONFIRMATION_BLOCK'
    if not 0<policy.exception_factor<=1:raise ValueError('invalid exception factor')
    return factor*policy.exception_factor,'BREAKOUT_EXCEPTION'
