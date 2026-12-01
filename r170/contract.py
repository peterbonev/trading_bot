"""Offline virtual episode/position contract. No broker or dispatch interface."""
from dataclasses import dataclass, replace, asdict
from collections import Counter
from decimal import Decimal, ROUND_CEILING
import hashlib
import json
from r169.tiers import Intent, review, BPS, M, SCALE

S=SCALE
SLIP=5000
TICK=1000
STRESS=100000


def require(ok,why):
    if not ok:raise ValueError(why)


def physical(net):return max(0,net),max(0,-net)


def digest(x):return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()


@dataclass(frozen=True)
class Quote:
    at:int
    bid:int
    ask:int


@dataclass(frozen=True)
class Frame:
    epoch:int
    sequence:int
    symbol:str
    quote:Quote
    receipt:int
    intent:Intent|None=None
    decision:dict|None=None
    recovery:object=None
    retest:object=None
    # Independently computed original R147 bands, bound to decision by caller.
    bands:tuple|None=None


@dataclass(frozen=True)
class Position:
    stop:int
    target:int
    lower:int
    upper:int
    deadline:int
    sleeve:str


class Simulator:
    """One symbol, one basket, virtual early stage. Inject reviewed R164 Rules.
    No assumption of broker authentication. Quotes have independent receipt clock.
    Fixed stress and stop risk both checked; original B trailing not yet wired.
    """
    def __init__(self,symbol,rules,policy,*,max_units=5000,cost_bps=5,strict_retest=False):
        require(symbol in ('EUR/USD','GBP/USD') and type(max_units) is int and rules.minimum<=max_units<=5000 and max_units%rules.step==0,'CONFIG')
        require(type(cost_bps) is int and 0<=cost_bps<=100 and type(strict_retest) is bool,'CONFIG')
        require(policy.initial==100*S and policy.risk==2*S and 0<policy.leverage<=100 and policy.reserve==20*S and policy.gross_cap==5000*S and policy.max_uncertain_ms==20*M and policy.max_hold_ms==120*M and policy.spread_cap==20000,'FROZEN_POLICY')
        self.symbol=symbol;self.rules=rules;self.p=policy;self.cap=max_units;self.cost=cost_bps;self.strict=strict_retest
        self.cash=policy.initial;self.net=0;self.tier=0;self.factor=10000;self.direction=0;self.grid=None;self.base=None;self.start=None;self.reference=0;self.pos=None;self.pending=None;self.cancel_after=None
        self.epoch=None;self.seq=0;self.at=-1;self.receipt=-1;self.turnover=0;self.fees=0;self.count=Counter();self.ledger=hashlib.sha256();self.peak=self.cash;self.dd=0
    def record(self,f,why):
        self.count[why]+=1
        self.ledger.update((digest(dict(epoch=f.epoch,sequence=f.sequence,at=f.quote.at,receipt=f.receipt,bid=f.quote.bid,ask=f.quote.ask,intent=asdict(f.intent) if f.intent else None,decision_sha256=digest(f.decision) if f.decision is not None else None,reason=why,tier=self.tier,net=self.net,factor=self.factor,cash=self.cash))+ '\n').encode())
    def equity(self,q):return self.rules.liquid(self.cash,physical(self.net),q)
    def transact(self,q,target):
        self.cash,vol=self.rules.transition(self.cash,physical(self.net),physical(target),q);self.net=target;self.turnover+=vol;self.fees+=self.rules.fee(vol)
    def clear(self):
        self.tier=0;self.factor=10000;self.direction=0;self.grid=None;self.base=None;self.start=None;self.reference=0;self.pos=None;self.pending=None;self.cancel_after=None
    def flat(self,f,why):
        self.transact(f.quote,0);self.clear();self.record(f,why)
    def validate(self,f):
        q=f.quote;require(f.symbol==self.symbol and all(type(x) is int for x in (f.epoch,f.sequence,f.receipt,q.at,q.bid,q.ask)) and f.epoch>0 and f.sequence>self.seq and f.receipt>=0 and f.receipt>=self.receipt and 0<=q.at and q.at>=self.at and STRESS+SLIP<q.bid<=q.ask and q.bid%TICK==q.ask%TICK==0,'FRAME')
        require(self.epoch is None or f.epoch==self.epoch,'EPOCH_CHANGE')
        if f.intent is not None:
            i=f.intent;require(isinstance(i,Intent) and i.symbol==self.symbol and i.observed==q.at and i.at<=i.observed,'INTENT_BINDING')
        else:require(f.decision is None,'UNBOUND_DECISION')
        self.epoch=f.epoch;self.seq=f.sequence;self.receipt=f.receipt;self.at=q.at
    def protection(self,f):
        q=f.quote
        if not self.tier:return False
        if self.net:
            p=self.pos;d=self.direction;raw=q.bid if d==1 else q.ask
            why=('STOP' if d*(raw-p.stop)<=0 else 'TIME' if q.at>=p.deadline else 'BAND' if not p.lower<raw<p.upper else 'TARGET' if d*(raw-p.target)>=0 else None)
            if why is None and self.base-self.equity(q)>=self.p.risk*BPS[self.tier]*self.factor//100000000:why='BASKET_STOP'
            if why is None and self.equity(q)-(abs(self.net)*q.ask+self.p.leverage-1)//self.p.leverage<self.p.reserve:why='MARGIN_RESERVE'
            if why:
                # Conservative target cap; use observed side for adverse gaps.
                if d*(raw-p.target)>=0:
                    px=p.target
                    if d==1:q=Quote(q.at,px,max(px,q.ask))
                    else:q=Quote(q.at,min(px,q.bid),px)
                    self.transact(q,0);self.clear();self.record(f,why)
                else:self.flat(f,why)
                return True
        if q.at-self.start>=self.p.max_hold_ms or (self.tier==1 and q.at-self.start>=self.p.max_uncertain_ms):self.flat(f,'EPISODE_TIMEOUT');return True
        return False
    def geometry(self,q,p):
        d=self.direction;entry=q.ask+SLIP if d==1 else q.bid-SLIP
        risk=d*(entry-(p.stop-d*SLIP));reward=d*((p.target-d*SLIP)-entry)
        cost=int((Decimal(entry)*self.cost/10000).to_integral_value(rounding=ROUND_CEILING))
        return p.lower<q.bid<=q.ask<p.upper and (p.stop<q.bid<=q.ask<p.target if d==1 else p.target<q.bid<=q.ask<p.stop) and risk>0 and reward>cost and (reward-cost)*(1 if p.sleeve.endswith('_B') else 2)>=risk+cost
    def size(self,q,p,bp):
        # R164 size gives a necessary stress/margin cap; explicit plan-stop test
        # can only shrink it. All resizing must satisfy the transaction grid.
        full=self.rules.capacity(self.cash,self.net,q,self.p,self.base,self.direction,self.reference)
        cap=full*bp//10000//self.rules.step*self.rules.step
        risk_cap=self.p.risk*bp//10000
        reduced=replace(self.p,risk=risk_cap)
        upper=self.rules.capacity(self.cash,self.net,q,reduced,self.base,self.direction,cap)
        d=self.direction
        for qty in range(upper,self.rules.minimum-1,-self.rules.step):
            target=d*qty
            if not self.rules.valid(target-self.net):continue
            trial,_=self.rules.transition(self.cash,physical(self.net),physical(target),q)
            spread=q.ask-q.bid
            stopq=Quote(q.at,p.stop,p.stop+spread) if d==1 else Quote(q.at,p.stop-spread,p.stop)
            if stopq.bid<=SLIP:continue
            eq=self.rules.liquid(trial,physical(target),q)
            stop_loss=max(0,self.base-self.rules.liquid(trial,physical(target),stopq))
            stress_loss=max(0,self.base-eq+qty*STRESS)
            loss=max(stop_loss,stress_loss)
            margin=(qty*q.ask+self.p.leverage-1)//self.p.leverage
            if loss<=risk_cap and margin+self.p.reserve+loss<=eq:return target
        return 0
    def fill_pending(self,f):
        if self.pending is None:return False
        source,decision_receipt,tier,factor,p=self.pending;self.pending=None;q=f.quote
        if f.receipt<=decision_receipt or q.at<=source:
            self.cancel_after=(source,decision_receipt);self.record(f,'LATER_QUOTE_VETO');return True
        if q.at>self.start+self.p.max_hold_ms:
            self.flat(f,'LATER_QUOTE_VETO');return True
        # source includes decision quote time; original signal validity retained below.
        if q.at>p.deadline or q.at>self.pending_expiry or not self.geometry(q,p):self.flat(f,'REQUOTE_VETO');return True
        bp=BPS[tier]*factor//10000
        target=self.size(q,p,bp)
        if self.net and not target:self.flat(f,'RESIZE_RISK_VETO');return True
        self.transact(q,target);self.tier=tier;self.factor=factor;self.pos=p if target else None
        self.record(f,'ALLOCATION' if target else 'SUBLOT_VIRTUAL');return False
    def propose(self,f):
        i=f.intent;q=f.quote
        if i is None:return
        if i.action=='INVALIDATE':
            # Invalidation is observed now. Defer closure to first subsequent quote.
            if self.tier:self.pending=None;self.cancel_after=(q.at,f.receipt);self.record(f,'INVALIDATION_OBSERVED')
            return
        if i.action=='EARLY_VIRTUAL':
            if not self.tier and i.tier==1 and i.direction in (-1,1) and i.observed-i.at<=M and type(i.grid_end) is int and i.grid_end<i.at:
                self.tier=1;self.direction=i.direction;self.grid=i.grid_end;self.start=q.at;self.base=self.cash
                self.reference=self.rules.capacity(self.cash,0,q,self.p,self.base,self.direction,self.cap);self.record(f,'EARLY_VIRTUAL')
            return
        if i.action!='ADVANCE':return
        if not self.tier:return
        if (i.direction,i.grid_end,i.tier)!=(self.direction,self.grid,self.tier+1):
            self.cancel_after=(q.at,f.receipt);self.record(f,'EPISODE_MISMATCH');return
        d=f.decision;r=review(i,d,f.recovery,retest=f.retest,strict_retest=self.strict)
        try:
            require(r['effective_ceiling_bp']>0 and (d['epoch'],d['sequence'],d['receipt_ms'],d['quote_ms'],d['bid'],d['ask'])==(f.epoch,f.sequence,f.receipt,q.at,q.bid,q.ask),'SOURCE_BINDING')
            done=d['decision_ms'];require(type(done) is int and f.receipt<=done<=f.receipt+2000,'DECISION_CLOCK')
            require(type(f.bands) is tuple and len(f.bands)==2 and all(type(v) is int and v>0 for v in f.bands),'BAND_EVIDENCE')
            lo,hi=f.bands;old=self.pos;plan=d['plan'];h=plan['horizon_minutes'];require(type(h) is int and 1<=h<=120,'HORIZON')
            p=Position(plan['stop'],plan['target'],lo,hi,q.at+h*M,plan['sleeve'])
            require(p.stop%TICK==p.target%TICK==0 and self.geometry(q,p),'GEOMETRY')
            if old:
                require(old.sleeve==p.sleeve,'SLEEVE_CHANGE')
                direction=self.direction
                p=Position(max(old.stop,p.stop) if direction==1 else min(old.stop,p.stop),min(old.target,p.target) if direction==1 else max(old.target,p.target),max(old.lower,p.lower),min(old.upper,p.upper),min(old.deadline,p.deadline),old.sleeve)
                require(self.geometry(q,p),'EXISTING_PROTECTION')
            factor=min(self.factor,plan['factor_bp']);self.pending=(q.at,done,i.tier,factor,p);self.pending_expiry=i.at+M
            self.record(f,'ADVANCE_PENDING')
        except (ValueError,TypeError,KeyError,AttributeError):
            self.pending=None;self.cancel_after=(q.at,f.receipt);self.record(f,'ADVANCE_VETO')
    def push(self,f):
        self.validate(f)
        closed=self.protection(f)
        if not closed and self.cancel_after is not None:
            at,receipt=self.cancel_after
            if f.quote.at>at and f.receipt>receipt:self.flat(f,'INVALIDATED')
            closed=True
        # A contradictory new observation cancels a pending increase before it can fill.
        if not closed and f.intent is not None and f.intent.action=='INVALIDATE' and self.pending is not None:
            self.pending=None;self.cancel_after=(f.quote.at,f.receipt);self.record(f,'PENDING_INVALIDATED');closed=True
        if not closed:closed=self.fill_pending(f)
        if not closed:self.propose(f)
        eq=self.equity(f.quote);self.peak=max(self.peak,eq);self.dd=max(self.dd,self.peak-eq)
        return dict(tier=self.tier,net=self.net,factor=self.factor,position=self.pos,pending=self.pending is not None,equity=eq)
    def result(self):
        return dict(kind='R170_OFFLINE_CONTRACT1',symbol=self.symbol,tier=self.tier,net=self.net,unresolved=bool(self.net),pending=self.pending is not None,cancellation_pending=self.cancel_after is not None,episode_open=bool(self.tier),pnl=None if self.net or self.pending or self.cancel_after is not None else self.cash-self.p.initial,turnover=self.turnover,fees=self.fees,max_drawdown=self.dd,counts=dict(self.count),ledger_sha256=self.ledger.hexdigest(),data_qualified=False,forecast_qualified=False,execution_enabled=False,admission='HOLD')
