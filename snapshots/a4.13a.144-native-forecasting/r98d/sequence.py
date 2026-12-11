"""Sequence-aware quote batches and conservative first-touch research bounds."""
from dataclasses import dataclass
from decimal import Decimal as D
from itertools import groupby

@dataclass(frozen=True)
class Batch:
    at: int
    before: tuple
    before_at: tuple
    bid: tuple
    ask: tuple
    paired: bool


def batches(events, paired):
    """Consume R95 events; paired provider order preserved, independent side order unknown."""
    last=None; current=[None,None]; times=[None,None]
    for t,group in groupby(events,key=lambda e:e[0]):
        if type(t) is not int or t<0 or (last is not None and t<=last):raise ValueError('unordered timestamp')
        last=t; bs=[]; ass=[]
        for _,b,a,_ in group:
            if paired and (len(b)!=1 or len(a)!=1):raise ValueError('invalid paired event')
            if not b and not a:raise ValueError('empty event')
            for values,out in ((b,bs),(a,ass)):
                if any(type(p) is not int or p<=0 for p in values):raise ValueError('invalid price')
                out.extend(values)
        z=Batch(t,tuple(current),tuple(times),tuple(bs),tuple(ass),paired)
        for i,s in enumerate((bs,ass)):
            if s:current[i]=s[-1];times[i]=t
        yield z


def states(b,age,cap=100000):
    """Return reachable quote nodes, not a fabricated merged order. Invalid nodes retained."""
    if type(age) is not int or age<0 or type(cap) is not int or cap<1:raise ValueError('invalid policy')
    n,m=len(b.bid),len(b.ask)
    if b.paired and n!=m:raise ValueError('broken pairing')
    if (n if b.paired else (n+1)*(m+1)-1)>cap:raise ValueError('batch state cap exceeded')
    def node(i,j):
        p=b.bid[i-1] if i else b.before[0];q=b.ask[j-1] if j else b.before[1]
        a=b.at if i else b.before_at[0];c=b.at if j else b.before_at[1]
        valid=p is not None and q is not None and a is not None and c is not None and b.at-min(a,c)<=age and p<=q
        return p,q,valid
    if b.paired:
        for i in range(1,n+1):yield (i,i),node(i,i)
    else:
        for i in range(n+1):
            for j in range(m+1):
                if i or j:yield (i,j),node(i,j)


def first_touch(b,age,direction,stop,target,deadline=False,cap=100000):
    """All possible first technical triggers for an already-open position in one batch.
    Integer price units; no entry or broker margin model. Unknown quote state forces HOLD.
    """
    if type(direction) is not int or direction not in (-1,1) or type(stop) is not int or type(target) is not int or min(stop,target)<=0 or direction*(target-stop)<=0:raise ValueError('invalid geometry')
    nodes=dict(states(b,age,cap));n,m=len(b.bid),len(b.ask)
    alive={(0,0)}; outcomes=set(); unknown=False
    def trigger(p):
        if direction*(p-stop)<=0:return ('STOP',p)
        if deadline:return ('TIME',min(p,target) if direction==1 else max(p,target))
        if direction*(p-target)>=0:return ('TARGET',target)
        return None
    for (i,j),(p,q,valid) in nodes.items():
        parents=[((i-1,j-1),True)] if b.paired else ([((i-1,j),direction==1)] if i else [])+([((i,j-1),direction==-1)] if j else [])
        for prev,updated in parents:
            if prev not in alive:continue
            if not valid:unknown=True;continue
            hit=trigger(p if direction==1 else q) if updated else None
            if hit:outcomes.add(hit)
            else:alive.add((i,j))
    if (n,m) in alive:outcomes.add(('NO_EXIT',None))
    prices=[p for _,p in outcomes if p is not None]
    status='HOLD_INVALID_QUOTE' if unknown else 'EXACT' if len(outcomes)==1 else 'HOLD_AMBIGUOUS'
    return dict(status=status,outcomes=sorted(outcomes),worst_price=(min(prices) if direction==1 else max(prices)) if prices else None,best_price=(max(prices) if direction==1 else min(prices)) if prices else None)


def mark_bounds(b,age,direction,entry,quantity,balance,rate,cost=0,mode='ENTRY',cap=100000,scale=1):
    """Scenario MTM envelope, includes all possible intermediate states (not stop-out paths)."""
    if type(direction) is not int or direction not in (-1,1) or mode not in ('ENTRY','MARK') or type(scale) is not int or scale<=0:raise ValueError('invalid mark policy')
    e,q,c,r,f=map(lambda x:D(str(x)),(entry,quantity,balance,rate,cost))
    if not all(x.is_finite() for x in (e,q,c,r,f)) or min(e,q,r)<=0 or r>1 or f<0:raise ValueError('invalid mark terms')
    lo=hi=free_lo=free_hi=ratio_lo=ratio_hi=None;bad=False;count=0
    for _,(bid,ask,valid) in states(b,age,cap):
        if not valid:bad=True;continue
        p=D(bid if direction==1 else ask)/scale;eq=c+direction*(p-e)*q-f;used=q*r*(e if mode=='ENTRY' else p);free=eq-used;ratio=eq/used;count+=1
        lo=eq if lo is None else min(lo,eq);hi=eq if hi is None else max(hi,eq);free_lo=free if free_lo is None else min(free_lo,free);free_hi=free if free_hi is None else max(free_hi,free);ratio_lo=ratio if ratio_lo is None else min(ratio_lo,ratio);ratio_hi=ratio if ratio_hi is None else max(ratio_hi,ratio)
    return dict(status='HOLD_INVALID_QUOTE' if bad or not count else 'BOUNDS_ONLY',states=count,equity_min=lo,equity_max=hi,free_min=free_lo,free_max=free_hi,ratio_min=ratio_lo,ratio_max=ratio_hi)
