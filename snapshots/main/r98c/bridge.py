"""Native-event bridge and independent first-touch audit for offline R98B."""
from decimal import Decimal as D
from r98a.account import require, dec
from r98b.margin import millis


def normalize(events, scale, age, paired):
    require(type(scale) is int and scale>0 and type(age) is int and age>=0,'invalid quote policy')
    latest=[None,None]; times=[None,None]; prev=None
    for t,b,a,_ in events:
        require(type(t) is int and (prev is None or t>prev),'duplicate/unordered native event timestamp');prev=t
        require(len(b)<=1 and len(a)<=1 and (b or a),'ambiguous native event')
        require(not paired or (b and a),'broken paired quote')
        # Independent sides at the same millisecond have no inter-side ordering.
        require(paired or not (b and a),'ambiguous asynchronous side order')
        for i,s in enumerate((b,a)):
            if s:
                require(type(s[0]) is int and s[0]>0,'invalid tick price');latest[i]=D(s[0])/scale;times[i]=t
        if None in latest:continue
        require(t-min(times)<=age,'stale opposite side')
        require(latest[0]<=latest[1],'crossed quote')
        yield dict(at_ms=t,bid=str(latest[0]),ask=str(latest[1]),bid_updated=bool(b),ask_updated=bool(a))


def audit_exits(rows,ticks,contexts,deadlines):
    """Independent lifecycle scan over accepted counterfactuals, using upstream H1 context.
    Geometry/feature extraction itself is not independently reimplemented.
    """
    from math import isclose
    queue=sorted(rows,key=lambda r:(millis(r['t']),r['ci']));i=0;active={};seen=set();ct=iter(contexts);c=next(ct,None);last=None
    require(set(deadlines)=={r['ci'] for r in rows},'deadline binding')
    def same(a,b):return isclose(float(a),float(b),rel_tol=0,abs_tol=1e-8)
    for q in ticks:
        t=q['at_ms'];require(last is None or t>last,'unordered audit quotes');last=t
        while c is not None and c.at<=t:
            for z in active.values():
                r=z['row'];d=z['d'];pivot=c.low if d==1 else c.high
                if r['s'].endswith('_B') and millis(r['t'])<c.at<=z['deadline'] and pivot is not None and c.atr is not None and c.sd is not None and c.atr>0:
                    candidate=pivot-d*(.15 if c.sd/c.atr<=1 else .25)*c.atr
                    if candidate>0 and d*(candidate-z['stop'])>0 and d*(c.close-candidate)>0 and d*(float(r['target'])-candidate)>0:
                        z['stop']=candidate;z['trails']+=1
            c=next(ct,None)
        for ci,z in list(active.items()):
            r=z['row'];d=z['d'];x=millis(r['exit']);require(t<=x,'missed declared exit');px=float(q['bid' if d==1 else 'ask']);target=float(r['target']);reason=None
            if q['bid_updated' if d==1 else 'ask_updated']:
                if d*(px-z['stop'])<=0:reason='STOP' if px==z['stop'] else 'STOP_GAP_OR_SLIPPAGE'
                elif t>=z['deadline']:reason='TIME';px=min(px,target) if d==1 else max(px,target)
                elif d*(px-target)>=0:reason='TARGET';px=target
            if reason:
                require(t==x and reason==r['reason'] and same(px,r['exit_price']) and same(z['stop'],r['final_stop']) and z['trails']==r['trails'],'first-touch exit mismatch');seen.add(ci);del active[ci]
            else:require(t<x,'declared exit has no trigger')
        while i<len(queue) and millis(queue[i]['t'])<=t:
            r=queue[i];i+=1;ci=r['ci'];d=1 if r['s'].startswith('LONG') else -1
            require(ci not in active and ci not in seen and millis(r['t'])==t,'missing/duplicate entry')
            require(q['ask_updated' if d==1 else 'bid_updated'] and same(q['ask' if d==1 else 'bid'],r['entry']),'entry side mismatch')
            require(d*(float(q['bid' if d==1 else 'ask'])-float(r['initial_stop']))>0,'initial stop already crossed')
            require(d*(float(r['target'])-float(r['entry']))>0 and deadlines[ci]>t,'invalid target/deadline')
            active[ci]=dict(row=r,d=d,stop=float(r['initial_stop']),deadline=deadlines[ci],trails=0)
    require(i==len(queue) and not active and len(seen)==len(rows),'unsettled audit')
    return len(seen)
