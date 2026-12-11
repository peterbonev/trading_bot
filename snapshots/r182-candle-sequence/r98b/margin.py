"""Offline paired-quote account stress replay; no order interface."""
from decimal import Decimal as D, ROUND_FLOOR
from datetime import datetime, timezone
from r98a.account import dec, require, SLEEVES


def millis(s):
    t=datetime.fromisoformat(s.replace('Z','+00:00'))
    require(t.tzinfo is not None,'naive timestamp')
    delta=t-datetime(1970,1,1,tzinfo=timezone.utc)
    require(delta.microseconds%1000==0,'sub-ms timestamp')
    return delta.days*86400000+delta.seconds*1000+delta.microseconds//1000


def replay(rows,factors,spec,identity,ticks):
    require(spec['identity']==identity[:3] and spec['quote_currency']==spec['account_currency']=='USD','contract binding')
    start,end=identity[3:];require(spec['valid_from_ms']<=start<end<=spec['valid_to_ms'],'spec window')
    require(spec['evidence'] in ('SYNTHETIC','REVIEWED') and bool(spec['source']),'spec provenance')
    unit,minimum,step,maximum,rate,fee,floor,reserve,call,stop,slip=map(lambda k:dec(spec[k]),('units_per_lot','min_lot','lot_step','max_lot','margin_rate','commission_per_lot_side_usd','minimum_commission_side_usd','other_cost_reserve_usd','margin_call_ratio','stop_out_ratio','exit_slippage_bps'))
    require(unit>0 and 0<step<=minimum<=maximum and minimum%step==maximum%step==0 and 0<rate<=1 and min(fee,floor,reserve)>=0 and 0<stop<=call and 0<=slip<10000,'invalid terms')
    gap=spec['max_tick_gap_ms'];mode=spec['margin_mode'];require(type(gap) is int and gap>0 and mode in ('ENTRY','MARK'),'mark policy')
    queue=[];ids=set()
    for r in rows:
        ci=r['ci'];s=r['s'];t,x=millis(r['t']),millis(r['exit']);e,z,p=map(dec,(r['entry'],r['initial_stop'],r['exit_price']));d=1 if s.startswith('LONG') else -1
        require(ci not in ids and s in SLEEVES and start<=r['signal_ms']<t<x<end and millis(r['free'])==x+1 and min(e,z,p)>0 and d*(e-z)>0,'invalid candidate');ids.add(ci)
        f=dec(factors[ci]);require(0<=f<=1,'factor');queue.append((t,abs(e-dec(r['level'])),s,ci,x,e,z,p,d,f))
    require(ids==set(factors),'factor binding');queue.sort();i=0
    balance=peak=D(100);dd=D(0);min_free=None;min_level=None;active=None;last=None;free_at=start;weights={s:D(1) for s in SLEEVES};ledger=[];settled=[];issues=[];calls=0;liquidations=0
    def fees(lots):return 2*max(floor,lots*fee)+reserve
    def adverse(p,d):return p*(1-d*slip/10000)
    def mark(a,p):
        _,_,_,_,_,entry,_,_,d,_=a['row'];qty=a['lots']*unit
        equity=balance+d*(adverse(p,d)-entry)*qty-fees(a['lots'])
        used=qty*rate*(entry if mode=='ENTRY' else p)
        return equity,used
    def observe(equity,used):
        nonlocal peak,dd,min_free,min_level
        peak=max(peak,equity);dd=max(dd,peak-equity);f=equity-used;min_free=f if min_free is None else min(min_free,f)
        if used:
            level=equity/used;min_level=level if min_level is None else min(min_level,level)
    for q in ticks:
        at=q['at_ms'];bid,ask=dec(q['bid']),dec(q['ask']);require(type(at) is int and start<=at<end and (last is None or at>last) and 0<bid<=ask,'invalid quote')
        if active and at-last>gap:issues.append(dict(reason='OPEN_POSITION_QUOTE_GAP',at_ms=at))
        last=at
        if active:
            t,_,s,ci,x,e,z,p,d,f=active['row'];px=bid if d==1 else ask;eq,used=mark(active,px);observe(eq,used);reason=None
            if at>x:issues.append(dict(reason='MISSING_SCHEDULED_EXIT_QUOTE',ci=ci));break
            elif eq<=used*stop:reason='STOP_OUT';liquidations+=1
            elif at==x:
                require(d*(p-px)<=D('0.00000001'),'scheduled exit better than quote');px=p;reason='TECHNICAL_EXIT'
            if eq<=used*call and not active['called']:calls+=1;active['called']=True
            elif eq>used*call:active['called']=False
            if reason:
                pnl=d*(adverse(px,d)-e)*unit*active['lots']-fees(active['lots']);balance+=pnl;observe(balance,D(0));weights[s]=max(D('.25'),weights[s]/2) if pnl<0 else min(D(1),weights[s]*2) if pnl>0 else weights[s]
                settled.append(dict(ci=ci,at_ms=at,reason=reason,pnl_usd=str(pnl),balance_usd=str(balance),risk_breach=pnl < -active['risk'],weight=str(weights[s])));active=None;free_at=at+1
        while i<len(queue) and queue[i][0]<=at:
            r=queue[i];i+=1;t,_,s,ci,x,e,z,p,d,f=r
            def log(status,**kw):ledger.append(dict(ci=ci,status=status,**kw))
            if t!=at:issues.append(dict(reason='MISSING_ENTRY_QUOTE',ci=ci));log('MISSING_QUOTE');continue
            if active or at<free_at:log('BUSY');continue
            if f==0:log('VETO');continue
            if balance<=0:log('INSOLVENT');continue
            require(e==(ask if d==1 else bid),'entry quote mismatch');px=bid if d==1 else ask;require(d*(px-z)>0,'entry beyond stop')
            budget=balance*D('.0025')*weights[s]*f
            def amounts(n):
                lots=step*n;a=dict(row=r,lots=lots);eq,used=mark(a,px);risk=d*(e-adverse(z,d))*unit*lots+fees(lots);entry_margin=e*unit*lots*rate
                return risk,eq,max(used,entry_margin)
            lo=int(minimum/step);hi=min(int(maximum/step),int((balance*D('.5')/(e*unit*rate*step)).to_integral_value(rounding=ROUND_FLOOR)))
            def fits(n):
                risk,eq,used=amounts(n);return risk<=budget and eq>0 and used<=eq*D('.5') and eq>used*call
            if hi<lo or not fits(lo):log('MINIMUM_INFEASIBLE');continue
            while lo<hi:
                mid=(lo+hi+1)//2
                if fits(mid):lo=mid
                else:hi=mid-1
            risk,_,_=amounts(lo);active=dict(row=r,lots=step*lo,risk=risk,called=False);eq,used=mark(active,px);observe(eq,used);log('ACCEPTED',lots=str(active['lots']),risk_usd=str(risk),weight=str(weights[s]))
    if i<len(queue):issues.append(dict(reason='UNSEEN_CANDIDATES',count=len(queue)-i))
    if active:issues.append(dict(reason='UNSETTLED_POSITION',ci=active['row'][3]))
    if last is None:issues.append(dict(reason='EMPTY_TICKS'))
    return dict(decision='HOLD' if issues else 'ACCOUNT_STRESS_ONLY' if settled else 'NO_FEASIBLE_TRADES',qualification='HOLD',live_trading_authorized=False,initial_usd='100',settled_balance_usd=str(balance),final_usd=None if issues else str(balance),mtm_drawdown_usd=str(dd),minimum_free_margin_usd=None if min_free is None else str(min_free),minimum_margin_ratio=None if min_level is None else str(min_level),margin_calls=calls,stop_outs=liquidations,issues=issues,ledger=ledger,settled=settled)
