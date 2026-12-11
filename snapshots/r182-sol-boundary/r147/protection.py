"""Offline alerts only; no order placement or actual position authority."""
from dataclasses import dataclass,replace
from statistics import mean,pstdev
from decimal import Decimal,ROUND_FLOOR,ROUND_CEILING
from math import isfinite
from events import Quote,MINUTE,SCALE
@dataclass(frozen=True)
class Position:
    epoch:int
    symbol:str
    amount:int
    opened:int
    deadline:int
    stop:int
    target:int
    lower:int
    upper:int
    sleeve:str
    trade_generation:int
    def validate(self):
        if any(type(x) is not int for x in (self.epoch,self.amount,self.opened,self.deadline,self.stop,self.target,self.lower,self.upper,self.trade_generation)) or not self.epoch>0 or not self.trade_generation>0 or not self.amount or not 0<=self.opened<self.deadline or not 0<self.lower<self.upper or not 0<self.stop or not 0<self.target or not (self.stop<self.target if self.amount>0 else self.stop>self.target) or self.sleeve not in (('LONG_A','LONG_B') if self.amount>0 else ('SHORT_A','SHORT_B')):
            raise ValueError('invalid position plan')

def bands(rows,at):
    """R58: previous 20 completed contiguous H1 closes, fixed at entry.
    Observed, not market-qualified. Return integer outward rounded limits."""
    hour=60*MINUTE
    if type(at) is not int or at<0 or at%hour or len(rows)!=20:raise ValueError('H1 warmup')
    vals=[]
    for i,r in enumerate(rows):
        if r['frame']!='H1' or r['end_ms']!=at-(19-i)*hour or r['start_ms']!=r['end_ms']-hour or r['observed_at_ms']>at or not r['full_window'] or not r['all_minutes_mid_observed'] or r['mid2'] is None:raise ValueError('invalid band evidence')
        vals.append(r['mid2'][3]/2)
    if len({(r['epoch'],r['symbol']) for r in rows})!=1:raise ValueError('mixed band identity')
    m=mean(vals);sd=pstdev(vals)
    import math
    lo,hi=math.floor(m-2*sd),math.ceil(m+2*sd)
    if not 0<lo<hi:raise ValueError('degenerate bands')
    return lo,hi

def alert(p,q,*,observed_amount,trade_generation,trade_online,feed_online,receipt_age_ms,max_age_ms):
    """On each accepted quote; stop first, then time, then two-sided BB, then target.
    No fill-price or broker-side protection claim. Entry vetoes are not inputs."""
    out=dict(reason='HOLD_UNKNOWN',execution_enabled=False,price=None)
    try:
        p.validate();q.validate()
        if not (trade_online and feed_online and trade_generation==p.trade_generation and (q.epoch,q.symbol)==(p.epoch,p.symbol) and type(receipt_age_ms) is int and type(max_age_ms) is int and 0<=receipt_age_ms<=max_age_ms and q.at>=p.opened):return out
        if type(observed_amount) is not int:return out
        if observed_amount==0:return dict(out,reason='FLAT_OBSERVED')
        if observed_amount!=p.amount:return out
        price=q.bid if p.amount>0 else q.ask;d=1 if p.amount>0 else -1
        if d*(price-p.stop)<=0:reason='STOP_BREACHED'
        elif q.at>=p.deadline:reason='TIME'
        elif price<=p.lower:reason='LOWER_BAND'
        elif price>=p.upper:reason='UPPER_BAND'
        elif d*(price-p.target)>=0:reason='TARGET_REACHED'
        else:reason='MONITOR'
        return dict(out,reason=reason,price=price)
    except (ValueError,TypeError):return out

def tighten(p,context,available_at,tick):
    """R97D B-sleeve trailing formula. Conservative tick rounding, no widening."""
    p.validate()
    if not p.sleeve.endswith('_B') or not p.opened<context.at<=min(p.deadline,available_at) or type(tick) is not int or tick<=0:return p
    d=1 if p.amount>0 else -1
    pivot=context.low if d==1 else context.high
    if None in (pivot,context.atr,context.sd) or not all(isfinite(x) for x in (pivot,context.atr,context.sd,context.close)) or context.atr<=0 or context.sd<0:return p
    stop=pivot-d*(.15 if context.sd/context.atr<=1 else .25)*context.atr
    raw=Decimal(str(stop))*SCALE/Decimal(tick)
    s=int(raw.to_integral_value(rounding=ROUND_FLOOR if d==1 else ROUND_CEILING))*tick
    if s>0 and d*(s-p.stop)>0 and d*(context.close*SCALE-s)>0 and d*(p.target-s)>0:return replace(p,stop=s)
    return p
