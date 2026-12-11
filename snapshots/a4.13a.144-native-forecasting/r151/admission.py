"""Causal shadow nomination handoff; no order transport or execution authority."""
from dataclasses import dataclass
from collections import OrderedDict,deque
from itertools import groupby
from math import nan,isfinite
from r149.service import Consumer
from r146.strategy import prepare
from r97d.execution import Candidate,Context,Quote as PlanQuote,Pivots
from r119.math_core import slope
from r121.pivot_core import stage
from r126.recovery import State,Policy,observe,update
from r150.worker import M,monotonic_ms

class Grid:
    """Incremental equivalent of R122 grid_state; only completed UTC 5-bar blocks."""
    def __init__(self,n):
        self.step=n*M;self.last=None;self.block=None;self.blocks={};self.hist=deque(maxlen=20)
        self.direction=0;self.prior=None;self.epoch=None;self.flips=0
    def push(self,t,bar):
        step=self.step;size=5*step;key=t//size*size
        if self.last is not None and t<=self.last:raise ValueError('grid order')
        if self.last is not None and t-self.last!=step:
            self.hist.clear();self.direction=0;self.prior=None;self.block=None
        self.last=t
        g=self.blocks.get(key-size)
        if not self.direction and len(self.hist)==20:
            x=slope(self.hist);self.direction=int(x>0)-int(x<0)
        c=bar[3];cross=warning=0;old=self.direction
        if self.direction and g is not None and self.prior is not None:
            a=stage(self.prior,g,-self.direction);b=stage(c,g,-self.direction)
            cross=b if b>a else 0;warning=b
            if cross==3:self.direction=-self.direction;warning=0;self.flips+=1
        self.hist.append(c);self.prior=c
        if self.block is None or self.block[0]!=key:self.block=(key,bar[1],bar[2],1)
        else:
            _,h,l,n=self.block;self.block=(key,max(h,bar[1]),min(l,bar[2]),n+1)
        _,h,l,n=self.block
        if t+step==key+size and n==5 and h>l:
            p=(h+l+c)/3;span=h-l
            self.blocks[key]=(p,span,tuple(p+r*span for r in (.382,.618,1.)),tuple(p-r*span for r in (.382,.618,1.)))
        self.blocks={k:v for k,v in self.blocks.items() if k>=key-size}
        new=self.blocks.get((t+step)//size*size-size)
        return dict(direction=self.direction,previous_direction=old,warning=warning,cross=cross,grid=new,observed_grid=g,price=c,flips=self.flips)

class Evidence:
    def __init__(self):
        self.grids={n:Grid(n) for n in (1,5)};self.states={};self.history=OrderedDict()
        self.recovery=State();self.policy=Policy(calm_bars=5)
        self.pivots={k:Pivots(n*M) for k,n in [('M15',15),('H1',60),('H4',240)]};self.latest={}
    def context(self,at):
        return tuple(self.history.get(at-j*5*M,nan) for j in range(255,-1,-1))
    def push(self,rows):
        for r in rows:
            k=r['frame'];t=r['end_ms'];n={'M1':1,'M5':5}.get(k)
            good=r['full_window'] and r['all_minutes_mid_observed'] and r['mid2'] is not None
            if good:bar=tuple(x/r['mid2_scale'] for x in r['mid2'])
            if n:
                if good:self.states[n]=(t,self.grids[n].push(r['start_ms'],bar))
                else:self.states.pop(n,None)
                if n==5:
                    if good:self.history[t]=bar[3]
                    while len(self.history)>258:self.history.popitem(last=False)
                    self.recovery=update(self.recovery,t,observe(self.context(t),self.policy) if good else None,self.policy)
            if k in self.pivots:
                if good:self.latest[k]=(t,self.pivots[k].push(t,*bar))
                else:
                    self.latest.pop(k,None);self.pivots[k]=Pivots({'M15':15,'H1':60,'H4':240}[k]*M)
    def inputs(self,at,feature):
        if any(n not in self.states or self.states[n][0]!=at for n in (1,5)):return None
        levels=[]
        for k,n in [('H1',60),('H4',240),('M15',15)]:
            if k in self.latest and self.latest[k][0]==at//(n*M)*(n*M):levels.extend(v for v in self.latest[k][1] if v is not None)
        if 'H1' not in self.latest or self.latest['H1'][0]!=at:return None
        lo,hi=self.latest['H1'][1]
        return dict(context=Context(at,tuple(levels),lo,hi,feature.atr,feature.bb_sd,feature.close),
                    states={n:v[1] for n,v in self.states.items()},history=self.context(at),recovery=self.recovery)

def decide(scheduler,epoch,symbol,candidate,technical,inputs,q,decision_mono,tick,cost_bps):
    q.validate();at=candidate.event.at
    if scheduler.epoch!=epoch or q.epoch!=epoch or q.symbol!=symbol:return None,'EPOCH_VETO'
    if not at<=q.at<=at+M:return None,'QUOTE_VETO'
    if inputs is None:return None,'STRUCTURE_UNAVAILABLE'
    forecasts=scheduler.evidence(symbol,at,q.at,decision_mono)
    if forecasts is None:return None,'FORECAST_UNAVAILABLE'
    bid=q.bid/100000000;ask=q.ask/100000000
    return prepare(candidate,technical,forecasts=forecasts,quote=PlanQuote(q.at,(bid,),(ask,),True,False,bid,ask),tick=tick,cost_bps=cost_bps,**inputs)

class Admission:
    def __init__(self,scheduler,ticks,cost_bps,clock=monotonic_ms,max_age_ms=2000):
        self.scheduler=scheduler;self.ticks=dict(ticks);self.cost=cost_bps;self.clock=clock;self.epoch=None;self.structures={}
        if not isfinite(cost_bps) or cost_bps<0:raise ValueError('cost')
        if type(max_age_ms) is not int or not 1<=max_age_ms<=10000:raise ValueError('receipt age')
        self.max_age_ms=max_age_ms
    def reset(self):
        self.epoch=None;self.structures.clear()
    def push(self,q,rows,candidates,receipt):
        if self.epoch!=q.epoch:self.reset();self.epoch=q.epoch
        st=self.structures.setdefault(q.symbol,Evidence());out=[]
        for at,g in groupby(rows,key=lambda r:r['end_ms']):
            st.push(list(g))
            for event,sleeve,feature,technical,observed_at in candidates:
                if event.at!=at:continue
                decision=self.clock()
                if type(receipt) is not int or not 0<=decision-receipt<=self.max_age_ms:
                    plan,why=None,'RECEIPT_VETO'
                elif q.symbol not in self.ticks or observed_at!=q.at:
                    plan,why=None,'OBSERVATION_VETO'
                else:
                    plan,why=decide(self.scheduler,q.epoch,q.symbol,Candidate(event,sleeve,feature),technical,st.inputs(at,feature),q,decision,self.ticks[q.symbol],self.cost)
                out.append(dict(epoch=q.epoch,symbol=q.symbol,sequence=q.sequence,quote_ms=q.at,bid=q.bid,ask=q.ask,receipt_ms=receipt,decision_ms=decision,signal_ms=at,reason=why,plan=plan,execution_enabled=False))
        return out
