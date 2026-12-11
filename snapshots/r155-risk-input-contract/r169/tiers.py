"""R169: observed Fibonacci tiers and restrictive allocation evidence, offline only."""
from dataclasses import dataclass
from collections import deque
from math import isfinite
from r119.math_core import slope
from r121.pivot_core import stage
from r126.recovery import State, flags
from r128.retest import Episode, restrict

M=60000
BPS=(0,2500,5000,10000)
SCALE=100000000


def require(ok,why):
    if not ok:raise ValueError(why)


@dataclass(frozen=True)
class Grid:
    end:int
    observed:int
    levels:tuple


@dataclass(frozen=True)
class Observation:
    frame:int
    at:int
    observed:int
    grid:Grid|None
    direction:int
    price:float|None
    crosses:tuple
    local_direction:int
    reason:str


class Tracker:
    """Streaming R121 five-bar UTC grids; R122 local direction flip semantics.
    Rows use the R168 completed candle contract. A grid is usable only if the
    previous bar and grid were observed during the current bar's interval.
    """
    def __init__(self,frame):
        require(type(frame) is int and frame in (1,5),'FRAME')
        self.frame=frame;self.step=frame*M;self.width=5*self.step
        self.last=-1;self.seen=-1;self.reset()
    def reset(self):
        self.block=[];self.grid=None;self.history=deque(maxlen=20);self.prior=None;self.direction=0
    def push(self,row):
        t=row['end_ms'];a=row['start_ms'];seen=row['observed_at_ms'];s=self.step
        require(row['frame']=='M'+str(self.frame) and all(type(x) is int for x in (t,a,seen)) and 0<=a<t and a==t-s and t%s==0 and t>self.last and seen>=t and seen>=self.seen,'CANDLE_CLOCK')
        gap=self.last>=0 and t-self.last!=s;self.last=t;self.seen=seen
        if gap:self.reset()
        require(row['quality'] in ('FULL_OPEN','CLOSED','MIXED_CLOSED','INVALID'),'QUALITY')
        if row['quality']!='FULL_OPEN':
            self.reset();return Observation(self.frame,t,seen,None,0,None,(),0,'GAP_OR_CLOSURE')
        v=row['mid2'];require(row['full_window'] is True and row['all_minutes_mid_observed'] is True and row['mid2_scale']==2*SCALE and isinstance(v,list) and len(v)==4 and all(type(x) is int and x>0 for x in v),'OHLC')
        o,h,l,c=(x/(2*SCALE) for x in v);require(l<=min(o,c)<=max(o,c)<=h,'OHLC_ORDER')
        g=self.grid;prior=self.prior
        if g is None or g.end!=a//self.width*self.width or prior is None or not a<=prior[1]<t or g.observed>prior[1]:g=None
        if not self.direction and len(self.history)==20:
            z=slope(tuple(self.history));self.direction=int(z>0)-int(z<0)
        old=self.direction;crosses=()
        if g is not None:
            crosses=tuple((d,new) for d in (-1,1) if (new:=stage(c,g.levels,d))>stage(prior[0],g.levels,d))
            if old and (-old,3) in crosses:self.direction=-old
        self.history.append(c);self.prior=(c,seen)
        if a%self.width==0:self.block=[]
        self.block.append((a,h,l,c))
        if t%self.width==0:
            block=self.block;self.block=[];self.grid=None
            if len(block)==5 and [x[0] for x in block]==list(range(t-self.width,t,s)):
                hi=max(x[1] for x in block);lo=min(x[2] for x in block);p=(hi+lo+c)/3;span=hi-lo
                if span>0:
                    r=tuple(p+k*span for k in (.382,.618,1.));sup=tuple(p-k*span for k in (.382,.618,1.))
                    if min(sup)>0:self.grid=Grid(t,seen,(p,span,r,sup))
        return Observation(self.frame,t,seen,g,old,c,crosses,self.direction,'OBSERVED' if g is not None else 'GRID_UNAVAILABLE')


@dataclass(frozen=True)
class Intent:
    symbol:str
    at:int
    observed:int
    grid_end:int|None
    direction:int
    tier:int
    action:str
    reason:str


