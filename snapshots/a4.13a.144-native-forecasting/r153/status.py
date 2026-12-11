"""Read-only instrument status and fixture inventory evidence. No executable authority."""
from r152.audit import Observer,digest
from r149.portfolio import integer,pair

class StatusObserver(Observer):
    def __init__(self):
        super().__init__();self.status={};self.status_events=[];self.final_fixture_observation=None
    def invalidate(self):
        super().invalidate();self.status.clear()
    def push(self,line):
        try:
            if line.startswith(b'AI '):
                if self.held or self.ends or len(line)>481 or not line.endswith(b'\n'):raise ValueError('status frame')
                f=line[:-1].decode('ascii').split(' ')
                if len(f)!=6:raise ValueError('status arity')
                _,ep,seq,symbol,state,receipt=f
                ep,seq,receipt=integer(ep,1),integer(seq,1),integer(receipt)
                pair(symbol)
                if self.active.get('F')!=ep or seq<=self.high['F'] or receipt<self.last_receipt or state not in ('1','2'):raise ValueError('status evidence')
                if len(self.status_events)>=100000 or (symbol not in self.status and len(self.status)>=10000):raise ValueError('status capacity')
                previous=self.status.get(symbol)
                self.status[symbol]=dict(epoch=ep,sequence=seq,status=state,receipt=receipt)
                self.status_events.append((ep,seq,symbol,state,receipt))
                self.high['F']=seq;self.last_receipt=receipt
                if state!='1' or previous is None or previous['status']!='1':
                    self.books.pop(symbol,None)
                    # Invalidate price-dependent history and local protection plans.
                    # Retain observed portfolio evidence, not presumed flatness.
                    if symbol in self.o.positions:
                        self.alerts.append(dict(symbol=symbol,reason='HOLD_UNKNOWN',execution_enabled=False))
                        self.o.positions.pop(symbol)
                    for m in (self.o.streams,self.o.tech,self.o.hourly,self.o.pivots,self.o.schedulers):m.pop(symbol,None)
                return
            if line.startswith(b'W '):
                fields=line.decode('ascii').split(' ')
                symbol=fields[3]
                st=self.status.get(symbol)
                if st is None or st['status']!='1' or st['epoch']!=self.active.get('F'):raise ValueError('quote without current status')
            if line.startswith(b'END ') and set(self.active)=={'F','T'} and not self.held and not self.ends:
                self.final_fixture_observation=self.snapshot(self.last_receipt)
            super().push(line)
        except Exception:
            self.held=True;self.active.clear();self.invalidate();raise
    def snapshot(self,now):
        out=super().snapshot(now)
        out['instrument_status']={k:dict(v) for k,v in sorted(self.status.items())}
        # An observation is not a broker-certified trading permission.
        out['instrument_status_verified']=False
        return out

def compare_fixture(snapshot,expected):
    """Compare with independent expected synthetic inventory. Never certify real inventory."""
    if snapshot.get('execution_enabled') is not False or snapshot.get('inventory_complete') is not False:raise ValueError('observation boundary')
    if expected.get('kind')!='R153_SYNTHETIC_EXPECTATION1' or expected.get('execution_enabled') is not False:raise ValueError('fixture only')
    if (snapshot['feed_epoch'],snapshot['trade_epoch'])!=(expected['feed_epoch'],expected['trade_epoch']):raise ValueError('fixture epoch')
    diffs=[]
    actual=snapshot['account'];want=expected['account']
    fields=('currency','equity','margin','leverage')
    if actual is None or {k:actual[k] for k in fields}!=want:diffs.append('ACCOUNT_MISMATCH')
    for section,fields in (('exposures',('amount','price')),('orders',('pair','status','side','cumulative','leaves','average','retry','state')),('instrument_status',('status',))):
        got=snapshot[section];target=expected[section]
        for k in sorted(set(target)-set(got)):diffs.append(section+':MISSING:'+k)
        for k in sorted(set(got)-set(target)):diffs.append(section+':UNEXPECTED:'+k)
        for k in sorted(set(target)&set(got)):
            if {f:got[k][f] for f in fields}!=target[k]:diffs.append(section+':MISMATCH:'+k)
    return dict(kind='R153_FIXTURE_COMPARISON1',snapshot_sha256=digest(snapshot),expected_sha256=digest(expected),differences=diffs,fixture_match=not diffs,inventory_complete=False,execution_enabled=False)
