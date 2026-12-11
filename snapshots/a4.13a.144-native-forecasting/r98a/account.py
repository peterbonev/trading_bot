"""Offline single-instrument USD account replay; no order interface."""
from decimal import Decimal as D, ROUND_FLOOR
from datetime import datetime

SLEEVES = ('LONG_A','LONG_B','SHORT_A','SHORT_B')

def dec(x):
    if isinstance(x,bool): raise ValueError('boolean numeric')
    v=D(str(x))
    if not v.is_finite(): raise ValueError('nonfinite number')
    return v

def require(ok,msg):
    if not ok: raise ValueError(msg)

def replay(rows, decisions, spec, identity):
    """Rows are R97D settled counterfactuals; decisions are pre-occupancy oracle factors.
    Lots, fees and margin are a static externally reviewed USD-quote specification.
    """
    require(spec['identity']==identity[:3] and spec['quote_currency']=='USD' and spec['account_currency']=='USD','contract binding')
    require(spec['valid_from_ms']<=identity[3]<identity[4]<=spec['valid_to_ms'],'spec coverage')
    require(spec['evidence'] in ('SYNTHETIC','REVIEWED'),'spec evidence')
    require(bool(spec['source']),'missing source')
    unit,minimum,step,maximum,margin,fee,floor,reserve=(dec(spec[k]) for k in ('units_per_lot','min_lot','lot_step','max_lot','margin_rate','commission_per_lot_side_usd','minimum_commission_side_usd','other_cost_reserve_usd'))
    require(unit>0 and 0<step<=minimum<=maximum and minimum%step==0 and maximum%step==0 and 0<margin<=1 and min(fee,floor,reserve)>=0,'invalid terms')
    equity=peak=D('100'); dd=D(0); risk_limit=D('.0025'); margin_limit=D('.5')
    weights={s:D(1) for s in SLEEVES}; active=None; ledger=[]; settled=[]
    def fees(lots): return 2*max(floor,lots*fee)+reserve
    def settle():
        nonlocal active,equity,peak,dd
        if active is None:return
        r,lots,risk,used,entry_equity=active; s=r['s']; direction=1 if s.startswith('LONG') else -1
        pnl=direction*(dec(r['exit_price'])-dec(r['entry']))*lots*unit-fees(lots)
        equity+=pnl;peak=max(peak,equity);dd=max(dd,peak-equity)
        if pnl<0:weights[s]=max(D('.25'),weights[s]/2)
        elif pnl>0:weights[s]=min(D(1),weights[s]*2)
        settled.append(dict(ci=r['ci'],pnl_usd=str(pnl),equity_usd=str(equity),planned_risk_usd=str(risk),risk_breach=pnl < -risk,margin_usd=str(used),entry_equity_usd=str(entry_equity),next_weight=str(weights[s])))
        active=None
    def time(s):
        t=datetime.fromisoformat(s.replace('Z','+00:00'));require(t.tzinfo is not None,'naive timestamp');return t
    ids=set()
    require(set(decisions)=={r['ci'] for r in rows},'decision binding')
    for r in rows:
        require(r['ci'] not in ids and r['s'] in SLEEVES,'candidate identity');ids.add(r['ci'])
        require(time(r['t'])<=time(r['exit'])<time(r['free']),'lifecycle')
        e,sl,x=map(dec,(r['entry'],r['initial_stop'],r['exit_price']));direction=1 if r['s'].startswith('LONG') else -1
        require(min(e,sl,x)>0 and direction*(e-sl)>0,'stop geometry')
    for r in sorted(rows,key=lambda r:(time(r['t']),abs(dec(r['entry'])-dec(r['level'])),r['s'],r['ci'])):
        if active is not None and time(r['t'])>=time(active[0]['free']):settle()
        factor=dec(decisions[r['ci']]);require(0<=factor<=1,'invalid factor')
        record=dict(ci=r['ci'],s=r['s'],factor=str(factor))
        def log(status,**kw):ledger.append(dict(record,status=status,**kw))
        if active is not None:log('BUSY');continue
        if factor==0:log('VETO');continue
        if equity<=0:log('INSOLVENT');continue
        entry=dec(r['entry']); distance=abs(entry-dec(r['initial_stop']));budget=equity*risk_limit*weights[r['s']]*factor
        margin_budget=equity*margin_limit
        # Monotone integer search on the broker lot grid, including minimum fees.
        lo=int(minimum/step);hi=min(int(maximum/step),int((margin_budget/(entry*unit*margin)/step).to_integral_value(rounding=ROUND_FLOOR)))
        def amounts(n):
            lots=step*n;return distance*unit*lots+fees(lots),entry*unit*lots*margin
        if hi<lo:log('MINIMUM_MARGIN');continue
        if amounts(lo)[0]>budget:log('MINIMUM_RISK');continue
        while lo<hi:
            mid=(lo+hi+1)//2
            a,b=amounts(mid)
            if a<=budget and b+fees(step*mid)<=equity:lo=mid
            else:hi=mid-1
        lots=step*lo;risk,used=amounts(lo)
        if used+fees(lots)>equity:log('INSUFFICIENT_CASH');continue
        log('ACCEPTED',lots=str(lots),risk_usd=str(risk),margin_usd=str(used),weight=str(weights[r['s']]),budget_usd=str(budget))
        active=(r,lots,risk,used,equity)
    settle()
    return dict(decision='ACCOUNT_RESEARCH_ONLY' if settled else 'NO_FEASIBLE_TRADES',live_trading_authorized=False,evidence=spec['evidence'],initial_usd='100',final_usd=str(equity),closed_drawdown_usd=str(dd),ledger=ledger,settled=settled,qualification='HOLD',limitations=['no intratrade equity or stop-out replay','static margin and cost reserve; not realized broker charges','no gap-loss guarantee'])