class EpisodeTracker:
    """Separate progressive research episode; NOT R128's frozen highest-tier retest.
    No inferred skipped stages, no promotion at a new grid or on same-close ties.
    """
    def __init__(self,symbol):
        require(symbol in ('EUR/USD','GBP/USD'),'SYMBOL');self.symbol=symbol;self.last=-1;self.reset()
    def reset(self):self.grid=None;self.direction=0;self.tier=0;self.started=None
    def push(self,o):
        require(isinstance(o,Observation) and o.frame==5 and o.at>self.last,'EPISODE_ORDER')
        gap=self.last>=0 and o.at-self.last!=5*M;self.last=o.at
        reason='NO_TRANSITION';action='NONE';grid=self.grid;d=self.direction;tier=self.tier
        if self.tier:
            if gap or o.grid is None or o.observed-o.at>M:reason='DATA_OR_CLOCK'
            elif o.grid!=self.grid:reason='GRID_ROLLOVER'
            elif o.at-self.started>=120*M or (tier==1 and o.at-self.started>=20*M):reason='TIMEOUT'
            elif stage(o.price,grid.levels,d)<tier or any(x==-d and k>=2 for x,k in o.crosses):reason='LEVEL_INVALIDATED'
            elif any(x==d and k>tier+1 for x,k in o.crosses):reason='SKIPPED_TIER'
            elif (d,tier+1) in o.crosses:
                tier+=1;self.tier=tier;action='ADVANCE';reason='OBSERVED_CROSS'
            if reason not in ('NO_TRANSITION','OBSERVED_CROSS'):
                self.reset();action='INVALIDATE';tier=0
        elif not gap and o.grid is not None and o.observed-o.at<=M:
            # Both directional crossings are computed from the same prior grid.
            if len(o.crosses)==1 and o.crosses[0][1]==1:
                d,_=o.crosses[0];grid=o.grid;self.grid=grid;self.direction=d;self.tier=tier=1;self.started=o.at
                action='EARLY_VIRTUAL';reason='OBSERVED_CROSS'
            elif o.crosses:reason='NO_SEQUENTIAL_EARLY'
        return Intent(self.symbol,o.at,o.observed,grid.end if grid else None,d,tier,action,reason)


def review(intent,decision=None,recovery=None,*,retest=None,strict_retest=False):
    """Restrict an existing R151/R146 shadow decision; never create a Signal/order.
    Caller identity/timing and plan provenance remain unqualified. The R163 signal
    cannot represent virtual-only early stages or independent half-factor caps.
    """
    require(isinstance(intent,Intent) and type(intent.tier) is int and intent.tier in range(4) and intent.symbol in ('EUR/USD','GBP/USD'),'INTENT')
    base=dict(kind='R169_ALLOCATION_REVIEW1',symbol=intent.symbol,at=intent.at,observed_at_ms=intent.observed,tier=intent.tier,direction=intent.direction,action=intent.action,tier_ceiling_bp=BPS[intent.tier],effective_ceiling_bp=0,risk_ceiling=0,source_authenticated=False,execution_enabled=False,admission='HOLD')
    if intent.action=='INVALIDATE':return dict(base,reason='CLOSE_OR_CANCEL_EVIDENCE')
    if intent.action=='EARLY_VIRTUAL':return dict(base,reason='EARLY_VIRTUAL_ONLY')
    if intent.action!='ADVANCE':return dict(base,reason='NO_NEW_ALLOCATION')
    try:
        require(intent.tier in (2,3) and type(intent.direction) is int and intent.direction in (-1,1) and type(intent.grid_end) is int and type(intent.at) is int and type(intent.observed) is int and 0<=intent.grid_end<intent.at<=intent.observed<=intent.at+M and type(strict_retest) is bool,'TIER')
        require(type(decision) is dict and decision['execution_enabled'] is False and decision['reason']=='SHADOW_PLAN' and decision['symbol']==intent.symbol and decision['signal_ms']==intent.at,'ORIGINAL_PLAN_REQUIRED')
        p=decision['plan'];require(type(decision['quote_ms']) is int and type(p) is dict and p['execution_enabled'] is False and p['signal_ms']==intent.at and p['quote_ms']==decision['quote_ms'] and intent.observed<=p['quote_ms']<=intent.at+M,'PLAN_CLOCK')
        require(p['sleeve'] in ('LONG_A','LONG_B','SHORT_A','SHORT_B') and (p['sleeve'].startswith('LONG'))==(intent.direction==1),'PLAN_DIRECTION')
        bid,ask,stop,target=(decision['bid'],decision['ask'],p['stop'],p['target'])
        require(all(type(x) is int and x>0 for x in (bid,ask,stop,target)) and bid<=ask and (stop<bid<=ask<target if intent.direction==1 else target<bid<=ask<stop),'PLAN_GEOMETRY')
        factor=p['factor_bp'];require(type(factor) is int and factor in (5000,10000),'PLAN_FACTOR')
        require(isinstance(recovery,State) and recovery.at==intent.at and not flags(recovery),'RECOVERY_VETO')
        if strict_retest:
            require(isinstance(retest,Episode) and retest.at==intent.at and retest.phase=='CONFIRMED' and restrict(1.,retest,intent.direction,mode='strict')==1.,'RETEST_VETO')
        cap=BPS[intent.tier]*factor//10000
        return dict(base,effective_ceiling_bp=cap,risk_ceiling=2*SCALE*cap//10000,reason='OFFLINE_CEILING_ONLY')
    except (ValueError,TypeError,KeyError,AttributeError):
        return dict(base,reason='UPSTREAM_EVIDENCE_HOLD')


class Observer:
    """R168 batch consumer; all rows must come from the same symbol's replay."""
    def __init__(self,symbol):self.trackers={n:Tracker(n) for n in (1,5)};self.episode=EpisodeTracker(symbol)
    def push(self,rows):
        out=[]
        for row in rows:
            n={'M1':1,'M5':5}.get(row['frame'])
            if n is not None:
                o=self.trackers[n].push(row)
                if n==5:out.append((o,self.episode.push(o)))
        return out
