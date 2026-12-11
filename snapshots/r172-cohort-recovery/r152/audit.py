"""Offline diagnostic evidence only. No command intents, order construction or transport."""
from dataclasses import asdict
import hashlib,json,os,sqlite3,stat
from pathlib import Path
from r149.service import Consumer
from r149.portfolio import integer,pair

def canonical(x):
    return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
def digest(x):return hashlib.sha256(canonical(x)).hexdigest()

class Observer(Consumer):
    """Fixture/replay consumer with bounded latest quote receipt observations."""
    def __init__(self):
        super().__init__();self.books={}
    def invalidate(self):
        super().invalidate();self.books.clear()
    def push(self,line):
        super().push(line)
        if line.startswith(b'W '):
            q=self.quotes[-1]
            self.books[q.symbol]={'epoch':q.epoch,'sequence':q.sequence,'at':q.at,'bid':q.bid,'ask':q.ask,'receipt':self.last_receipt}
    def snapshot(self,now):
        if type(now) is not int or now<0:raise ValueError('snapshot clock')
        if self.held or self.ends or set(self.active)!={'F','T'}:raise ValueError('inactive observation')
        if now<self.last_receipt:raise ValueError('snapshot before observation')
        p=self.portfolio
        return dict(kind='R152_OBSERVED_SNAPSHOT1',feed_epoch=self.active['F'],trade_epoch=self.active['T'],
            feed_sequence=self.high['F'],trade_sequence=self.high['T'],observed_ms=self.last_receipt,captured_ms=now,
            account=asdict(p.account) if p.account else None,
            exposures={k:asdict(v) for k,v in sorted(p.exposures.items())},
            orders={k:dict(asdict(v),state=v.state) for k,v in sorted(p.orders.items())},
            books={k:dict(v) for k,v in sorted(self.books.items())},
            inventory_complete=False,instrument_status_verified=False,execution_enabled=False)

def review(snapshot,decision,max_quote_age=2000,max_account_age=5000):
    """Review integrity and availability, not quantity sizing or order admission."""
    s=snapshot;d=decision;reasons=[]
    if s.get('kind')!='R152_OBSERVED_SNAPSHOT1' or s.get('execution_enabled') is not False or d.get('execution_enabled') is not False:raise ValueError('diagnostic boundary')
    symbol=d['symbol'];pair(symbol);b=s['books'].get(symbol);now=s['captured_ms']
    if (not b or d['epoch']!=s['feed_epoch'] or d['epoch']!=b['epoch'] or d['sequence']!=b['sequence'] or
        d['quote_ms']!=b['at'] or d['bid']!=b['bid'] or d['ask']!=b['ask'] or d['receipt_ms']!=b['receipt']):
        reasons.append('QUOTE_BINDING_MISMATCH')
    if not b or not 0<=now-b['receipt']<=max_quote_age:reasons.append('QUOTE_STALE')
    if not d['receipt_ms']<=d['decision_ms']<=now:reasons.append('DECISION_CLOCK_MISMATCH')
    a=s['account']
    if a is None:reasons.append('ACCOUNT_UNKNOWN')
    elif not 0<=now-a['receipt']<=max_account_age:reasons.append('ACCOUNT_STALE')
    if any(not 0<=now-e['receipt']<=max_account_age for e in s['exposures'].values()):reasons.append('EXPOSURE_STALE')
    if symbol not in s['exposures']:reasons.append('SYMBOL_EXPOSURE_UNKNOWN')
    if any(o['state'] not in ('FILLED','CANCELED','REJECTED') or o['leaves']!=0 for o in s['orders'].values()):reasons.append('ACTIVE_OR_UNKNOWN_ORDER')
    plan=d.get('plan')
    if not isinstance(plan,dict) or d.get('reason')!='SHADOW_PLAN':reasons.append('NO_SHADOW_PLAN')
    elif (plan.get('execution_enabled') is not False or plan.get('signal_ms')!=d['signal_ms'] or plan.get('quote_ms')!=d['quote_ms']):reasons.append('PLAN_BINDING_MISMATCH')
    return dict(kind='R152_REVIEW1',snapshot_sha256=digest(s),decision_sha256=digest(d),observation_checks_pass=not reasons,
        blockers=reasons+['INVENTORY_UNQUALIFIED','INSTRUMENT_STATUS_UNQUALIFIED','BROKER_PROTECTION_UNQUALIFIED'],
        risk_admission='HOLD',execution_enabled=False)

class Ledger:
    """Atomic append of diagnostic snapshot+decision+review, no dispatchable intent."""
    def __init__(self,root):
        self.root=Path(root);st=self.root.lstat()
        if not stat.S_ISDIR(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:raise ValueError('private directory')
        path=self.root/'diagnostics.sqlite'
        if not path.exists():
            fd=os.open(path,os.O_CREAT|os.O_EXCL|os.O_WRONLY|os.O_NOFOLLOW,0o600);os.close(fd)
        st=path.lstat()
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:raise ValueError('private ledger')
        self.db=sqlite3.connect(path,timeout=1,isolation_level=None)
        self.db.execute('PRAGMA journal_mode=DELETE');self.db.execute('PRAGMA synchronous=FULL')
        if self.db.execute('PRAGMA quick_check').fetchall()!=[('ok',)]:raise ValueError('ledger integrity')
        self.db.execute('CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY,payload BLOB NOT NULL,sha TEXT NOT NULL)')
    def close(self):self.db.close()
    def record(self,s,d):
        r=review(s,d)
        key=digest([s['feed_epoch'],s['trade_epoch'],d['symbol'],d['sequence'],d['signal_ms']])
        body=canonical(dict(snapshot=s,decision=d,review=r));sha=hashlib.sha256(body).hexdigest()
        if len(body)>8*1024*1024:raise ValueError('record bound')
        self.db.execute('BEGIN IMMEDIATE')
        try:
            old=self.db.execute('SELECT payload,sha FROM reviews WHERE id=?',(key,)).fetchone()
            if old is not None and old!=(body,sha):raise ValueError('diagnostic identity conflict')
            if old is None:self.db.execute('INSERT INTO reviews VALUES(?,?,?)',(key,body,sha))
            self.db.execute('COMMIT')
            return key,old is None
        except BaseException:self.db.execute('ROLLBACK');raise
    def read(self,key):
        row=self.db.execute('SELECT payload,sha FROM reviews WHERE id=?',(key,)).fetchone()
        if row is None:raise KeyError(key)
        body,sha=row
        if hashlib.sha256(body).hexdigest()!=sha:raise ValueError('digest mismatch')
        x=json.loads(body)
        s,d=x['snapshot'],x['decision']
        if digest([s['feed_epoch'],s['trade_epoch'],d['symbol'],d['sequence'],d['signal_ms']])!=key:raise ValueError('identity mismatch')
        if review(s,d)!=x['review']:raise ValueError('review mismatch')
        return x
