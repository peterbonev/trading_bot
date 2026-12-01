"""Offline R146/R147/R169 -> R170 handoff; no order transport."""
from collections import Counter, deque
from dataclasses import replace
from itertools import groupby
from r151.admission import Evidence, decide
from r147.events import Technical, Quote as EventQuote
from r147.protection import bands, tighten, alert, Position as Guard
from r97d.execution import Candidate
from r169.tiers import Observer, Intent, M
from r170.contract import Frame, Quote, require, STRESS, SLIP, TICK
import hashlib
import json

H=60*M

def decision(scheduler, q, receipt, clock, intent, candidates, inputs, rows, cost):
    """No externally supplied plan or band limits. Exact same-event nomination."""
    q.validate()
    completed=clock()
    out=dict(epoch=q.epoch,symbol=q.symbol,sequence=q.sequence,quote_ms=q.at,
             bid=q.bid,ask=q.ask,receipt_ms=receipt,decision_ms=completed if type(completed) is int else None,
             signal_ms=intent.at,reason='NOMINATION_VETO',plan=None,execution_enabled=False)
    if type(completed) is not int or not receipt<=completed<=receipt+2000:
        return dict(out,reason='RECEIPT_VETO'),None
    match=[(e,s,f,t) for e,s,f,t,seen in candidates
           if e.at==intent.at and e.direction==intent.direction and seen==q.at]
    if len(match)!=1 or intent.observed!=q.at:return out,None
    e,s,f,t=match[0]
    try:
        require(all(r['epoch']==q.epoch and r['symbol']==q.symbol and r['quality']=='FULL_OPEN' and r['mid2_scale']==200000000 for r in rows),'BAND_IDENTITY')
        bb=bands(rows,e.at)
    except (ValueError,TypeError,KeyError,AttributeError):
        return dict(out,reason='BAND_EVIDENCE_VETO'),None
    plan,why=decide(scheduler,q.epoch,q.symbol,Candidate(e,s,f),t,inputs,q,completed,1000,cost)
    finished=clock()
    if type(finished) is not int or not completed<=finished<=receipt+2000:
        return dict(out,decision_ms=finished if type(finished) is int else None,reason='RECEIPT_VETO'),None
    return dict(out,decision_ms=finished,reason=why,plan=plan),bb if plan is not None else None


def trail(sim,q,context,opened,receipt):
    """Call original R147 trailing only after existing-quote protection."""
    if not sim.net or sim.pos is None or opened is None or context is None:return False
    p=sim.pos
    g=Guard(q.epoch,q.symbol,sim.net,opened,p.deadline,p.stop,p.target,p.lower,p.upper,p.sleeve,1)
    if opened>=p.deadline:return False
    new=tighten(g,context,q.at,1000)
    if new.stop==p.stop:return False
    sim.pos=replace(p,stop=new.stop)
    sim.record(Frame(q.epoch,q.sequence,q.symbol,Quote(q.at,q.bid,q.ask),receipt),'R147_TRAIL')
    return True


