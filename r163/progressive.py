"""R163 offline progressive net allocation. No market data or order transport."""
from dataclasses import dataclass, replace
from collections import Counter
from r161.hedge import Policy, Quote, S, UNIT, FEE, SLIP, STRESS, transition, liquid, risk, ceiling, require
from r162.compare import physical

BPS=(0,2500,5000,10000)

@dataclass(frozen=True)
class Signal:
    tier:int
    direction:int
    available:int
    h4:int
    h1:int
    m15:int
    macd:int
    rsi:int
    momentum:int
    band_ok:bool
    m1:int=0
    m5:int=0
    forecast_at:int=-1

@dataclass(frozen=True)
class Event:
    quote:Quote
    signal:Signal|None=None


def validate(s,q):
    require(type(s.tier) is int and s.tier in (1,2,3) and type(s.direction) is int and s.direction in (-1,1),'SIGNAL')
    require(type(s.available) is int and 0<=s.available<q.at,'SIGNAL_CLOCK')
    require(all(type(v) is int and v in (-1,0,1) for v in (s.h4,s.h1,s.m15,s.macd,s.rsi,s.momentum,s.m1,s.m5)) and type(s.band_ok) is bool,'EVIDENCE')
    require(type(s.forecast_at) is int and (not (s.m1 or s.m5) or 0<=s.forecast_at<q.at),'FORECAST_CLOCK')


def aligned(s):
    return s.band_ok and all(v==s.direction for v in (s.h4,s.h1,s.m15,s.macd,s.rsi,s.momentum))


