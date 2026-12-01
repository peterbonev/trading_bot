"""R162 offline exposure-policy comparison. Synthetic evidence only."""
from dataclasses import dataclass
from collections import Counter
from r161.hedge import Policy, Quote, S, UNIT, FEE, SLIP, STRESS, transition, liquid, risk, ceiling, require

ARMS=('A','B','C','D')

@dataclass(frozen=True)
class Event:
    q: Quote
    forecast: int = 0  # +1/-1 directional agreement, 0 unavailable; scripted proxy only
    forecast_at: int = -1


def physical(net):
    return max(0,net),max(0,-net)


def simulate(events,arm,*,policy=Policy()):
    """A waits for technical confirmation (single lot); B adaptive virtual 2:1;
    C B with independent forecast veto; D B except flatten on opposite confirmation.
    A is a confirmation-only proxy, not a replay of R146.
    All arms use R161 fixed-point stress gate, exits and costs.
    """
    require(arm in ARMS,'ARM')
    require(all(type(v) is int and v>0 for v in vars(policy).values()) and policy.leverage<=100,'POLICY')
    p=policy;cash=p.initial;net=0;state='FLAT';start=None;base=None;last=-1;peak=cash;dd=0;turn=0;max_margin=0
    rows=[];exits=[];vetoes=[]
    for ev in events:
        q=ev.q
        require(type(q.at) is int and q.at>last and type(q.bid) is int and type(q.ask) is int and STRESS+SLIP<q.bid<=q.ask and q.bid%1000==q.ask%1000==0,'QUOTE')
        require(q.action in ('NONE','EARLY_LONG','EARLY_SHORT','CONFIRM_LONG','CONFIRM_SHORT','EXIT','INVALIDATE'),'ACTION')
        if q.action!='NONE':require(type(q.available) is int and 0<=q.available<q.at,'AVAILABILITY')
        require(type(ev.forecast) is int and ev.forecast in (-1,0,1) and type(ev.forecast_at) is int,'FORECAST')
        if ev.forecast:require(0<=ev.forecast_at<q.at,'FORECAST_AVAILABILITY')
        last=q.at;target=None;reason=None;nextstate=state
        confirm=q.action.startswith('CONFIRM_');early=q.action.startswith('EARLY_')
        direction=1 if q.action.endswith('LONG') else -1
        if net:
            eq=liquid(cash,physical(net),q)
            if base-eq>=p.risk:target=0;reason='BASKET_STOP'
            elif q.at-start>=p.max_hold_ms:target=0;reason='HOLD_TIMEOUT'
            elif state=='UNCERTAIN' and q.at-start>=p.max_uncertain_ms:target=0;reason='HEDGE_TIMEOUT'
            elif q.action in ('EXIT','INVALIDATE'):target=0;reason=q.action
            elif state=='CONFIRMED' and confirm and direction*net<0:target=0;reason='CONTRADICTION'
            elif state=='UNCERTAIN' and confirm:
                if arm=='C' and (ev.forecast!=direction or q.at-ev.forecast_at>300000):
                    target=0;reason='FORECAST_VETO';vetoes.append(reason)
                elif arm=='D' and direction*net<0:target=0;reason='OPPOSITE_FLAT'
                else:
                    target=direction*UNIT*(2 if direction*net>0 else 1);reason='CONFIRM';nextstate='CONFIRMED'
        elif state=='FLAT':
            if arm=='A' and confirm:target=direction*UNIT;reason='OPEN_CONFIRMED';nextstate='CONFIRMED'
            elif arm!='A' and early:target=direction*UNIT;reason='OPEN_EARLY';nextstate='UNCERTAIN'
        if target is not None:
            trial,vol=transition(cash,physical(net),physical(target),q)
            if target:
                rr=risk(trial,physical(target),q,p,cash if not net else base)
                if q.ask-q.bid>p.spread_cap or not rr['ok']:
                    vetoes.append('RISK_OR_SPREAD')
                    if not net:target=None
                    else:
                        target=0;trial,vol=transition(cash,physical(net),(0,0),q);reason='CONFIRM_VETO_FLAT'
            if target is not None:
                if not net:base=cash;start=q.at
                cash=trial;turn+=vol;net=target
                if not net:exits.append(dict(at=q.at,reason=reason,pnl=cash-base));state='FLAT';start=base=None
                else:state=nextstate
        eq=liquid(cash,physical(net),q);margin=ceiling(abs(net)*q.ask,p.leverage)
        peak=max(peak,eq);dd=max(dd,peak-eq);max_margin=max(max_margin,margin)
        rows.append(dict(at=q.at,net=net,state=state,equity=eq,margin=margin,transition=reason if target is not None else None))
    return dict(arm=arm,pnl=None if net else cash-p.initial,unresolved=bool(net),max_drawdown=dd,max_margin=max_margin,turnover=turn,fees=turn//UNIT*FEE,rows=rows,exits=exits,vetoes=vetoes,data_qualified=False,forecast_qualified=False,execution_enabled=False)


def scripted():
    from r161.hedge import scenarios
    out={}
    for name,qs in scenarios().items():
        ev=[Event(q,1 if q.action=='CONFIRM_LONG' else -1 if q.action=='CONFIRM_SHORT' else 0,q.at-1 if q.action.startswith('CONFIRM_') else -1) for q in qs]
        out[name]=(ev,Policy(initial=50*S) if name=='tight_margin' else Policy())
    # Deliberately opposing / missing / stale model signals on otherwise identical path.
    from dataclasses import replace
    ev,p=out['bull_continuation']
    out['forecast_wrong'] = ([ev[0],replace(ev[1],forecast=-1),ev[2]],p)
    out['forecast_missing'] = ([ev[0],replace(ev[1],forecast=0,forecast_at=-1),ev[2]],p)
    return out


def random_paths(n=600,seed=162):
    """Seeded stress suite; model proxy and confirmation use past observed moves only.
    Scenario distributions are invented, not fitted to market data.
    Each path starts flat with independent $100; no compounded performance claim.
    """
    import random
    rng=random.Random(seed)
    for i in range(n):
        bias=rng.choice((-1,1));regime=rng.choice((-1,0,1));mid=110000000
        events=[];mids=[]
        for k in range(12):
            if k:mid+=1000*(rng.randrange(-30,31)+regime*7)
            t=(k+1)*60000;spread=2000*rng.randint(1,5)
            action='NONE';f=0;fa=-1
            if k==0:action='EARLY_LONG' if bias==1 else 'EARLY_SHORT'
            if k in (4,8):
                delta=mids[-1]-mids[-3]
                if abs(delta)>=5000:
                    direction=1 if delta>0 else -1
                    action='CONFIRM_LONG' if direction==1 else 'CONFIRM_SHORT'
                    # Proxy forecast based on a shorter *past* observation; independent dropout.
                    fd=mids[-1]-mids[-2]
                    if fd and rng.random()>=.2:f=1 if fd>0 else -1;fa=t-1
            if k==11:action='EXIT'
            events.append(Event(Quote(t,mid-spread//2,mid+spread//2,action,t-1 if action!='NONE' else -1),f,fa));mids.append(mid)
        yield events


def benchmark():
    cases={name:{a:simulate(ev,a,policy=p) for a in ARMS} for name,(ev,p) in scripted().items()}
    # Complete randomized cases only, count unresolved separately.
    results={a:[] for a in ARMS}
    for ev in random_paths():
        for a in ARMS:results[a].append(simulate(ev,a))
    stats={}
    for a,rr in results.items():
        settled=[r for r in rr if r['pnl'] is not None];pnl=[r['pnl'] for r in settled]
        stats[a]=dict(paths=len(rr),unresolved=len(rr)-len(settled),traded=sum(bool(r['turnover']) for r in rr),wins=sum(x>0 for x in pnl),losses=sum(x<0 for x in pnl),zero=sum(x==0 for x in pnl),total_pnl=sum(pnl),worst_pnl=min(pnl),max_drawdown=max(r['max_drawdown'] for r in rr),fees=sum(r['fees'] for r in rr),turnover=sum(r['turnover'] for r in rr),vetoes=dict(Counter(v for r in rr for v in r['vetoes'])))
    return dict(kind='R162_SYNTHETIC_COMPARISON1',seed=162,scripted={k:{a:{z:r[z] for z in ('pnl','unresolved','vetoes','exits')} for a,r in v.items()} for k,v in cases.items()},randomized=stats,data_qualified=False,forecast_qualified=False,execution_enabled=False)

if __name__=='__main__':
    import json
    print(json.dumps(benchmark(),indent=2,sort_keys=True))
