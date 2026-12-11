"""Offline observer-to-account bridge; receipt clock and market clock are separate."""
from copy import deepcopy
from dataclasses import dataclass
from decimal import Decimal, ROUND_CEILING
from r155.handoff import digest, integer, require
from r159.replay import Quote, replay, S, SLIP, TICK, SYMBOLS

@dataclass(frozen=True)
class Frame:
    epoch:int
    sequence:int
    quote:Quote
    receipt:int
    decisions:tuple=()
    hourly:tuple=()
    context:object=None

class Adapter:
    def __init__(self,*,bands,tighten,position_type,cost_bps=5):
        self.bands=bands;self.tighten=tighten;self.position_type=position_type
        self.cost_bps=integer(cost_bps,0,100)
        self.pending={};self.vetoes=[];self.links=[];self.current=None
        self.epoch=None;self.seq=0;self.receipt=-1;self.at=-1
    def reject(self,q,why):self.vetoes.append(dict(symbol=q.symbol,at=q.at,reason=why))
    def nominate(self,f):
        q=f.quote;plans=[]
        for d in f.decisions:
            require(d['execution_enabled'] is False and (d['epoch'],d['sequence'],d['symbol'],d['quote_ms'],d['bid'],d['ask'],d['receipt_ms'])==(f.epoch,f.sequence,q.symbol,q.at,q.bid,q.ask,f.receipt),'DECISION_BINDING')
            decision=integer(d['decision_ms']);require(f.receipt<=decision<=f.receipt+2000,'DECISION_RECEIPT')
            if d['reason']!='SHADOW_PLAN':
                require(d['plan'] is None,'VETO_PLAN');continue
            p=d['plan'];signal=integer(d['signal_ms'])
            require(p['execution_enabled'] is False and p['signal_ms']==signal and p['quote_ms']==q.at and signal<=q.at<=signal+60000,'SOURCE_PLAN_BINDING')
            require(p['sleeve'] in ('LONG_A','LONG_B','SHORT_A','SHORT_B') and p['factor_bp'] in (5000,10000),'SOURCE_PLAN')
            try:
                require(all(r['epoch']==f.epoch and r['symbol']==q.symbol for r in f.hourly),'BAND_IDENTITY')
                lo,hi=self.bands(f.hourly,signal)
            except (ValueError,TypeError,KeyError):self.reject(q,'BAND_EVIDENCE');continue
            plans.append((deepcopy(d),lo,hi))
        if len(plans)>1:self.reject(q,'MULTIPLE_NOMINATIONS');return
        if plans:self.pending[q.symbol]=plans[0]
    def entry(self,f):
        q=f.quote;prior=self.pending.pop(q.symbol,None)
        if prior is None:return None
        d,lo,hi=prior;p=deepcopy(d['plan']);side=1 if p['sleeve'].startswith('LONG') else -1
        if not (f.receipt>d['decision_ms'] and q.at>d['quote_ms'] and q.at<=p['signal_ms']+60000):self.reject(q,'ENTRY_EXPIRED_OR_NOT_AVAILABLE');return None
        entry=q.ask+SLIP if side==1 else q.bid-SLIP
        stop=integer(p['stop'],1);target=integer(p['target'],1)
        stressed=stop-SLIP if side==1 else stop+SLIP
        target_exit=target-SLIP if side==1 else target+SLIP
        risk=side*(entry-stressed);reward=side*(target_exit-entry)
        # Same R146 bps conservative geometry, now using stressed execution prices.
        cost=int((Decimal(entry)*self.cost_bps/10000).to_integral_value(rounding=ROUND_CEILING))
        if not (lo<q.bid<=q.ask<hi and (stop<q.bid and target>q.ask if side==1 else stop>q.ask and target<q.bid)
                and risk>0 and reward>cost and (reward-cost)*(1 if p['sleeve'].endswith('_B') else 2)>=risk+cost):
            self.reject(q,'REQUOTE_GEOMETRY');return None
        # This field is the previous observed market stamp, NOT a monotonic timestamp.
        # Availability is separately proved by receipt comparison above.
        p.update(symbol=q.symbol,quote_ms=q.at,decision_available_ms=d['quote_ms'],lower=lo,upper=hi)
        self.links.append(dict(source_sha256=digest(d),source_sequence=d['sequence'],source_quote_ms=d['quote_ms'],decision_receipt_ms=d['decision_ms'],fill_quote_ms=q.at,fill_receipt_ms=f.receipt,projected_plan_sha256=digest(p)))
        return p
    def events(self,frames):
        for f in frames:
            q=f.quote;q.validate();ep=integer(f.epoch,1);seq=integer(f.sequence,1);receipt=integer(f.receipt)
            if self.epoch is None:self.epoch=ep
            require(ep==self.epoch and seq>self.seq and receipt>=self.receipt and q.at>self.at,'TRACE_ORDER_OR_EPOCH')
            self.seq=seq;self.receipt=receipt;self.at=q.at;self.current=f
            p=self.entry(f)
            self.nominate(f)
            yield q,p
        for symbol in sorted(self.pending):self.vetoes.append(dict(symbol=symbol,at=self.at,reason='NO_LATER_QUOTE'))
        self.pending.clear()
    def trail(self,p,q):
        f=self.current;c=f.context
        if c is None or not p.sleeve.endswith('_B'):return None
        require(f.quote==q,'TRAIL_QUOTE')
        # Context must be a completed H1 observation newly emitted at this quote.
        rows=[r for r in f.hourly if r['end_ms']==c.at and r['observed_at_ms']==q.at and r['epoch']==f.epoch and r['symbol']==q.symbol and r['full_window'] and r['all_minutes_mid_observed'] and r['mid2'] is not None]
        if len(rows)!=1 or c.at%3600000 or not p.opened<c.at<=q.at:return None
        old=self.position_type(f.epoch,q.symbol,p.side*p.quantity,p.opened,p.deadline,p.stop,p.target,p.lower,p.upper,p.sleeve,1)
        new=self.tighten(old,c,q.at,TICK)
        raw=q.bid if p.side==1 else q.ask
        if new.stop!=p.stop and p.side*(raw-new.stop)>0:return new.stop
        return None

