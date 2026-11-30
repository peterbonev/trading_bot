"""Replay accepted FIX observations through bounded event-driven diagnostics."""
from collections import deque
from pathlib import Path
import sqlite3,os,stat,sys
from events import Quote,Stream,Technical,ROOT
sys.path.insert(0,str(ROOT/'r142'))
from bridge import unpack,exact,timestamp
from protection import alert,tighten

class Orchestrator:
    def __init__(self):
        self.epoch=None;self.seq=0;self.streams={};self.tech={};self.hourly={};self.held=False
    def push(self,q):
        if self.held:raise ValueError('orchestrator held')
        try:
            q.validate()
            if self.epoch is None or q.epoch>self.epoch:
                self.epoch=q.epoch;self.seq=0;self.streams.clear();self.tech.clear();self.hourly.clear()
            if q.epoch!=self.epoch or q.sequence<=self.seq:raise ValueError('old epoch or sequence')
            if q.symbol not in self.streams:
                if len(self.streams)>=20:raise ValueError('symbol capacity')
                self.streams[q.symbol]=Stream(q.epoch,q.symbol);self.tech[q.symbol]=Technical();self.hourly[q.symbol]=deque(maxlen=20)
            rows=self.streams[q.symbol].push(q)
            nominations=self.tech[q.symbol].push(rows)
            for r in rows:
                if r['frame']=='H1':self.hourly[q.symbol].append(r)
            self.seq=q.sequence
            return dict(candles=rows,nominations=nominations,execution_enabled=False)
        except Exception:
            self.held=True;self.streams.clear();self.tech.clear();self.hourly.clear();raise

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
