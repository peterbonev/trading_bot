"""R97D offline quote-side shadow execution; no broker or order interfaces."""
from dataclasses import dataclass
from collections import deque
from math import isfinite
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/p) for p in ('r97c','r95','r96')]
from technical import geometry, proposals, Indicators, FRAMES, M
from candles import events, build, open_stream, check_pairs
from coverage_gate import audit

@dataclass(frozen=True)
class Context:
    at:int
    levels:tuple
    low:float|None
    high:float|None
    atr:float|None
    sd:float|None
    close:float

class Pivots:
    def __init__(self,step):
        self.step=step;self.last=None;self.rows=deque(maxlen=5);self.low=self.high=None
    def push(self,t,o,h,l,c):
        if self.last is not None and t<=self.last:raise ValueError('unordered pivot bars')
        if self.last is not None and t-self.last!=self.step:self.rows.clear();self.low=self.high=None
        self.last=t;self.rows.append((h,l))
        if len(self.rows)==5:
            a,b,x,y,z=self.rows;others=(a,b,y,z)
            hi=all(x[0]>r[0] for r in others);lo=all(x[1]<r[1] for r in others)
            if hi and not lo:self.high=x[0]
            if lo and not hi:self.low=x[1]
        return self.low,self.high

def contexts(rows):
    from itertools import groupby
    steps={k:FRAMES[k] for k in ('H1','H4','M15')}
    piv={k:Pivots(v) for k,v in steps.items()};ind=Indicators('H1');last=-1;latest={}
    for t,group in groupby(rows,key=lambda r:r['available_at_ms']):
        if t<=last:raise ValueError('unordered context rows')
        last=t;feature=None;seen=set()
        for r in group:
            k=r['frame']
            if k not in steps:continue
            if k in seen or r['end_ms']!=t or r['start_ms']!=t-steps[k]:raise ValueError('invalid context row')
            seen.add(k)
            if not r['full_window'] or r['mid2'] is None:continue
            vals=tuple(x/r['mid2_scale'] for x in r['mid2']);latest[k]=(t,piv[k].push(t,*vals))
            if k=='H1':feature=ind.push(t,*vals)
        if feature:
            levels=tuple(v for k,step in steps.items() if k in latest and latest[k][0]==t//step*step for v in latest[k][1] if v is not None)
            lo,hi=latest['H1'][1];yield Context(t,levels,lo,hi,feature.atr,feature.bb_sd,feature.close)

@dataclass(frozen=True)
class Quote:
    at:int
    bid:tuple
    ask:tuple
    fresh:bool
    ambiguous:bool=False
    last_bid:float|None=None
    last_ask:float|None=None

def quotes(bid,ask,start,end,scale,age,paired):
    if type(scale) is not int or scale<=0 or type(age) is not int or age<0:raise ValueError('invalid quote policy')
    last=[None,None];times=[None,None]
    for t,b,a,_ in events(bid,ask,start,end,paired):
        sides=tuple(tuple(p/scale for p in s) for s in (b,a))
        for i,s in enumerate(sides):
            if s:last[i]=s[-1];times[i]=t
        fresh=None not in last and t-min(times)<=age and last[0]<=last[1]
        yield Quote(t,*sides,fresh,len(b)>1 or len(a)>1,*last)

@dataclass(frozen=True)
class Candidate:
    event:object
    strategy:str
    feature:object

@dataclass
class Open:
    ci:int
    candidate:Candidate
    plan:object
    at:int
    deadline:int
    stop:float
    trails:int=0

def direction(c):return c.event.direction

def planned(c,q,ctx,cost):
    d=direction(c);side=q.ask if d==1 else q.bid;other=q.last_bid if d==1 else q.last_ask
    if not q.fresh or q.ambiguous or len(side)!=1 or other is None or ctx.at!=c.event.at:return None
    p=geometry(c.event,c.feature,side[0],ctx.levels,cost)
    if p is None or p.strategy!=c.strategy:return None
    a=c.feature.atr;sd=c.feature.bb_sd;level=c.event.level
    fib=tuple(c.event.swing.level(r) for r in (0,236,382,500,618,786,1000))
    anchors=[v for v in (*ctx.levels,*fib) if isfinite(v) and v>0 and .25*a<=d*(p.entry-v)<=2.5*a and d*(v-level)<=0]
    if not anchors:return None
    anchor=min(anchors,key=lambda v:d*(p.entry-v))
    buf=(.10 if sd/a<=1 else .20) if c.event.variant=='A' else (.15 if sd/a<=1 else .25)
    if d*(p.stop-anchor)>-buf*a+1e-10:return None
    if not (d*(other-p.stop)>0 and d*(p.target-other)>0):return None
    return p

def trail(pos,ctx):
    if pos.candidate.event.variant!='B' or not pos.at<ctx.at<=pos.deadline:return
    d=direction(pos.candidate);p=ctx.low if d==1 else ctx.high
    if p is None or ctx.atr is None or ctx.sd is None or ctx.atr<=0:return
    stop=p-d*(.15 if ctx.sd/ctx.atr<=1 else .25)*ctx.atr
    if stop>0 and d*(stop-pos.stop)>0 and d*(ctx.close-stop)>0 and d*(pos.plan.target-stop)>0:
        pos.stop=stop;pos.trails+=1

def exit_quote(pos,q):
    d=direction(pos.candidate);prices=q.bid if d==1 else q.ask
    if not prices:return None
    worst=min(prices) if d==1 else max(prices)
    if d*(worst-pos.stop)<=0:return worst,'STOP' if worst==pos.stop else 'STOP_GAP_OR_SLIPPAGE'
    if q.at>=pos.deadline:return (min(worst,pos.plan.target) if d==1 else max(worst,pos.plan.target)),'TIME'
    if any(d*(p-pos.plan.target)>=0 for p in prices):return pos.plan.target,'TARGET'
    return None

def iso(t):
    from datetime import datetime,timezone
    return datetime.fromtimestamp(t/1000,timezone.utc).isoformat(timespec='milliseconds')

def simulate(candidates,contexts_by_time,stream,cost=5.,entry_wait=60000):
    """Independent counterfactual fills for every proposal; selection is a later stage."""
    if not isfinite(cost) or cost<0 or type(entry_wait) is not int or entry_wait<1:raise ValueError('invalid simulation policy')
    candidates=sorted(candidates,key=lambda c:(c.event.at,c.strategy,c.event.ratio,c.event.direction))
    cs=list(contexts_by_time)
    if any(a.at>=b.at for a,b in zip(cs,cs[1:])):raise ValueError('unordered contexts')
    by_at={x.at:x for x in cs};ci=ti=0;pending=[];active=[];settled=[];rejected=[];last=-1
    def reject(i,c,reason):rejected.append(dict(ci=i,signal_ms=c.event.at,strategy=c.strategy,reason=reason))
    for q in stream:
        if q.at<last:raise ValueError('unordered quotes')
        last=q.at
        while ti<len(cs) and cs[ti].at<=q.at:
            for p in active:trail(p,cs[ti])
            ti+=1
        keep=[]
        for p in active:
            out=exit_quote(p,q)
            if out is None:keep.append(p);continue
            ep,reason=out;c=p.candidate;d=direction(c);gross=d*(ep/p.plan.entry-1)*10000
            settled.append(dict(ci=p.ci,signal_ms=c.event.at,t=iso(p.at),exit=iso(q.at),free=iso(q.at+1),s=c.strategy,regime=d if c.event.variant=='B' else -d,entry=p.plan.entry,level=c.event.level,initial_stop=p.plan.stop,final_stop=p.stop,target=p.plan.target,exit_price=ep,gross=gross,net_bps=gross-cost,reason=reason,trails=p.trails,planned_risk_bps=abs(p.plan.entry-p.plan.stop)/p.plan.entry*10000))
        active=keep
        while ci<len(candidates) and candidates[ci].event.at<q.at:
            pending.append((ci,candidates[ci]));ci+=1
        keep=[]
        for i,c in pending:
            if q.at-c.event.at>entry_wait:reject(i,c,'ENTRY_EXPIRED');continue
            ctx=by_at.get(c.event.at)
            if ctx is None:reject(i,c,'MISSING_STRUCTURAL_CONTEXT');continue
            side=q.ask if direction(c)==1 else q.bid
            if not q.fresh or q.ambiguous or len(side)!=1:keep.append((i,c));continue
            plan=planned(c,q,ctx,cost)
            # First eligible quote fixes the result; don't search later prices for a favorable plan.
            if plan is None:reject(i,c,'INVALID_ENTRY_GEOMETRY');continue
            active.append(Open(i,c,plan,q.at,q.at+plan.horizon_minutes*M,plan.stop))
        pending=keep
    for i,c in pending:reject(i,c,'NO_ENTRY_QUOTE_BEFORE_DATA_END')
    for i in range(ci,len(candidates)):reject(i,candidates[i],'NO_ENTRY_QUOTE_BEFORE_DATA_END')
    unresolved=[dict(ci=p.ci,signal_ms=p.candidate.event.at,strategy=p.candidate.strategy,entry_ms=p.at,deadline_ms=p.deadline,reason='NO_SETTLED_EXIT_BEFORE_DATA_END') for p in active]
    return dict(raw_candidates=sorted(settled,key=lambda r:r['ci']),rejected=sorted(rejected,key=lambda r:r['ci']),unresolved=unresolved,scoreable=not unresolved,additional_cost_bps=cost,live_trading_authorized=False)

def read_rows(path):
    import json
    with Path(path).open() as f:
        next(f)
        for line in f:
            r=json.loads(line)
            if 'frame' in r:yield r

def filehash(path):
    import hashlib
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()

def run(root,candles_path,calendar_path,calendar_sha,review_path,review_sha,cost=5.,entry_wait=60000):
    import json,shutil,tempfile
    with tempfile.TemporaryDirectory() as d:
        snap=Path(d)/'reviewed.jsonl';shutil.copyfile(candles_path,snap)
        a=audit(snap,calendar_path,calendar_sha,review_path,review_sha)
        result=dict(kind='R97D_SHADOW1',audit=a,baseline='RECONSTRUCTED_NOT_R83',live_trading_authorized=False)
        if a['decision']!='OFFLINE_REPLAY_ELIGIBLE':return dict(result,decision='HOLD',raw_candidates=[],rejected=[],unresolved=[],scoreable=False)
        with snap.open() as f:h=json.loads(next(f))
        venue,symbol,contract,start,end=a['identity'];span=h['span_ms'];age=h['max_age_ms'];paired=h['paired']
        rebuilt=Path(d)/'rebuilt.jsonl';build(root,venue,symbol,contract,start,end,span,age,rebuilt)
        if filehash(rebuilt)!=a['candle_sha256']:raise ValueError('reviewed candle/tick regeneration mismatch')
        b,s=(open_stream(root,venue,symbol,contract,k) for k in ('bid','ask'))
        if paired:check_pairs(b,s,start,end,span)
        c=[Candidate(*x) for x in proposals(read_rows(snap))];ct=list(contexts(read_rows(snap)))
        data=simulate(c,ct,quotes(b.replay(start,end,span),s.replay(start,end,span),start,end,h['price_scale'],age,paired),cost,entry_wait)
        return dict(result,decision='SHADOW_LEDGER_ONLY',**{k:v for k,v in data.items() if k!='live_trading_authorized'})

if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','candles','calendar','calendar-sha','output'):p.add_argument('--'+k,required=True)
    p.add_argument('--review');p.add_argument('--review-sha');p.add_argument('--cost-bps',type=float,default=5.);p.add_argument('--entry-wait-ms',type=int,default=60000);a=p.parse_args()
    r=run(a.root,a.candles,a.calendar,a.calendar_sha,a.review,a.review_sha,a.cost_bps,a.entry_wait_ms)
    with Path(a.output).open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(r['decision'],len(r['raw_candidates']),len(r['unresolved']));raise SystemExit(2 if r['decision']=='HOLD' or not r['scoreable'] else 0)