def observer_frames(consumer,lines):
    """Use existing R154 consumer; fail closed on restrictions or incomplete trace.

    This generator is for bounded offline traces only, not a live event handler.
    Caller owns worker lifecycle. Never turn observations into real orders.
    """
    from r97d.execution import Context
    for line in lines:
        if line.startswith(b'AI '):
            fields=line.split();require(len(fields)==6 and fields[4]==b'1','RESTRICTED_TRACE')
        before=(consumer.review_failures,consumer.admission_failures,consumer.forecast_failures)
        consumer.push(line)
        require(before==(consumer.review_failures,consumer.admission_failures,consumer.forecast_failures),'OBSERVER_FAILURE')
        if not line.startswith(b'W '):continue
        q=consumer.quotes[-1];d=tuple(x for x in consumer.shadow_decisions if (x['epoch'],x['sequence'],x['symbol'])==(q.epoch,q.sequence,q.symbol))
        hourly=tuple(deepcopy(r) for r in consumer.o.hourly[q.symbol]);ctx=None
        if hourly:
            r=hourly[-1];at=r['end_ms'];feature=consumer.o.tech[q.symbol].features['H1'].get(at)
            if r['observed_at_ms']==q.at and feature is not None:
                piv=consumer.o.pivots[q.symbol]
                ctx=Context(at,(),piv.low,piv.high,feature.atr,feature.bb_sd,feature.close)
        yield Frame(q.epoch,q.sequence,Quote(q.at,q.symbol,q.bid,q.ask),consumer.last_receipt,deepcopy(d),hourly,ctx)
    require(consumer.eof() and all(reason=='CONTROLLED' for _,_,reason in consumer.ends),'TRACE_INCOMPLETE')

def run(frames,*,binary,bands,tighten,position_type,cost_bps=5,**kwargs):
    adapter=Adapter(bands=bands,tighten=tighten,position_type=position_type,cost_bps=cost_bps)
    out=replay(adapter.events(frames),binary=binary,trail=adapter.trail,**kwargs)
    out.update(kind='R160_CAUSAL_ADAPTER1',adapter_vetoes=adapter.vetoes,entry_links=adapter.links)
    return out

def run_observer(consumer,lines,*,binary,cost_bps=5,**kwargs):
    from r147.protection import bands,tighten,Position
    return run(observer_frames(consumer,lines),binary=binary,bands=bands,tighten=tighten,position_type=Position,cost_bps=cost_bps,**kwargs)