class Bridge:
    """Single epoch/symbol; strict original R147 warmup, no closure carry.
    Caller supplies separate monotonic receipt/decision clocks and scheduler.
    All source and model provenance remains unqualified.
    """
    def __init__(self,sim,scheduler):
        self.sim=sim;self.scheduler=scheduler;self.count=Counter();self.opened=None
        self.last_seq=0;self.last_at=-1;self.last_receipt=-1;self.epoch=None
        self.trace=hashlib.sha256()
        self.reset_evidence(None)

    def reset_evidence(self,epoch):
        self.tech=Technical();self.evidence=Evidence();self.observer=Observer(self.sim.symbol)
        self.hours=deque(maxlen=20)
        try:
            self.scheduler.reset(epoch);self.scheduler_ok=True
        except Exception:
            self.scheduler_ok=False;self.count['SCHEDULER_RESET_FAILURE']+=1

    def push(self,q,receipt,clock,rows=(),*,market_open=True,allow_episode=True):
        q.validate()
        require(type(receipt) is int and receipt>=0 and receipt>=self.last_receipt and
                type(market_open) is bool and type(allow_episode) is bool and q.symbol==self.sim.symbol and
                q.sequence>self.last_seq and q.at>=self.last_at and
                STRESS+SLIP<q.bid and q.bid%TICK==q.ask%TICK==0 and
                (self.epoch is None or self.epoch==q.epoch),'QUOTE_ORDER')
        # Bind every candle to this observed quote before any state mutation.
        rows=[dict(r) for r in rows]
        for r in rows:
            require(r['observed_at_ms']==q.at and r['end_ms']<=q.at and
                    r.get('epoch',q.epoch)==q.epoch and r.get('symbol',q.symbol)==q.symbol and
                    r['quality'] in ('FULL_OPEN','CLOSED','MIXED_CLOSED','INVALID'),'BATCH_BINDING')
            r.update(epoch=q.epoch,symbol=q.symbol)
        # Match simulator frame invariants before any early protection mutation.
        require(q.sequence>self.sim.seq and q.at>=self.sim.at and receipt>=self.sim.receipt and
                (self.sim.epoch is None or self.sim.epoch==q.epoch),'SIMULATOR_ORDER')
        require(allow_episode or not self.sim.tier,'WARMUP_EXPOSURE')
        base=Frame(q.epoch,q.sequence,q.symbol,Quote(q.at,q.bid,q.ask),receipt)
        guard_reason=None
        if self.sim.net and self.opened is not None:
            p=self.sim.pos
            g=Guard(q.epoch,q.symbol,self.sim.net,self.opened,p.deadline,p.stop,p.target,p.lower,p.upper,p.sleeve,1)
            # These are simulated exposure/session assertions, not broker state.
            guard_reason=alert(g,q,observed_amount=self.sim.net,trade_generation=1,trade_online=True,feed_online=True,receipt_age_ms=0,max_age_ms=0)['reason']
            self.count['R147_'+guard_reason]+=1
        # Original R170 protection is evaluated before technical/forecast work.
        # If it closes the episode, the later push MUST NOT enter on this quote.
        closed=self.sim.protection(base)
        if guard_reason in ('STOP_BREACHED','TIME','LOWER_BAND','UPPER_BAND','TARGET_REACHED'):
            require(closed,'PROTECTION_PARITY')
        self.epoch=q.epoch;self.last_seq=q.sequence;self.last_at=q.at;self.last_receipt=receipt
        intent=None;d=None;bb=None;ctx=None;rec=None
        if not market_open or any(r['quality']!='FULL_OPEN' for r in rows):
            self.reset_evidence(q.epoch)
            self.count['evidence_reset']+=1
            if self.sim.tier:
                intent=Intent(q.symbol,q.at,q.at,self.sim.grid,self.sim.direction,0,'INVALIDATE','MARKET_OR_CANDLE_GAP')
        else:
            try:
                actionable=[];candidates=[]
                for at,group in groupby(rows,key=lambda r:r['end_ms']):
                    batch=list(group)
                    self.tech.push(batch);self.evidence.push(batch)
                    candidates.extend(self.tech.candidates)
                    for r in batch:
                        if r['frame']=='H1':self.hours.append(r)
                    require(self.scheduler_ok,'SCHEDULER_HELD')
                    self.scheduler.push(q.epoch,q.symbol,batch)
                    actionable.extend(i for _,i in self.observer.push(batch) if i.action!='NONE')
                if len(actionable)==1:intent=actionable[0]
                elif actionable:
                    intent=Intent(q.symbol,q.at,q.at,self.sim.grid,self.sim.direction,0,'INVALIDATE','AMBIGUOUS_BATCH')
                if not allow_episode:
                    self.observer.episode.reset();intent=None
                if intent is not None and intent.action=='ADVANCE':
                    match=[f for e,s,f,t,seen in candidates if e.at==intent.at and e.direction==intent.direction and seen==q.at]
                    inputs=self.evidence.inputs(intent.at,match[0]) if len(match)==1 else None
                    d,bb=decision(self.scheduler,q,receipt,clock,intent,candidates,inputs,list(self.hours),self.sim.cost)
                    rec=self.evidence.recovery
                    self.count[d['reason']]+=1
                if any(r['frame']=='H1' and r['end_ms']<=q.at for r in rows):
                    latest=self.tech.features['H1']
                    if latest:
                        at,f=next(iter(latest.items()));inp=self.evidence.inputs(at,f)
                        if inp:ctx=inp['context']
            except Exception:
                self.count['ANALYTICS_VETO']+=1
                d=bb=ctx=rec=None
                intent=Intent(q.symbol,q.at,q.at,self.sim.grid,self.sim.direction,0,'INVALIDATE','ANALYTICS_FAILURE') if self.sim.tier else None
                self.reset_evidence(q.epoch)
        if closed:
            self.observer.episode.reset();intent=d=bb=rec=ctx=None
        old_net=self.sim.net;old_pos=self.sim.pos
        # Always monitor quotes, including no-candle quotes and vetoed entries.
        result=self.sim.push(Frame(q.epoch,q.sequence,q.symbol,Quote(q.at,q.bid,q.ask),receipt,intent,d,rec,None,bb))
        if not self.sim.net:self.opened=None
        elif not old_net:self.opened=q.at
        elif old_pos is not None and self.sim.pos is not None:
            if trail(self.sim,q,ctx,self.opened,receipt):
                self.count['trailing_updates']+=1
                result=dict(result,position=self.sim.pos)
        self.count['quotes']+=1
        self.trace.update((json.dumps(dict(epoch=q.epoch,sequence=q.sequence,market_ms=q.at,receipt_ms=receipt,decision=d,guard_reason=guard_reason,protection_closed=closed,net=self.sim.net,stop=self.sim.pos.stop if self.sim.pos else None),sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode())
        return result

    def result(self):
        return dict(kind='R171_OFFLINE1',counts=dict(self.count),trace_sha256=self.trace.hexdigest(),simulator=self.sim.result(),
                    data_qualified=False,forecast_qualified=False,execution_enabled=False,admission='HOLD')


def scan(records,symbol,start,evaluate,end,calendar,bridge,clock):
    """R168 callback plus every quote, with explicit receipt clock per row.
    Input tuples (market_ms,bid,ask,receipt_ms); clock is decision-time source.
    Warmup feeds evidence but does not permit virtual episodes or allocations.
    """
    from r168.continuity import scan as continuity
    pending=[]
    def on_batch(batch,q,opened):
        pending.extend(batch)
    def feed():
        for seq,(t,b,a,receipt) in enumerate(records,1):
            yield t,b,a
            q=EventQuote(1,seq,symbol[:3]+'/'+symbol[3:],t,b,a)
            # Bridge's observer must not create pre-evaluation episodes. It
            # still warms all technical structures and forecast history.
            bridge.push(q,receipt,clock,pending,market_open=calendar.state(t)=='OPEN',allow_episode=t>=evaluate)
            pending.clear()
    replay=continuity(feed(),symbol,start,evaluate,end,calendar,on_batch=on_batch)
    return dict(replay=replay,integration=bridge.result(),execution_enabled=False,admission='HOLD')
