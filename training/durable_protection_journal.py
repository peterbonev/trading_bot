"""Reviewed SL/TP amendment evidence, fixed execution checkpoint, Linux offline only."""
import fcntl, json, os, stat
from pathlib import Path
from demo_execution_journal import canonical, LIMIT
from demo_position_reconciliation import need, pin, uint, price
from scoped_execution_journal import head_valid
from external_execution_head import HeadStore


def binding(session, watermark, trusted_watermark, roster, trusted_roster):
    s=session.status();h=s['scope_sha256'];heads=list(session.store.committed)
    need(type(watermark) is dict and pin(watermark)==trusted_watermark and watermark['schema']=='TBBROKERWATERMARKREVIEW01' and
         watermark['scope_sha256']==h and watermark['heads']==heads and watermark['sequence']==s['sequence'] and
         uint(watermark['watermark']) and head_valid(watermark['mapping_sha256']) and
         watermark['source_authenticated'] is False,'watermark binding')
    need(type(roster) is list and pin(roster)==trusted_roster,'baseline pin')
    seen=set()
    for r in roster:
        need(type(r) is dict and set(r)=={'position_id','sl','tp'} and uint(r['position_id']) and
             r['position_id'] not in seen,'baseline position');seen.add(r['position_id']);price(r['sl']);price(r['tp'])
    need(seen==set(s['positions']),'baseline must match execution inventory')
    b=dict(schema='TBPROTECTIONBIND01',scope_sha256=h,execution_heads=heads,sequence=s['sequence'],
           mapping_sha256=watermark['mapping_sha256'],watermark_review_sha256=trusted_watermark,
           account_pin=watermark['account_pin'],capture_epoch=watermark['capture_epoch'],
           initial_watermark=watermark['watermark'],roster_sha256=trusted_roster)
    return b


def genesis(b):
    return pin(b),pin(dict(schema='TBPROTECTIONEVIDENCE01',binding=pin(b)))


def proposal(heads,e):
    need(type(e) is dict and len(canonical(e))<=LIMIT,'amendment record size')
    nxt=pin(dict(previous=heads[0],event=e)),pin(dict(previous=heads[1],evidence=e['evidence_sha256'],sequence=e['seq'],head=heads[0]))
    raw=canonical(dict(event=e,heads=list(nxt)))+b'\n';need(len(raw)<=2*LIMIT,'record limit')
    return nxt,raw


class Ledger:
    def __init__(self,b,roster):
        self.positions={r['position_id']:(r['sl'],r['tp'],0) for r in roster};self.pending={};self.used=set()
        self.sequence=0;self.watermark=b['initial_watermark']
    def advance(self,e):
        need(set(e)=={'seq','position_id','amend_id','kind','revision','sl','tp','watermark','evidence_sha256'} and
             uint(e['seq']) and e['seq']==self.sequence+1 and uint(e['position_id']) and uint(e['amend_id']) and
             type(e['revision']) is int and e['revision']>=0 and uint(e['watermark']) and
             e['watermark']>self.watermark and head_valid(e['evidence_sha256']),'amendment fields/order')
        pid,aid,k=e['position_id'],e['amend_id'],e['kind'];cur=self.positions.get(pid)
        need(cur is not None and e['revision']==cur[2],'position or revision mismatch')
        price(e['sl']);price(e['tp']);values=(e['sl'],e['tp']);pending=self.pending.get(pid)
        if k=='REQUEST':
            need(pending is None and aid not in self.used and tuple(map(price,values))!=tuple(map(price,cur[:2])),'pending/duplicate/noop request')
            self.pending[pid]=(aid,values,False);self.used.add(aid)
        else:
            need(pending is not None and pending[0]==aid and tuple(map(price,pending[1]))==tuple(map(price,values)),'unmatched confirmation')
            if k=='UNKNOWN':
                need(not pending[2],'duplicate unknown');self.pending[pid]=(aid,pending[1],True)
            elif k in ('CONFIRMED','REJECTED'):
                if k=='CONFIRMED':
                    need(cur[2]<2**64-1,'revision overflow');self.positions[pid]=(*pending[1],cur[2]+1)
                del self.pending[pid]
            else:raise ValueError('amendment event kind')
        self.sequence=e['seq'];self.watermark=e['watermark']


