"""Replay accepted FIX observations through bounded event-driven diagnostics."""
from collections import deque
from pathlib import Path
import sqlite3,os,stat,sys
from events import Quote,Stream,Technical,ROOT
sys.path[:0]=[str(ROOT),str(ROOT/'r142')]
from bridge import unpack,exact,timestamp
from protection import alert,tighten
from forecast import Scheduler
from r97d.execution import Pivots,Context
from events import MINUTE,SCALE
from dataclasses import dataclass

@dataclass(frozen=True)
class ExposureEvidence:
    # Explicit caller-supplied offline observation; not proof of broker exposure.
    amount:int
    generation:int
    trade_online:bool
    feed_online:bool
    receipt_age_ms:int

class Orchestrator:
    def __init__(self,predictor=None):
        self.predictor=predictor;self.schedulers={}
        self.epoch=None;self.seq=0;self.streams={};self.tech={};self.hourly={};self.pivots={};self.positions={};self.held=False
    def register_fixture(self,p):
        p.validate()
        if self.held or p.epoch!=self.epoch or p.symbol not in self.streams or p.symbol in self.positions:raise ValueError('fixture position identity')
        if self.streams[p.symbol].last.at>p.opened:raise ValueError('retroactive fixture position')
        self.positions[p.symbol]=p
    def push(self,q,exposure=None,*,entry_blocked=True,tick=1000):
        if self.held:raise ValueError('orchestrator held')
        try:
            q.validate()
            invalidated=[]
            if self.epoch is None or q.epoch>self.epoch:
                invalidated=[dict(symbol=s,reason='HOLD_UNKNOWN',execution_enabled=False) for s in self.positions]
                self.positions.clear();self.pivots.clear();self.schedulers.clear()
                self.epoch=q.epoch;self.seq=0;self.streams.clear();self.tech.clear();self.hourly.clear()
            if q.epoch!=self.epoch or q.sequence<=self.seq:raise ValueError('old epoch or sequence')
            if q.symbol not in self.streams:
                if len(self.streams)>=20:raise ValueError('symbol capacity')
                self.streams[q.symbol]=Stream(q.epoch,q.symbol);self.tech[q.symbol]=Technical();self.hourly[q.symbol]=deque(maxlen=20);self.pivots[q.symbol]=Pivots(60*MINUTE)
                if self.predictor is not None:self.schedulers[q.symbol]=Scheduler(self.predictor)
            rows=self.streams[q.symbol].push(q)
            nominations=self.tech[q.symbol].push(rows)
            p=self.positions.get(q.symbol);alerts=invalidated
            # A pre-existing exit has priority over changing the trailing plan.
            def assess(plan):
                if exposure is None:return dict(reason='HOLD_UNKNOWN',price=None,execution_enabled=False)
                return alert(plan,q,observed_amount=exposure.amount,trade_generation=exposure.generation,trade_online=exposure.trade_online,feed_online=exposure.feed_online,receipt_age_ms=exposure.receipt_age_ms,max_age_ms=2000)
            a=assess(p) if p else None
            for r in rows:
                if r['frame']!='H1':continue
                self.hourly[q.symbol].append(r)
                if not r['full_window'] or not r['all_minutes_mid_observed'] or r['mid2'] is None:
                    self.pivots[q.symbol]=Pivots(60*MINUTE);continue
                vals=tuple(x/r['mid2_scale'] for x in r['mid2'])
                low,high=self.pivots[q.symbol].push(r['end_ms'],*vals)
                feature=self.tech[q.symbol].features['H1'].get(r['end_ms'])
                if p and a['reason']=='MONITOR' and feature is not None:
                    ctx=Context(r['end_ms'],(),low,high,feature.atr,feature.bb_sd,feature.close)
                    p=tighten(p,ctx,q.at,tick);self.positions[q.symbol]=p
            if p:
                if a['reason']=='MONITOR':a=assess(p)
                alerts.append(dict(a,symbol=q.symbol,stop=p.stop))
                # Alert is not a fill; retain plan until explicit observed flat or epoch reset.
                if a['reason']=='FLAT_OBSERVED':self.positions.pop(q.symbol,None)
            forecast_ready=False;forecast_failed=False
            if self.predictor is not None:
                # Optional offline fixture inference must not suppress exit diagnostics.
                try:
                    sc=self.schedulers[q.symbol];prior_failures=sc.failures;sc.push(rows)
                    forecast_failed=sc.failures>prior_failures
                    if nominations:
                        forecast_ready=all(sc.evidence(n['at'],q.at) is not None for n in nominations)
                except Exception:
                    forecast_failed=True;self.schedulers[q.symbol]=Scheduler(self.predictor)
            self.seq=q.sequence
            return dict(candles=rows,nominations=nominations,alerts=alerts,entry_blocked=entry_blocked,forecast_ready=forecast_ready,forecast_failed=forecast_failed,execution_enabled=False)
        except Exception:
            self.held=True;self.streams.clear();self.tech.clear();self.hourly.clear();self.pivots.clear();self.positions.clear();self.schedulers.clear();raise

def accepted(root):
    root=Path(root);st=root.lstat();file=root/'events.sqlite';fs=file.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError('private journal root')
    if not stat.S_ISREG(fs.st_mode) or fs.st_uid!=os.getuid() or fs.st_mode&0o077 or fs.st_nlink!=1:raise ValueError('private journal')
    db=sqlite3.connect(file.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        db.execute('BEGIN')
        if db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('integrity')
        for ep,seq,raw in db.execute("SELECT e.epoch,e.seq,e.payload FROM events e JOIN accepted_books a ON e.epoch=a.epoch AND e.seq=a.seq JOIN epochs g ON g.id=e.epoch WHERE g.channel='F' AND e.kind='W' ORDER BY e.epoch,e.seq"):
            f,groups=unpack(raw)
            if f[35]!='W' or int(f[34])!=seq or int(f[268])!=len(groups) or not 2<=len(groups)<=10:raise ValueError('snapshot metadata')
            b=[exact(g[270]) for g in groups if g[269]=='0'];a=[exact(g[270]) for g in groups if g[269]=='1']
            if not b or not a or len(b)+len(a)!=len(groups):raise ValueError('snapshot sides')
            for g in groups:exact(g[271])
            q=Quote(ep,seq,f[55],timestamp(f[52]),max(b),min(a));q.validate();yield q
    finally:db.close()

def replay(root):
    o=Orchestrator();counts={};n=0;nom=0
    for q in accepted(root):
        r=o.push(q);n+=1;nom+=len(r['nominations'])
        for b in r['candles']:counts[b['frame']]=counts.get(b['frame'],0)+1
    return dict(observations=n,completed_candles=counts,diagnostic_nominations=nom,market_coverage_verified=False,execution_enabled=False,online=False)
if __name__=='__main__':
    import json
    if len(sys.argv)!=2:sys.exit(2)
    print(json.dumps(replay(sys.argv[1]),sort_keys=True))
