"""R98E offline sequence-aware single-instrument account state machine."""
from dataclasses import dataclass
from decimal import Decimal as D, ROUND_FLOOR
from r98a.account import dec, require, SLEEVES
from r98d.sequence import states

@dataclass(frozen=True)
class Signal:
    ci: int
    at: int
    sleeve: str
    level: object
    payload: object = None

@dataclass(frozen=True)
class Plan:
    stop: object
    target: object
    horizon_ms: int


def replay(signals, factors, contexts, stream, spec, identity, scale, age, planner, wait=60000):
    require(spec['identity']==identity[:3] and spec['quote_currency']==spec['account_currency']=='USD','contract binding')
    start,end=identity[3:];require(spec['valid_from_ms']<=start<end<=spec['valid_to_ms'],'spec window')
    require(spec['evidence'] in ('SYNTHETIC','REVIEWED') and bool(spec['source']),'spec provenance')
    unit,minimum,step,maximum,rate,fee,floor,reserve,call,stopout,slip=map(lambda k:dec(spec[k]),('units_per_lot','min_lot','lot_step','max_lot','margin_rate','commission_per_lot_side_usd','minimum_commission_side_usd','other_cost_reserve_usd','margin_call_ratio','stop_out_ratio','exit_slippage_bps'))
    require(unit>0 and 0<step<=minimum<=maximum and minimum%step==maximum%step==0 and 0<rate<=1 and min(fee,floor,reserve)>=0 and 0<stopout<=call and 0<=slip<10000,'invalid terms')
    gap=spec['max_tick_gap_ms'];mode=spec['margin_mode'];require(type(gap) is int and gap>0 and mode in ('ENTRY','MARK') and type(scale) is int and scale>0 and type(wait) is int and wait>0,'policy')
    queue=sorted(signals,key=lambda s:(s.at,s.ci));ids={s.ci for s in queue};require(len(ids)==len(queue) and ids==set(factors),'signal identity')
    require(all(type(s.at) is int and start<=s.at<end and s.sleeve in SLEEVES and dec(s.level)>0 for s in queue),'invalid signal')
    factors={k:dec(v) for k,v in factors.items()};require(all(0<=v<=1 for v in factors.values()),'factor')
    cs=list(contexts);require(all(a.at<b.at for a,b in zip(cs,cs[1:])),'context order')
    ct=0;i=0;pending=[];active=None;balance=peak=D(100);dd=D(0);min_free=None;min_ratio=None;weights=dict.fromkeys(SLEEVES,D(1));ledger=[];settled=[];issues=[];calls=0;last=None;free_at=start;count=0
    def fees(lots):return 2*max(floor,lots*fee)+reserve
    def adverse(p,d):return p*(1-d*slip/10000)
    def mark(entry,lots,d,px):
        qty=unit*lots;return balance+d*(adverse(px,d)-entry)*qty-fees(lots),qty*rate*(entry if mode=='ENTRY' else px)
    def observe(eq,used):
        nonlocal peak,dd,min_free,min_ratio
        peak=max(peak,eq);dd=max(dd,peak-eq);f=eq-used;min_free=f if min_free is None else min(min_free,f)
        if used:
            r=eq/used;min_ratio=r if min_ratio is None else min(min_ratio,r)
    def log(s,status,**kw):ledger.append(dict(ci=s.ci,status=status,**kw))
    for b in stream:
        t=b.at;require(start<=t<end and (last is None or t>last),'batch order/window')
        if active and t-last>gap:issues.append(dict(reason='OPEN_QUOTE_GAP',at_ms=t));break
        last=t
        while ct<len(cs) and cs[ct].at<=t:
            c=cs[ct];ct+=1
            if active and active['s'].sleeve.endswith('_B') and active['at']<c.at<=active['deadline']:
                d=active['d'];pivot=c.low if d==1 else c.high
                if pivot is not None and c.atr is not None and c.sd is not None and dec(c.atr)>0:
                    atr=dec(c.atr);z=dec(pivot)-d*(D('.15') if dec(c.sd)/atr<=1 else D('.25'))*atr
                    if z>0 and d*(z-active['stop'])>0 and d*(dec(c.close)-z)>0 and d*(active['target']-z)>0:active['stop']=z
        while i<len(queue) and queue[i].at<t:pending.append(queue[i]);i+=1
        keep=[]
        for s in pending:
            if t-s.at>wait:log(s,'EXPIRED')
            elif factors[s.ci]==0:log(s,'VETO')
            else:keep.append(s)
        pending=keep
        # No invented inter-side ordering. Trading-relevant ambiguous batches fail closed.
        if not b.paired and b.bid and b.ask:
            if active or pending:issues.append(dict(reason='AMBIGUOUS_TRADING_BATCH',at_ms=t));break
            continue
        for (bi,ai),(bid,ask,valid) in states(b,age):
            count+=1
            if not valid:
                if active or pending:issues.append(dict(reason='INVALID_TRADING_QUOTE',at_ms=t));break
                continue
            bid,ask=D(bid)/scale,D(ask)/scale;bu=bi>0;au=ai>0
            if active:
                a=active;d=a['d'];px=bid if d==1 else ask;eq,used=mark(a['entry'],a['lots'],d,px);observe(eq,used);reason=None
                if eq<=used*call and not a['called']:calls+=1;a['called']=True
                elif eq>used*call:a['called']=False
                if eq<=used*stopout:reason='STOP_OUT'
                elif bu if d==1 else au:
                    if d*(px-a['stop'])<=0:reason='STOP'
                    elif t>=a['deadline']:reason='TIME';px=min(px,a['target']) if d==1 else max(px,a['target'])
                    elif d*(px-a['target'])>=0:reason='TARGET';px=a['target']
                if reason:
                    pnl=d*(adverse(px,d)-a['entry'])*a['lots']*unit-fees(a['lots']);balance+=pnl;observe(balance,D(0));s=a['s'];weights[s.sleeve]=max(D('.25'),weights[s.sleeve]/2) if pnl<0 else min(D(1),weights[s.sleeve]*2) if pnl>0 else weights[s.sleeve]
                    settled.append(dict(ci=s.ci,at_ms=t,seq=[bi,ai],reason=reason,pnl_usd=str(pnl),balance_usd=str(balance),risk_breach=pnl < -a['risk']));active=None;free_at=t+1
            eligible=[];keep=[]
            for s in pending:
                d=1 if s.sleeve.startswith('LONG') else -1
                if au if d==1 else bu:eligible.append((abs((ask if d==1 else bid)-dec(s.level)),s.sleeve,s.ci,s,d))
                else:keep.append(s)
            pending=keep
            for _,_,_,s,d in sorted(eligible):
                if active or t<free_at:log(s,'BUSY');continue
                if balance<=0:log(s,'INSOLVENT');continue
                entry,px=(ask,bid) if d==1 else (bid,ask);p=planner(s,t,bid,ask)
                if p is None:log(s,'GEOMETRY');continue
                z,target=dec(p.stop),dec(p.target);require(type(p.horizon_ms) is int and p.horizon_ms>0,'horizon')
                if min(z,target)<=0 or d*(px-z)<=0 or d*(target-entry)<=0:log(s,'GEOMETRY');continue
                budget=balance*D('.0025')*weights[s.sleeve]*factors[s.ci]
                def amounts(n):
                    lots=step*n;eq,used=mark(entry,lots,d,px);risk=d*(entry-adverse(z,d))*unit*lots+fees(lots);return risk,eq,max(used,entry*unit*lots*rate)
                def fits(n):
                    risk,eq,used=amounts(n);return risk<=budget and eq>0 and used<=eq*D('.5') and eq>used*call
                lo=int(minimum/step);hi=min(int(maximum/step),int((balance*D('.5')/(entry*unit*rate*step)).to_integral_value(rounding=ROUND_FLOOR)))
                if hi<lo or not fits(lo):log(s,'MINIMUM_INFEASIBLE');continue
                while lo<hi:
                    mid=(lo+hi+1)//2
                    if fits(mid):lo=mid
                    else:hi=mid-1
                risk,_,_=amounts(lo);lots=step*lo;active=dict(s=s,d=d,entry=entry,stop=z,target=target,at=t,deadline=t+p.horizon_ms,lots=lots,risk=risk,called=False);observe(*mark(entry,lots,d,px));log(s,'ACCEPTED',at_ms=t,seq=[bi,ai],lots=str(lots),risk_usd=str(risk),weight=str(weights[s.sleeve]))
        if issues:break
    if active:issues.append(dict(reason='UNSETTLED_POSITION',ci=active['s'].ci))
    if pending or i<len(queue):issues.append(dict(reason='UNRESOLVED_SIGNALS',count=len(pending)+len(queue)-i))
    if not count:issues.append(dict(reason='NO_QUOTE_STATES'))
    return dict(decision='HOLD' if issues else 'ACCOUNT_RESEARCH_ONLY' if settled else 'NO_FEASIBLE_TRADES',qualification='HOLD',live_trading_authorized=False,final_usd=None if issues else str(balance),settled_balance_usd=str(balance),mtm_drawdown_usd=str(dd),min_free_margin_usd=None if min_free is None else str(min_free),min_margin_ratio=None if min_ratio is None else str(min_ratio),margin_calls=calls,stop_outs=sum(r['reason']=='STOP_OUT' for r in settled),ledger=ledger,settled=settled,issues=issues)
