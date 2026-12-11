"""Matched offline hedge/netting benchmark. No broker or forecast interfaces."""
from dataclasses import dataclass

S=100_000_000
UNIT=1000
SLIP=5000
FEE=5_000_000  # USD .05 per 1000-unit transaction side
STRESS=100_000  # 10 pips

@dataclass(frozen=True)
class Quote:
    at:int
    bid:int
    ask:int
    action:str='NONE'
    available:int=-1

@dataclass(frozen=True)
class Policy:
    initial:int=100*S
    leverage:int=100
    reserve:int=20*S
    risk:int=2*S
    gross_cap:int=5000*S
    max_uncertain_ms:int=20*60_000
    max_hold_ms:int=120*60_000
    spread_cap:int=20_000


def require(ok,why):
    if not ok:raise ValueError(why)


def cashflow(cash,delta,quote):
    """Signed units of ONE side, exact USD scale. Charge each 1000-unit side."""
    price=quote.ask+SLIP if delta>0 else quote.bid-SLIP
    require(price>0 and delta%UNIT==0,'TRADE_GRID')
    return cash-delta*price-abs(delta)//UNIT*FEE


def transition(cash,old,new,q):
    l0,s0=old;l1,s1=new
    for delta in (l1-l0,s0-s1):
        if delta:cash=cashflow(cash,delta,q)
    return cash,abs(l1-l0)+abs(s1-s0)


def physical(legs,mode):
    if mode=='hedge':return legs
    n=legs[0]-legs[1]
    return max(0,n),max(0,-n)


def liquid(cash,legs,q):return transition(cash,legs,(0,0),q)[0]


def ceiling(a,b):return (a+b-1)//b


def risk(cash,legs,q,p,base):
    gross=sum(legs)*q.ask
    margin=ceiling(gross,p.leverage)
    mark=liquid(cash,legs,q)
    # Stress both directions; preserves quoted spread, includes exit costs.
    shifted=[Quote(q.at,q.bid+d*STRESS,q.ask+d*STRESS) for d in (-1,1)]
    worst=min(liquid(cash,legs,x) for x in shifted)
    loss=max(0,base-worst)
    return dict(gross=gross,margin=margin,equity=mark,stress_loss=loss,
                ok=gross<=p.gross_cap and margin+p.reserve+loss<=mark and loss<=p.risk)