def capacity(cash,net,q,p,base,direction,cap):
    """Exhaustive lot grid, same R161 modeled stress and margin; bounded to 5 lots."""
    if q.ask-q.bid>p.spread_cap:return 0
    for qty in range(cap//UNIT*UNIT,0,-UNIT):
        trial,_=transition(cash,physical(net),physical(direction*qty),q)
        if risk(trial,physical(direction*qty),q,p,base)['ok']:return qty
    return 0


def allocate(cash,net,q,p,base,direction,reference,tier):
    full=capacity(cash,net,q,p,base,direction,reference)
    cap=full*BPS[tier]//10000//UNIT*UNIT
    reduced=replace(p,risk=p.risk*BPS[tier]//10000)
    return capacity(cash,net,q,reduced,base,direction,cap)


def replay(events,*,policy=Policy(),forecast_gate=False,max_units=5000,rules=None):
    p=policy
    tx=transition if rules is None else rules.transition
    mark=liquid if rules is None else rules.liquid
    size=capacity if rules is None else rules.capacity
    allocation=allocate if rules is None else rules.allocate
    minimum=UNIT if rules is None else rules.minimum
    step=UNIT if rules is None else rules.step
    require(type(forecast_gate) is bool and type(max_units) is int and minimum<=max_units<=5000 and max_units%step==0,'CONFIG')
    require(all(type(v) is int and v>0 for v in vars(p).values()) and p.leverage<=100,'POLICY')
    cash=p.initial;net=0;tier=0;direction=0;reference=0;start=None;base=None;last=-1;peak=cash;dd=0;turn=0;fees=0
    rows=[];exits=[];vetoes=[];max_margin=0
    for ev in events:
        q=ev.quote;s=ev.signal
        require(type(q.at) is int and q.at>last and type(q.bid) is int and type(q.ask) is int and STRESS+SLIP<q.bid<=q.ask and q.bid%1000==q.ask%1000==0,'QUOTE')
        require(q.action in ('NONE','EXIT','INVALIDATE'),'QUOTE_ACTION')
        if q.action!='NONE':require(type(q.available) is int and 0<=q.available<q.at and s is None,'EXIT_CLOCK')
        if s is not None:validate(s,q)
        last=q.at;why=None;target=None;end=False
        if tier:
            equity=mark(cash,physical(net),q)
            if net and base-equity>=p.risk*BPS[tier]//10000:why='TIER_STOP';end=True
            elif net and equity-ceiling(abs(net)*q.ask,p.leverage)<p.reserve:why='MARGIN_RESERVE';end=True
            elif q.at-start>=p.max_hold_ms:why='HOLD_TIMEOUT';end=True
            elif tier<2 and q.at-start>=p.max_uncertain_ms:why='EARLY_TIMEOUT';end=True
            elif q.action!='NONE':why=q.action;end=True
            elif s is not None and s.tier>=2 and s.direction!=direction:why='OPPOSITE_FLAT';end=True
        if not end and s is not None:
            if tier==0 and s.tier==1:
                if not aligned(s):vetoes.append('TECHNICAL_VETO')
                else:
                    direction=s.direction;start=q.at;base=cash;tier=1
                    reference=size(cash,0,q,p,base,direction,max_units)
                    target=direction*allocation(cash,net,q,p,base,direction,reference,tier);why='TIER1'
                    if not target:vetoes.append('SUBLOT_OR_RISK')
            elif tier and s.direction==direction and s.tier==tier+1:
                if not aligned(s):why='TECHNICAL_VETO';vetoes.append(why);end=True
                elif forecast_gate and (s.m1!=direction or s.m5!=direction or q.at-s.forecast_at>300000):why='FORECAST_VETO';vetoes.append(why);end=True
                else:
                    tier=s.tier;target=direction*allocation(cash,net,q,p,base,direction,reference,tier);why='TIER'+str(tier)
                    if not target:vetoes.append('SUBLOT_OR_RISK')
            elif not tier or s.tier>tier+1:vetoes.append('TIER_SEQUENCE')
        if end:target=0
        if target is not None:
            cash,volume=tx(cash,physical(net),physical(target),q);turn+=volume
            fees+=volume//UNIT*FEE if rules is None else rules.fee(volume)
            net=target
            if end:
                exits.append(dict(at=q.at,reason=why,pnl=cash-base));tier=direction=reference=0;start=base=None
        equity=mark(cash,physical(net),q);margin=ceiling(abs(net)*q.ask,p.leverage)
        peak=max(peak,equity);dd=max(dd,peak-equity);max_margin=max(max_margin,margin)
        rows.append(dict(at=q.at,tier=tier,net=net,reference=reference,equity=equity,reason=why,margin=margin))
    return dict(pnl=None if net else cash-p.initial,unresolved=bool(net),episode_open=bool(tier),rows=rows,exits=exits,vetoes=vetoes,turnover=turn,fees=fees,max_drawdown=dd,max_margin=max_margin,data_qualified=False,forecast_qualified=False,execution_enabled=False,admission='HOLD')


def adapt(events):
    """Translate R162 past-price proxy labels to fixture tiers, not actual Fibonacci.
    All technical flags are asserted aligned for allocation-only comparison.
    Longer forecast proxy uses three past intervals; no Timestral inference.
    """
    tier=0;bias=0;past=[]
    for ev in events:
        q=ev.q;s=None;action=q.action
        if action.startswith('EARLY_'):
            tier=1;bias=1 if action.endswith('LONG') else -1;d=bias
            s=Signal(1,d,q.available,d,d,d,d,d,d,True)
        elif action.startswith('CONFIRM_'):
            d=1 if action.endswith('LONG') else -1
            stage=min(3,tier+1) if d==bias else 2
            longer=past[-1]-past[-4] if len(past)>=4 else 0
            s=Signal(stage,d,q.available,d,d,d,d,d,d,True,ev.forecast,(longer>0)-(longer<0),ev.forecast_at if ev.forecast else q.available)
            if d==bias:tier=stage
            else:tier=0;bias=0
        yield Event(replace(q,action=action if action in ('EXIT','INVALIDATE') else 'NONE'),s)
        past.append((q.bid+q.ask)//2)


def benchmark():
    from r162.compare import random_paths,simulate,ARMS
    results={a:[] for a in (*ARMS,'P','F')}
    for events in random_paths():
        for a in ARMS:results[a].append(simulate(events,a))
        for a in ('P','F'):results[a].append(replay(adapt(events),forecast_gate=a=='F'))
    stats={}
    for a,rr in results.items():
        pnl=[r['pnl'] for r in rr if r['pnl'] is not None]
        stats[a]=dict(paths=len(rr),unresolved=len(rr)-len(pnl),traded=sum(bool(r['turnover']) for r in rr),wins=sum(x>0 for x in pnl),losses=sum(x<0 for x in pnl),zero=sum(x==0 for x in pnl),total_pnl=sum(pnl),worst_pnl=min(pnl),max_drawdown=max(r['max_drawdown'] for r in rr),fees=sum(r['fees'] for r in rr),vetoes=dict(Counter(v for r in rr for v in r['vetoes'])))
    return dict(kind='R163_SYNTHETIC_COMPARISON1',seed=162,stats=stats,data_qualified=False,forecast_qualified=False,execution_enabled=False)

if __name__=='__main__':
    import json
    print(json.dumps(benchmark(),indent=2,sort_keys=True))
