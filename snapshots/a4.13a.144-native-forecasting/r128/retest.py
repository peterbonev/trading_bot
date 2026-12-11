"""Causal frozen-grid breakout/retest state machine. Entry veto only."""
from dataclasses import dataclass,replace
import math
from r126.recovery import STEP

@dataclass(frozen=True)
class Policy:
    max_age: int=20
    retest_band_bps: float=1.
    fail_bps: float=2.
    confirm_bps: float=1.
    confirmations: int=2
    confirmed_lifetime: int=5

@dataclass(frozen=True)
class Episode:
    phase: str='IDLE'
    at: int|None=None
    started: int|None=None
    direction: int=0
    boundary: float=0.
    tier: int=0
    grid: tuple=()
    peak: float=0.
    streak: int=0
    confirmed_at: int|None=None

ACTIVE=('BREAKOUT','EXHAUSTION','RETEST','CONFIRMED','FAILED')

def advance(s,at,price,quality,grid,policy=Policy()):
    """quality is current R127 Evidence. Grid must be known before last bar.
    Only confirmed close observations; no intrabar touch inference."""
    if type(at)!=int or at%STEP or (s.at is not None and at<=s.at):
        raise ValueError('invalid event order')
    if not (0<policy.retest_band_bps<policy.fail_bps and policy.confirm_bps>0 and policy.confirmations>=1 and policy.max_age>0):
        raise ValueError('invalid policy')
    if (s.at is not None and at-s.at!=STEP) or quality.label=='DATA_UNREADY' or not math.isfinite(price) or price<=0:
        return Episode(phase='DATA_RESET',at=at)
    if quality.label=='FRESH_SHOCK':
        return Episode(phase='SHOCK_RESET',at=at)
    if s.started is not None and (at-s.started)//STEP>policy.max_age:
        return Episode(phase='EXPIRED',at=at)
    if s.phase=='CONFIRMED' and (at-s.confirmed_at)//STEP>policy.confirmed_lifetime:
        return Episode(phase='EXPIRED',at=at)
    if s.phase not in ACTIVE:
        if quality.label!='DIRECTIONAL_BREAKOUT' or not grid or quality.direction not in (-1,1):
            return Episode(at=at)
        d=quality.direction; levels=tuple(grid[2] if d==1 else grid[3])
        if len(levels)!=3 or any(not math.isfinite(v) or v<=0 for v in levels):
            return Episode(at=at)
        passed=[(i+1,v) for i,v in enumerate(levels) if d*math.log(price/v)*10000>=policy.confirm_bps]
        if not passed:return Episode(at=at)
        tier,boundary=passed[-1]
        return Episode('BREAKOUT',at,at,d,boundary,tier,levels,d*math.log(price/boundary)*10000)
    if s.phase=='FAILED':return replace(s,at=at)
    dist=s.direction*math.log(price/s.boundary)*10000
    peak=max(s.peak,dist)
    if dist<=-policy.fail_bps:
        return replace(s,phase='FAILED',at=at,peak=peak,streak=0)
    if s.phase=='CONFIRMED':
        if dist<0:return replace(s,phase='FAILED',at=at,peak=peak,streak=0)
        return replace(s,at=at,peak=peak)
    if abs(dist)<=policy.retest_band_bps:
        return replace(s,phase='RETEST',at=at,peak=peak,streak=0)
    if s.phase=='RETEST':
        streak=s.streak+1 if dist>=policy.confirm_bps else 0
        if streak>=policy.confirmations:
            return replace(s,phase='CONFIRMED',at=at,peak=peak,streak=streak,confirmed_at=at)
        return replace(s,at=at,peak=peak,streak=streak)
    if peak-dist>=policy.retest_band_bps:
        return replace(s,phase='EXHAUSTION',at=at,peak=peak)
    return replace(s,at=at,peak=peak)

def restrict(factor,s,direction,*,mode='wait',forecast_adverse=False,protective_exit=False):
    if protective_exit:return factor
    if not math.isfinite(factor) or not 0<=factor<=1:raise ValueError('invalid risk factor')
    if mode not in ('wait','strict'):raise ValueError('invalid mode')
    if s is None or s.phase in ('DATA_RESET','SHOCK_RESET'):return 0.
    if s.phase=='FAILED':return 0.
    if s.phase in ('BREAKOUT','EXHAUSTION','RETEST'):return 0.
    if s.phase=='CONFIRMED':
        if s.direction!=direction:return 0.
        if mode=='strict' and (s.tier<2 or forecast_adverse):return 0.
    return factor
