import copy, tempfile, unittest, os
from pathlib import Path
from unittest.mock import patch
from demo_position_reconciliation import pin
from combined_execution_journal import create as execution_create,proposed
from external_execution_head import HeadStore,Session
from scoped_execution_journal import scope_pin
from broker_execution_watermark import verify
from durable_protection_journal import binding,create,Journal,proposal,reconcile_snapshot

S=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic-ctrader',account_alias='A',journal_id='protection')
H='1'*64
class Tests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.root=Path(d.name)
        j,h=self.root/'execution',self.root/'execution.head';old=execution_create(j,S)
        with HeadStore(h,old[0],initialize=old):pass
        self.s=Session(j,h,S);self.addCleanup(self.s.close)
        events=[dict(seq=1,order_id=1,kind='INTENT',symbol='EURUSD',side='LONG',quantity='2'),dict(seq=2,order_id=1,kind='ACK_ACCEPT'),dict(seq=3,order_id=1,kind='FILL',fill_id=1,quantity='2',price='10')]
        rows=[]
        for i,e in enumerate(events,1):
            a=[dict(fill_id=1,position_id=5,kind='OPEN',quantity='2')] if i==3 else []
            old=self.s.append(e,a,proposed(scope_pin(S),old,e,a)[0]);rows.append(dict(event=e,allocations=a,source=dict(origin='LOCAL' if i==1 else 'BROKER',ordinal=i,evidence_sha256=H,native_order=None if i==1 else 'native-order',native_fill='native-fill' if i==3 else None)))
        self.m=dict(schema='CTRADER_EXECUTION_CAPTURE01',profile='ctrader',scope_sha256=scope_pin(S),native_account={'ctidTraderAccountId':'123'},capture_epoch='capture-A',snapshot_evidence_sha256=H,complete_reviewed=True,watermark=4,rows=rows,heads=list(old))
        self.w=verify(self.s,S,self.m,pin(self.m));self.roster=[dict(position_id=5,sl='9',tp='12')]
        self.p,self.ph=self.root/'amend',self.root/'amend.head';self.b=binding(self.s,self.w,pin(self.w),self.roster,pin(self.roster));create(self.p,self.ph,self.b)
    def open(self):return Journal(self.p,self.ph,self.s,self.w,pin(self.w),self.roster,pin(self.roster))
    def event(self,j,k='REQUEST',aid=1,sl='9.5',tp='13',revision=0):
        return dict(seq=j.ledger.sequence+1,position_id=5,amend_id=aid,kind=k,revision=revision,sl=sl,tp=tp,watermark=j.ledger.watermark+1,evidence_sha256=H)
    def add(self,j,*args,**kwargs):
        e=self.event(j,*args,**kwargs);return j.append(e,proposal(j.store.committed,e)[0])
    def test_mapping_profiles(self):
        self.assertEqual(self.w['watermark'],4);self.assertFalse(self.w['source_authenticated'])
        m=copy.deepcopy(self.m);m.update(profile='jforex',schema='JFOREX_EXECUTION_CAPTURE01',native_account={'accountId':'A'})
        self.assertEqual(verify(self.s,S,m,pin(m))['profile'],'jforex')
    def test_mapping_repin_mutations(self):
        for key,value in [('native_order','wrong'),('native_fill',None),('ordinal',2),('origin','LOCAL')]:
            m=copy.deepcopy(self.m);m['rows'][2]['source'][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):verify(self.s,S,m,pin(m))
        m=copy.deepcopy(self.m);m['rows'][2]['event']['price']='11'
        with self.assertRaises(ValueError):verify(self.s,S,m,pin(m))
        with self.assertRaises(ValueError):verify(self.s,S,self.m,'0'*64)
    def test_unknown_then_confirmed(self):
        with self.open() as j:
            self.add(j);self.add(j,'UNKNOWN');self.assertEqual(j.status()['positions'][5],('9','12',0));self.assertEqual(j.status()['unresolved'],[5])
        with self.open() as j:
            self.add(j,'CONFIRMED');self.assertEqual(j.status()['positions'][5],('9.5','13',1))
        with self.open() as j:self.assertEqual(j.status()['positions'][5],('9.5','13',1));self.assertEqual(j.status()['unresolved'],[])
    def test_rejection_preserves(self):
        with self.open() as j:self.add(j);self.add(j,'REJECTED');self.assertEqual(j.status()['positions'][5],('9','12',0))
    def test_invalid_confirmation_and_revision(self):
        with self.open() as j:
            self.add(j)
            with self.assertRaises(ValueError):self.add(j,'CONFIRMED',tp='14')
            with self.assertRaises(ValueError):j.status()
        with self.open() as j:
            self.assertEqual(j.status()['unresolved'],[5]);self.add(j,'CONFIRMED')
            with self.assertRaises(ValueError):self.add(j,aid=2,revision=0)
    def test_pending_recovery_and_sync_failure(self):
        with self.open() as j:
            old=j.store.committed;e=self.event(j);nxt=proposal(old,e)[0]
            # Persist a prepared successor with no journal record.
            j.store.prepare(old,nxt)
        with self.open() as j:
            self.assertEqual(j.status()['sequence'],0)
            sync=os.fsync;calls=0
            def fail(fd):
                nonlocal calls;calls+=1;sync(fd)
                if calls==3:raise OSError('injected journal sync')
            with patch('os.fsync',side_effect=fail),self.assertRaises(OSError):self.add(j)
            with self.assertRaises(ValueError):j.status()
        with self.open() as j:self.assertEqual(j.status()['unresolved'],[5]);self.assertEqual(j.status()['sequence'],1)
    def test_torn_tail_refused(self):
        with self.open() as j:
            e=self.event(j);nxt,raw=proposal(j.store.committed,e);j.store.prepare(j.store.committed,nxt)
        with self.p.open('ab') as f:f.write(raw[:-1])
        before=self.p.read_bytes(),self.ph.read_bytes()
        with self.assertRaises(ValueError):self.open()
        self.assertEqual(before,(self.p.read_bytes(),self.ph.read_bytes()))
    def test_stale_execution_checkpoint(self):
        with self.open() as j:
            e=dict(seq=4,order_id=2,kind='INTENT',symbol='EURUSD',side='SHORT',quantity='1');old=self.s.store.committed;self.s.append(e,[],proposed(scope_pin(S),old,e,[])[0])
            with self.assertRaises(ValueError):j.status()
        with self.assertRaises(ValueError):self.open()
    def test_snapshot_reconciliation(self):
        with self.open() as j:
            self.add(j);self.add(j,'CONFIRMED');st=j.status();s=self.s.status();base=dict(environment='demo',broker=S['broker'],account_alias='A',journal_id='protection',scope_sha256=scope_pin(S),journal_head=s['head'],allocation_head=s['allocation_head'],sequence=s['sequence'],watermark=st['watermark'],observed_ms=1000,complete=True,positions=[dict(position_id=5,symbol='EURUSD',side='LONG',quantity='2',entry='10',sl='9.5',tp='13')])
            a=dict(copy.deepcopy(base),schema='TBPROTECTIONREVIEW01');o=dict(copy.deepcopy(base),schema='TBEXECINVENTORY01')
            review=dict(schema='TBPROTECTIONSNAPSHOTREVIEW01',scope_sha256=scope_pin(S),execution_heads=self.b['execution_heads'],protection_heads=st['heads'],account_pin=self.b['account_pin'],capture_epoch=self.b['capture_epoch'],watermark=st['watermark'],expected_sha256=pin(a),observed_sha256=pin(o),snapshot_evidence_sha256=H)
            self.assertTrue(reconcile_snapshot(j,S,a,o,review,pin(review),1100,500)['inventory_matches'])
            o['positions'][0]['sl']='9';review['observed_sha256']=pin(o)
            self.assertFalse(reconcile_snapshot(j,S,a,o,review,pin(review),1100,500)['inventory_matches'])
if __name__=='__main__':unittest.main()
