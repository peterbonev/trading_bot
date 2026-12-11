"""R97B structural research core; not a recovered R83 baseline or order engine."""
from dataclasses import dataclass
from math import isfinite

HOUR = 3600000
RATIOS = (236, 382, 500, 618, 786)  # thousandths, stable identities


@dataclass(frozen=True)
class Bar:
    at: int  # UTC H1 close, not open
    o: float
    h: float
    l: float
    c: float

    def __post_init__(self):
        if type(self.at) is not int or self.at < 0 or self.at % HOUR:
            raise ValueError('unaligned H1 close')
        if not all(isfinite(x) and x > 0 for x in (self.o,self.h,self.l,self.c)) or not self.l <= min(self.o,self.c) <= max(self.o,self.c) <= self.h:
            raise ValueError('invalid OHLC')


@dataclass(frozen=True)
class Pivot:
    at: int
    direction: int
    price: float


@dataclass(frozen=True)
class Swing:
    origin: Pivot
    extreme: Pivot

    @property
    def direction(self): return self.extreme.direction
    @property
    def span(self): return self.direction * (self.extreme.price-self.origin.price)
    def level(self, ratio): return self.extreme.price-self.direction*self.span*ratio/1000


class Structure:
    """Strict five-bar pivots confirmed at the fifth close. Gap resets all history."""
    def __init__(self):
        self.last = None; self.bars = []; self.pivots = []; self.swing = None
        self.since_low = self.since_high = None

    def update(self, bar, atr):
        if not isfinite(atr) or atr <= 0: raise ValueError('positive causal ATR required')
        if self.last is not None and bar.at <= self.last: raise ValueError('nonmonotonic H1')
        if self.last is not None and bar.at-self.last != HOUR:
            self.bars=[]; self.pivots=[]; self.swing=None
            self.since_low=self.since_high=None
        self.last=bar.at; self.bars=(self.bars+[bar])[-5:]
        if self.since_low is not None:
            self.since_low=min(self.since_low,bar.l); self.since_high=max(self.since_high,bar.h)
        changed=False
        if len(self.bars)==5:
            a,b,x,c,d=self.bars; others=(a,b,c,d)
            hi=all(x.h>z.h for z in others); lo=all(x.l<z.l for z in others)
            if hi != lo:
                p=Pivot(x.at,1 if hi else -1,x.h if hi else x.l)
                if not self.pivots or self.pivots[-1].direction!=p.direction:
                    self.pivots=(self.pivots+[p])[-2:]; changed=True
                elif p.direction*(p.price-self.pivots[-1].price)>0:
                    self.pivots[-1]=p; changed=True
                if changed:
                    self.since_low=min(c.l,d.l); self.since_high=max(c.h,d.h)
                    self.swing=None
                    if len(self.pivots)==2:
                        s=Swing(*self.pivots)
                        if s.span>=atr: self.swing=s
        s=self.swing
        if s and (self.since_low<=s.origin.price if s.direction==1 else self.since_high>=s.origin.price):
            self.swing=None
        return self.swing


@dataclass
class LevelState:
    phase: str = 'IDLE'
    since: int = -1
    last: int = -1

    def update(self, bar, previous, q, d, atr):
        """One transition per closed H1. Never infer intrabar event order."""
        if d not in (-1,1) or not all(isfinite(x) and x>0 for x in (previous,q,atr)): raise ValueError('invalid level inputs')
        if bar.at<=self.last: raise ValueError('nonmonotonic level update')
        if self.last>=0 and bar.at-self.last!=HOUR: self.phase='IDLE';self.since=-1
        self.last=bar.at
        def set_phase(p): self.phase=p; self.since=bar.at
        dist=d*(bar.c-q)/atr; prior=d*(previous-q)/atr
        hit=bar.l<=q+.15*atr and bar.h>=q-.15*atr
        directional=d*(bar.c-bar.o)>0
        age=(bar.at-self.since)//HOUR
        phase=self.phase
        if phase in ('REJECT_SEQ','RETEST'):
            if dist<-.15 or age>2: set_phase('IDLE'); return None
            if age>=1 and dist>.15 and d*(bar.c-previous)>0 and directional:
                result='A' if phase=='REJECT_SEQ' else 'B';set_phase('IDLE');return result
            return None
        if phase=='BREAK':
            if age>4 or dist<-.15: set_phase('IDLE');return None
            if age>=1 and hit and dist>.05 and directional:set_phase('RETEST')
            return None
        if prior<=0 and dist>.10 and directional:
            set_phase('BREAK');return None
        if phase=='TOUCH':
            if age>3 or dist<-.15:set_phase('IDLE');return None
            if age>=1 and hit and prior>0 and dist>.05 and directional:set_phase('REJECT_SEQ')
            return None
        if hit:set_phase('TOUCH')
        elif phase=='APPROACH' and age>4:set_phase('IDLE')
        elif abs(dist)<=.60 and phase!='APPROACH':set_phase('APPROACH')
        return None


@dataclass(frozen=True)
class Event:
    at: int
    swing: Swing
    ratio: int
    direction: int
    variant: str
    level: float


class Engine:
    def __init__(self):
        self.structure=Structure();self.swing=None;self.previous=None;self.states={}

    def update(self, bar, atr):
        s=self.structure.update(bar,atr)
        # Do not consume the bar that first makes a swing observable.
        if s!=self.swing:
            self.swing=s;self.states={}
            if s:self.states={(r,d):LevelState(last=bar.at) for r in RATIOS for d in (-1,1)}
            self.previous=bar;return []
        out=[]
        if s and self.previous and bar.at-self.previous.at==HOUR:
            for (r,d),state in self.states.items():
                q=s.level(r);v=state.update(bar,self.previous.c,q,d,atr)
                if v:out.append(Event(bar.at,s,r,d,v,q))
        self.previous=bar;return out


@dataclass(frozen=True)
class Evidence:
    at: int
    d1: int
    h4: int
    rsi: float
    adx: float
    di: int
    h1_momentum: tuple  # signed changes in MACD histogram, RSI, ROC
    m15_momentum: tuple


def admit(event, e):
    """Technical-only proposal classification; supplied evidence must be causal.
    No entry price, SL/TP, fill, account sizing, or neural decision here.
    """
    if event.at!=e.at or any(type(x) is not int or x not in (-1,0,1) for x in (e.d1,e.h4,e.di)):
        return None
    if e.d1==0 or e.d1!=e.h4 or not isfinite(e.rsi) or not 25<=e.rsi<=75 or not isfinite(e.adx) or not 0<=e.adx<=100:
        return None
    d=event.direction
    if type(d) is not int or d not in (-1,1) or event.variant not in ('A','B'):return None
    if len(e.h1_momentum)!=3 or len(e.m15_momentum)!=3:return None
    changes=e.h1_momentum+e.m15_momentum
    if not all(isfinite(x) for x in changes):return None
    score=sum(d*x>0 for x in changes)+int(e.di==d)
    continuation=d==e.d1
    if score<5 or event.variant!=('B' if continuation else 'A'):return None
    if continuation and (e.adx<20 or e.di!=d):return None
    return ('LONG' if d==1 else 'SHORT')+'_'+event.variant