def create(path,head_path,b):
    path=Path(path);heads=genesis(b)
    with path.open('xb',buffering=0) as f:
        raw=canonical(b)+b'\n';need(f.write(raw)==len(raw),'short baseline write');os.fsync(f.fileno())
    fd=os.open(path.parent,os.O_RDONLY|os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
    with HeadStore(head_path,heads[0],initialize=heads):pass
    return heads


class Journal:
    """One fixed execution scope. Caller retains reviewed successor independently."""
    def __init__(self,path,head_path,session,watermark,trusted_watermark,roster,trusted_roster,*,
                 migration=None,trusted_migration=None,expected_heads=None):
        self.session=session;self.b=binding(session,watermark,trusted_watermark,roster,trusted_roster)
        need((migration is None)==(trusted_migration is None),'migration pin required')
        revisions,used={},set()
        if migration is not None:
            from protection_checkpoint_migration import initialize
            self.b,revisions,used=initialize(self.b,roster,migration,trusted_migration)
        self.ledger=Ledger(self.b,roster)
        self.ledger.positions={pid:(sl,tp,revisions.get(pid,0)) for pid,(sl,tp,_) in self.ledger.positions.items()}
        self.ledger.used=used
        self.store=HeadStore(head_path,genesis(self.b)[0]);self.f=None;self.poisoned=True
        try:
            old,nxt=self.store.committed,self.store.pending
            if expected_heads is not None:
                need(old==expected_heads and nxt is None,'unreviewed or pending predecessor head')
            heads=genesis(self.b);reached=heads==old;recovered=False
            fd=os.open(path,os.O_RDWR|os.O_NOFOLLOW|os.O_NONBLOCK);self.f=os.fdopen(fd,'r+b',buffering=0)
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);need(stat.S_ISREG(os.fstat(fd).st_mode),'journal type')
            with os.fdopen(os.dup(fd),'rb',buffering=65536) as reader:
                need(reader.readline(2*LIMIT+1)==canonical(self.b)+b'\n','baseline mismatch')
                while raw:=reader.readline(2*LIMIT+1):
                    need(len(raw)<=2*LIMIT and raw.endswith(b'\n'),'torn amendment')
                    row=json.loads(raw);e=row['event'];next_heads,expected=proposal(heads,e)
                    need(raw==expected,'record integrity')
                    if reached:
                        need(not recovered and next_heads==nxt,'unreviewed amendment tail');recovered=True
                    self.ledger.advance(e);heads=next_heads
                    if heads==old:reached=True
            need(reached,'missing committed prefix');self.end=self.f.tell()
            if recovered:os.fsync(fd)
            if nxt is not None:self.store.resolve(old,nxt,appended=recovered)
            self.poisoned=False
        except BaseException:self.close();raise
    def __enter__(self):return self
    def __exit__(self,*args):self.close()
    def close(self):
        if self.f is not None:self.f.close();self.f=None
        self.store.close();self.poisoned=True
    def ready(self):
        need(not self.poisoned and self.f is not None and os.fstat(self.f.fileno()).st_size==self.end,'poisoned amendment journal')
        s=self.session.status();need([s['head'],s['allocation_head']]==self.b['execution_heads'] and s['sequence']==self.b['sequence'],'execution checkpoint changed')
    def append(self,e,reviewed):
        self.ready();old=self.store.committed;nxt,raw=proposal(old,e);need(nxt==reviewed,'reviewed successor mismatch')
        self.poisoned=True;self.ledger.advance(e);self.store.prepare(old,nxt)
        self.f.seek(self.end);need(self.f.write(raw)==len(raw),'short amendment write');os.fsync(self.f.fileno());self.end+=len(raw)
        self.store.resolve(old,nxt,appended=True);self.poisoned=False;return nxt
    def status(self):
        self.ready();return dict(schema='TBPROTECTIONSTATUS01',heads=list(self.store.committed),sequence=self.ledger.sequence,
          watermark=self.ledger.watermark,positions=self.ledger.positions.copy(),unresolved=sorted(self.ledger.pending),
          source_authenticated=False,execution_qualified=False,order_authorized=False,production_qualified=False)


def reconcile_snapshot(journal,scope,expected,observed,review,trusted_review,now_ms,max_age_ms):
    """Final snapshot review must independently bind both heads and source evidence."""
    from execution_reconciliation import reconcile
    from demo_position_reconciliation import inventory
    st=journal.status();b=journal.b
    need(type(review) is dict and pin(review)==trusted_review and
         set(review)=={'schema','scope_sha256','execution_heads','protection_heads','account_pin',
                       'capture_epoch','watermark','expected_sha256','observed_sha256','snapshot_evidence_sha256'} and
         review['schema']=='TBPROTECTIONSNAPSHOTREVIEW01' and review['scope_sha256']==b['scope_sha256'] and
         review['execution_heads']==b['execution_heads'] and review['protection_heads']==st['heads'] and
         review['account_pin']==b['account_pin'] and review['capture_epoch']==b['capture_epoch'] and
         review['watermark']==st['watermark']==expected['watermark']==observed['watermark'] and
         review['expected_sha256']==pin(expected) and review['observed_sha256']==pin(observed) and
         head_valid(review['snapshot_evidence_sha256']),'final snapshot review')
    a=inventory(expected['positions']);need(set(a)==set(st['positions']),'protection inventory mismatch')
    for k,(sl,tp,_) in st['positions'].items():need(a[k][4:]==(price(sl),price(tp)),'reviewed protection differs from durable state')
    r=reconcile(journal.session,scope,expected,observed,dict(expected=review['expected_sha256'],observed=review['observed_sha256']),now_ms,max_age_ms)
    r['protection_heads']=st['heads'];r['snapshot_review_sha256']=trusted_review;r['unresolved_amendments']=st['unresolved']
    if st['unresolved']:r['status']='HOLD_MISMATCH';r['inventory_matches']=False
    return r
