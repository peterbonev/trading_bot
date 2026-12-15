import copy,tempfile,unittest
from pathlib import Path
from combined_execution_journal import create as execution_create,proposed
from external_execution_head import HeadStore,Session
from demo_position_reconciliation import pin
from scoped_execution_journal import scope_pin
from broker_execution_watermark import verify
from durable_protection_journal import Journal,binding,create,proposal,reconcile_snapshot
from protection_checkpoint_migration import plan,initialize,publish_transition,load_transition

S=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic',account_alias='A',journal_id='migration')
H='1'*64
class Tests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.root=Path(d.name)
        self.j,self.h=self.root/'execution',self.root/'head';old=execution_create(self.j,S)
        with HeadStore(self.h,old[0],initialize=old):pass
        self.s=Session(self.j,self.h,S);self.addCleanup(self.s.close)
        self.rows=[];self.order(1,'LONG','2',5,'OPEN',1)
        self.old=self.manifest(4);self.ow=verify(self.s,S,self.old,pin(self.old));self.roster=[dict(position_id=5,sl='9',tp='12')]
        self.paths=(self.root/'protection',self.root/'protection.head');create(*self.paths,binding(self.s,self.ow,pin(self.ow),self.roster,pin(self.roster)))
    def order(self,oid,side,qty,pid,kind,ordinal):
        for k,event in enumerate([dict(kind='INTENT',symbol='EURUSD',side=side,quantity=qty),dict(kind='ACK_ACCEPT'),dict(kind='FILL',fill_id=oid,quantity=qty,price='10')]):
            e=dict(event,seq=len(self.rows)+1,order_id=oid)
            a=[dict(fill_id=oid,position_id=pid,kind=kind,quantity=qty)] if k==2 else []
            self.s.append(e,a,proposed(scope_pin(S),self.s.store.committed,e,a)[0]);self.rows.append(dict(event=e,allocations=a,source=dict(origin='LOCAL' if k==0 else 'BROKER',ordinal=ordinal+k,evidence_sha256=H,native_order=None if k==0 else str(oid),native_fill=str(oid) if k==2 else None)))
    def manifest(self,watermark):
        return dict(schema='CTRADER_EXECUTION_CAPTURE01',profile='ctrader',scope_sha256=scope_pin(S),native_account={'ctidTraderAccountId':'123'},capture_epoch='epoch',snapshot_evidence_sha256=H,complete_reviewed=True,watermark=watermark,rows=copy.deepcopy(self.rows),heads=list(self.s.store.committed))
    def amend(self,j,kind,aid=1,revision=0,sl='9.5',tp='13'):
        e=dict(seq=j.ledger.sequence+1,position_id=5,amend_id=aid,kind=kind,revision=revision,sl=sl,tp=tp,watermark=j.ledger.watermark+1,evidence_sha256=H)
        j.append(e,proposal(j.store.committed,e)[0])
    def advance(self,mode='CONFIRMED',close='1',ordinal=7):
        with Journal(*self.paths,self.s,self.ow,pin(self.ow),self.roster,pin(self.roster)) as j:
            self.amend(j,'REQUEST');self.amend(j,mode);self.old_heads=list(j.store.committed)
        self.order(2,'SHORT',close,5,'CLOSE',ordinal);self.order(3,'LONG','1',8,'OPEN',ordinal+3)
        self.new=self.manifest(ordinal+6);self.nw=verify(self.s,S,self.new,pin(self.new));self.new_roster=[dict(position_id=8,sl='8',tp='14')]
        if close!='2':self.new_roster.insert(0,dict(position_id=5,sl='9.5' if mode=='CONFIRMED' else '9',tp='13' if mode=='CONFIRMED' else '12'))
    def review(self):
        return dict(schema='TBPROTECTIONMIGRATIONREVIEW01',old_mapping=pin(self.old),new_mapping=pin(self.new),old_roster=pin(self.roster),new_roster=pin(self.new_roster),old_protection_heads=self.old_heads,old_migration=None,interval_evidence_sha256=H,interval_reviewed=True)
    def migrate(self,review=None):
        r=self.review() if review is None else review
        return plan(self.s,S,self.old,self.new,self.roster,self.new_roster,self.paths,r,pin(r))
    def successor(self,m):
        b=binding(self.s,self.nw,pin(self.nw),self.new_roster,pin(self.new_roster));b,_,_=initialize(b,self.new_roster,m,pin(m));paths=(self.root/'next',self.root/'next.head');create(*paths,b);return paths
    def open_next(self,paths,m):
        return Journal(*paths,self.s,self.nw,pin(self.nw),self.new_roster,pin(self.new_roster),migration=m,trusted_migration=pin(m))
    def test_partial_close_reopen_revision_and_duplicate(self):
        self.advance();self.s.close();self.s=Session(self.j,self.h,S);self.addCleanup(self.s.close)
        m=self.migrate();paths=self.successor(m)
        with self.open_next(paths,m) as j:
            self.assertEqual(j.status()['positions'],{5:('9.5','13',1),8:('8','14',0)})
            self.amend(j,'REQUEST',aid=2,revision=1,sl='9.6',tp='14');self.amend(j,'CONFIRMED',aid=2,revision=1,sl='9.6',tp='14')
        with self.open_next(paths,m) as j:
            self.assertEqual(j.status()['positions'][5],('9.6','14',2))
            with self.assertRaises(ValueError):self.amend(j,'REQUEST',aid=1,revision=2,sl='9.7',tp='14')
        with self.open_next(paths,m) as j:self.assertEqual(j.status()['positions'][5],('9.6','14',2))
    def test_closed_position_removed(self):
        self.advance(close='2');m=self.migrate();paths=self.successor(m)
        with self.open_next(paths,m) as j:self.assertEqual(j.status()['positions'],{8:('8','14',0)});self.assertEqual(j.ledger.used,{1})
    def test_unknown_refused(self):
        self.advance(mode='UNKNOWN')
        with self.assertRaises(ValueError):self.migrate()
    def test_overlapping_watermark_refused(self):
        self.advance(ordinal=6)
        with self.assertRaises(ValueError):self.migrate()
    def test_source_prefix_repin_refused(self):
        self.advance();self.new['rows'][1]['source']['evidence_sha256']='2'*64
        with self.assertRaises(ValueError):self.migrate()
    def test_changed_protection_refused(self):
        self.advance();self.new_roster[0]['sl']='9.4'
        with self.assertRaises(ValueError):self.migrate()
    def test_stale_protection_head_refused(self):
        self.advance();r=self.review();r['old_protection_heads']=['0'*64,'1'*64]
        with self.assertRaises(ValueError):self.migrate(r)
    def test_reconcile_migrated(self):
        self.advance();m=self.migrate();paths=self.successor(m)
        with self.open_next(paths,m) as j:
            s=self.s.status();st=j.status();base=dict(environment='demo',broker='synthetic',account_alias='A',journal_id='migration',scope_sha256=scope_pin(S),journal_head=s['head'],allocation_head=s['allocation_head'],sequence=s['sequence'],watermark=st['watermark'],observed_ms=1000,complete=True,positions=[dict(position_id=r['position_id'],symbol='EURUSD',side='LONG',quantity='1',entry='10',sl=r['sl'],tp=r['tp']) for r in self.new_roster])
            a=dict(copy.deepcopy(base),schema='TBPROTECTIONREVIEW01');o=dict(copy.deepcopy(base),schema='TBEXECINVENTORY01')
            review=dict(schema='TBPROTECTIONSNAPSHOTREVIEW01',scope_sha256=scope_pin(S),execution_heads=j.b['execution_heads'],protection_heads=st['heads'],account_pin=j.b['account_pin'],capture_epoch=j.b['capture_epoch'],watermark=st['watermark'],expected_sha256=pin(a),observed_sha256=pin(o),snapshot_evidence_sha256=H)
            self.assertTrue(reconcile_snapshot(j,S,a,o,review,pin(review),1100,500)['inventory_matches'])
            o['positions'][0]['sl']='9';review['observed_sha256']=pin(o)
            self.assertFalse(reconcile_snapshot(j,S,a,o,review,pin(review),1100,500)['inventory_matches'])
    def test_pending_predecessor_refused_without_mutation(self):
        self.advance();from durable_protection_journal import genesis
        b=binding(__import__('protection_checkpoint_migration')._historical(S,self.old['rows']),self.ow,pin(self.ow),self.roster,pin(self.roster))
        with HeadStore(self.paths[1],genesis(b)[0]) as h:h.prepare(tuple(self.old_heads),('2'*64,'3'*64))
        before=self.paths[1].read_bytes()
        with self.assertRaises(ValueError):self.migrate()
        self.assertEqual(before,self.paths[1].read_bytes())
    def test_durable_transition_and_pin(self):
        self.advance();m=self.migrate();path=self.root/'transition.json';p=pin(m)
        publish_transition(path,m,p);self.assertEqual(load_transition(path,p),m)
        with self.assertRaises(FileExistsError):publish_transition(path,m,p)
        with self.assertRaises(ValueError):load_transition(path,'0'*64)
        path.write_bytes(path.read_bytes()+b' ')
        with self.assertRaises(ValueError):load_transition(path,p)
    def test_second_migration_retains_revisions_and_ids(self):
        self.advance();m=self.migrate();paths=self.successor(m)
        with self.open_next(paths,m) as j:
            self.amend(j,'REQUEST',aid=2,revision=1,sl='9.6',tp='14');self.amend(j,'CONFIRMED',aid=2,revision=1,sl='9.6',tp='14');heads=list(j.store.committed)
        self.order(4,'LONG','1',9,'OPEN',16);latest=self.manifest(19)
        roster=[dict(position_id=5,sl='9.6',tp='14'),dict(position_id=8,sl='8',tp='14'),dict(position_id=9,sl='8',tp='14')]
        r=dict(schema='TBPROTECTIONMIGRATIONREVIEW01',old_mapping=pin(self.new),new_mapping=pin(latest),old_roster=pin(self.new_roster),new_roster=pin(roster),old_protection_heads=heads,old_migration=pin(m),interval_evidence_sha256=H,interval_reviewed=True)
        m2=plan(self.s,S,self.new,latest,self.new_roster,roster,paths,r,pin(r),old_migration=m,trusted_old_migration=pin(m))
        w=verify(self.s,S,latest,pin(latest));b,_,_=initialize(binding(self.s,w,pin(w),roster,pin(roster)),roster,m2,pin(m2));p2=(self.root/'third',self.root/'third.head');create(*p2,b)
        with Journal(*p2,self.s,w,pin(w),roster,pin(roster),migration=m2,trusted_migration=pin(m2)) as j:
            self.assertEqual(j.status()['positions'][5],('9.6','14',2));self.assertEqual(j.ledger.used,{1,2})
if __name__=='__main__':unittest.main()