def replay(quotes,mode,*,policy=Policy(),gated=True):
    require(mode in ('hedge','net'),'MODE')
    p=policy
    require(all(type(v) is int and v>0 for v in vars(p).values()) and p.leverage<=100,'POLICY')
    cash=p.initial;legs=(0,0);state='FLAT';start=None;base=None;last=-1;peak=p.initial;dd=0;turnover=0;max_margin=0;max_gross=0
    rows=[];vetoes=[];exits=[]
    for q in quotes:
        require(type(q.at) is int and q.at>last and type(q.bid) is int and type(q.ask) is int and STRESS+SLIP<q.bid<=q.ask and q.bid%1000==q.ask%1000==0,'QUOTE')
        require(q.action in ('NONE','EARLY_LONG','EARLY_SHORT','CONFIRM_LONG','CONFIRM_SHORT','EXIT','INVALIDATE'),'ACTION')
        if q.action!='NONE':require(type(q.available) is int and 0<=q.available<q.at,'AVAILABILITY')
        last=q.at;why=None;target=None;nextstate=state
        old=physical(legs,mode)
        if state!='FLAT':
            eq=liquid(cash,old,q)
            if gated and base-eq>=p.risk:why='BASKET_STOP';target=(0,0)
            elif q.at-start>=p.max_hold_ms:why='HOLD_TIMEOUT';target=(0,0)
            elif state=='UNCERTAIN' and q.at-start>=p.max_uncertain_ms:why='HEDGE_TIMEOUT';target=(0,0)
            elif q.action in ('EXIT','INVALIDATE'):why=q.action;target=(0,0)
            elif state=='CONFIRMED' and q.action.startswith('CONFIRM_') and ((q.action=='CONFIRM_LONG')!=(legs[0]>0)):why='CONTRADICTION';target=(0,0)
            elif state=='UNCERTAIN' and q.action.startswith('CONFIRM_'):
                target=(legs[0],0) if q.action=='CONFIRM_LONG' else (0,legs[1]);why='CONFIRM';nextstate='CONFIRMED'
        elif q.action in ('EARLY_LONG','EARLY_SHORT'):
            target=(2*UNIT,UNIT) if q.action=='EARLY_LONG' else (UNIT,2*UNIT);why='OPEN';nextstate='UNCERTAIN'
        if target is not None:
            nxt=physical(target,mode);trial,vol=transition(cash,old,nxt,q)
            if target!=(0,0):
                b=cash if state=='FLAT' else base
                rr=risk(trial,nxt,q,p,b)
                if gated and (q.ask-q.bid>p.spread_cap or not rr['ok']):
                    vetoes.append(dict(at=q.at,action=why,stress_loss=rr['stress_loss'],margin=rr['margin'],reason='RISK_OR_SPREAD'))
                    if state=='FLAT':target=None
                    else:
                        # No risk increase after confirmation failure; liquidate basket instead.
                        target=(0,0);nxt=target;trial,vol=transition(cash,old,nxt,q);why='CONFIRM_VETO_FLAT'
            if target is not None:
                if state=='FLAT':base=cash;start=q.at
                cash=trial;turnover+=vol;legs=target
                if target==(0,0):
                    exits.append(dict(at=q.at,reason=why,pnl=cash-base));state='FLAT';start=base=None
                else:state=nextstate
        actual=physical(legs,mode);eq=liquid(cash,actual,q);margin=ceiling(sum(actual)*q.ask,p.leverage)
        peak=max(peak,eq);dd=max(dd,peak-eq);max_margin=max(max_margin,margin);max_gross=max(max_gross,sum(actual))
        rows.append(dict(at=q.at,state=state,net=legs[0]-legs[1],gross=sum(actual),equity=eq,margin=margin,transition=why if target is not None else None))
    return dict(mode=mode,gated=gated,initial=p.initial,equity=rows[-1]['equity'] if rows else p.initial,
                pnl=cash-p.initial if state=='FLAT' else None,unresolved=state!='FLAT',max_drawdown=dd,max_margin=max_margin,
                max_gross_units=max_gross,turnover_units=turnover,fees=turnover//UNIT*FEE,rows=rows,vetoes=vetoes,exits=exits,
                data_qualified=False,forecast_qualified=False,execution_enabled=False)


def scenarios():
    def q(t,mid,action='NONE',spread=2000):
        return Quote(t,mid-spread//2,mid+spread//2,action,t-1 if action!='NONE' else -1)
    # Intentionally constructed paths, not historical evidence. One basket per scenario.
    m=110000000
    return {
      'bull_continuation':[q(1000,m,'EARLY_LONG'),q(2000,m+50000,'CONFIRM_LONG'),q(3000,m+150000,'EXIT')],
      'bear_continuation':[q(1000,m,'EARLY_SHORT'),q(2000,m-50000,'CONFIRM_SHORT'),q(3000,m-150000,'EXIT')],
      'bull_to_bear':[q(1000,m,'EARLY_LONG'),q(2000,m-30000,'CONFIRM_SHORT'),q(3000,m-120000,'EXIT')],
      'bear_to_bull':[q(1000,m,'EARLY_SHORT'),q(2000,m+30000,'CONFIRM_LONG'),q(3000,m+120000,'EXIT')],
      'false_bull_confirmation':[q(1000,m,'EARLY_LONG'),q(2000,m+50000,'CONFIRM_LONG'),q(3000,m-30000,'CONFIRM_SHORT')],
      'false_bear_confirmation':[q(1000,m,'EARLY_SHORT'),q(2000,m-50000,'CONFIRM_SHORT'),q(3000,m+30000,'CONFIRM_LONG')],
      'flat_timeout':[q(1000,m,'EARLY_LONG'),q(1201000,m)],
      'adverse_gap':[q(1000,m,'EARLY_LONG'),q(2000,m-300000,'EXIT')],
      'wide_spread':[q(1000,m,'EARLY_SHORT',spread=40000),q(2000,m,'EXIT')],
      'tight_margin':[q(1000,m,'EARLY_LONG'),q(2000,m+50000,'CONFIRM_LONG'),q(3000,m+150000,'EXIT')],
    }

if __name__=='__main__':
    import json
    out={}
    for name,quotes in scenarios().items():
        policy=Policy(initial=50*S) if name=='tight_margin' else Policy()
        out[name]={f'{mode}_{gated}':replay(quotes,mode,policy=policy,gated=gated) for gated in (False,True) for mode in ('hedge','net')}
    print(json.dumps(out,indent=2))
