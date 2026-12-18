"""Offline sequential position replay, not an execution adapter."""
from dataclasses import dataclass, replace
import math
from joint_argmax import Quote, _grid

KEEP, EXTEND, PAIR, CLOSE = range(4)


@dataclass(frozen=True)
class Position:
    id: int
    revision: int
    side: int
    entry: float
    sl: float
    tp: float
    opened: int
    deadline: int


@dataclass(frozen=True)
class Market:
    quote: Quote
    lower: float
    upper: float
    band_origin: int
    scale: float
    trend: int
    halted: bool = False


@dataclass(frozen=True)
class Event:
    market: Market
    ack: str = 'accept'  # simulated atomic response, not visible to policy


@dataclass(frozen=True)
class Policy:
    tick: float
    min_distance: float
    max_sl: float
    max_tp: float
    max_spread: float
    cost_bps: float
    max_gap_ms: int
    session_end: int


@dataclass(frozen=True)
class Decision:
    action: int
    revision: int
    sl_ratio: float = 0.
    tp_ratio: float = 0.


@dataclass(frozen=True)
class Result:
    net_bps: float | None
    close_ms: int | None
    reason: str
    updates: int
    rejected: int
    position: Position


def need(ok, message):
    if not ok:
        raise ValueError(message)


def pos(x):
    return math.isfinite(x) and x > 0


def liquidation(p,m):
    return m.quote.bid if p.side==1 else m.quote.ask


def validate(p,events,k,resume_ms=None):
    need(p.id>0 and p.revision>0 and p.side in (-1,1) and all(pos(x) for x in (p.entry,p.sl,p.tp)) and p.side*(p.tp-p.sl)>0 and (resume_ms is not None or (p.side*(p.entry-p.sl)>0 and p.side*(p.tp-p.entry)>0)) and 0<p.opened<p.deadline<=k.session_end,'initial position')
    need(all(pos(x) for x in (k.tick,k.max_sl,k.max_tp,k.max_spread)) and all(math.isfinite(x) and x>=0 for x in (k.min_distance,k.cost_bps)) and type(k.max_gap_ms) is int and k.max_gap_ms>0,'policy')
    need(bool(events),'missing events')
    prev=p.opened if resume_ms is None else resume_ms
    need(type(prev) is int and p.opened<=prev<p.deadline,'resume clock')
    session=events[0].market.quote.session
    for e in events:
        m=e.market;q=m.quote
        need(type(q.ms) is int and prev<q.ms<=k.session_end and q.ms-prev<=k.max_gap_ms and session and q.session==session and pos(q.bid) and pos(q.ask) and q.bid<=q.ask,'quote path')
        need(e.ack in ('accept','reject','unknown') and m.trend in (-1,0,1),'event domain')
        prev=q.ms
    need(prev>=p.deadline,'incomplete deadline path')


def exit_before_policy(p,m):
    """Existing protection executes before any new decision at this quote."""
    x=liquidation(p,m);d=p.side
    if d*(x-p.sl)<=0:return 'stop',x
    if d*(x-p.tp)>=0:return 'target',p.tp
    if m.halted:return 'halt',x
    if m.quote.ms>=p.deadline:return 'deadline',x
    if m.band_origin!=m.quote.ms//60000 or not pos(m.lower) or not pos(m.upper) or m.lower>=m.upper or (x<=m.lower if d==1 else x>=m.upper):return 'band',x
    return None


def update(p,m,k,a):
    """Native-style geometry guard; None is a rejected update."""
    if a.revision!=p.revision or a.action not in (EXTEND,PAIR) or m.trend!=p.side or not pos(m.scale) or (m.quote.ask-m.quote.bid)/m.scale>k.max_spread or not pos(a.tp_ratio) or (a.action==PAIR and not pos(a.sl_ratio)):return None
    d=p.side;x=liquidation(p,m);s=p.sl if a.action==EXTEND else _grid(x-d*a.sl_ratio*m.scale,k.tick,d<0);t=_grid(x+d*a.tp_ratio*m.scale,k.tick,d>0)
    if not (pos(s) and pos(t) and d*(x-s)>0 and d*(t-x)>0 and d*(x-s)>=k.min_distance and d*(t-x)>=k.min_distance and d*(t-p.tp)>0 and d*(t-x)/m.scale<=k.max_tp):return None
    if a.action==PAIR and not (d*(s-p.sl)>0 and d*(x-s)/m.scale<=k.max_sl):return None
    return replace(p,sl=s,tp=t,revision=p.revision+1)


def replay(p,events,k,consult,*,resume_ms=None):
    """Policy gets only immutable current position/market, never ack or suffix.

    Immediate atomic simulated ack; unknown ack stops with unresolved outcome.
    No fake close fill or net label for uncertain protection state.
    """
    events=tuple(events);validate(p,events,k,resume_ms);updates=rejected=0
    def finish(reason,fill,ms):
        net=10000*p.side*(fill-p.entry)/p.entry-k.cost_bps
        need(math.isfinite(net),'nonfinite net')
        return Result(net,ms,reason,updates,rejected,p)
    for e in events:
        m=e.market;q=m.quote;ex=exit_before_policy(p,m)
        if ex:return finish(*ex,q.ms)
        a=consult(p,m)
        need(isinstance(a,Decision) and a.action in (KEEP,EXTEND,PAIR,CLOSE),'decision domain')
        if a.revision!=p.revision:rejected+=1;continue
        if a.action==KEEP:continue
        if a.action==CLOSE:return finish('consultant',liquidation(p,m),q.ms)
        new=update(p,m,k,a)
        if new is None or e.ack=='reject':rejected+=1;continue
        if e.ack=='unknown':return Result(None,None,'reconcile',updates,rejected,p)
        p=new;updates+=1
    raise ValueError('unresolved path')


def keep(p,m):return Decision(KEEP,p.revision)


def teacher(p,events,k,sl_axis,tp_axis,*,resume_ms=None):
    """Offline one-step improvement labels from ORIGINAL open-position state.

    Compare KEEP/CLOSE and valid immediate extensions/pairs, then KEEP until
    exit. No future dynamic decisions. Require acknowledged hypothetical update
    at the first event; real unknown/reject ack is not an executable label.
    """
    events=tuple(events);validate(p,events,k,resume_ms);m=events[0].market
    if exit_before_policy(p,m):return None
    a,b=tuple(sl_axis),tuple(tp_axis)
    need(a and b and len(a)<=64 and len(b)<=64 and all(pos(x) for x in a+b) and all(x<y for x,y in zip(a,a[1:])) and all(x<y for x,y in zip(b,b[1:])),'candidate axes')
    candidates=[Decision(KEEP,p.revision),Decision(CLOSE,p.revision)]
    if events[0].ack=='accept':
        candidates += [Decision(EXTEND,p.revision,0.,t) for t in b]
        candidates += [Decision(PAIR,p.revision,s,t) for s in a for t in b]
    results=[]
    for c in candidates:
        if c.action in (EXTEND,PAIR) and update(p,m,k,c) is None:continue
        r=replay(p,events,k,lambda state,market:c if market.quote.ms==m.quote.ms else keep(state,market),resume_ms=resume_ms)
        need(r.net_bps is not None,'unresolved teacher candidate')
        results.append((c,r.net_bps))
    # Stable first-winner ties favor KEEP, then CLOSE, then least-complex update.
    best=max(results,key=lambda x:x[1])
    return best,tuple(results)
