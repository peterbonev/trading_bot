import copy, tempfile, unittest
from pathlib import Path
from combined_execution_journal import create, proposed
from external_execution_head import HeadStore, Session
from demo_position_reconciliation import pin
from execution_reconciliation import reconcile
from scoped_execution_journal import scope_pin

S=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic',account_alias='A',journal_id='recon')
class Reconciliation(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.j,self.h=Path(d.name)/'j',Path(d.name)/'h';old=create(self.j,S)
        with HeadStore(self.h,old[0],initialize=old):pass
        with Session(self.j,self.h,S) as s:
            self.order(s,1,'LONG','3',[(1,'1','10',[(10,'OPEN','1')]),(2,'2','13',[(10,'OPEN','2')])])
            self.order(s,2,'SHORT','1',[(3,'1','15',[(10,'CLOSE','1')])])
        self.s=Session(self.j,self.h,S);self.addCleanup(self.s.close)
        self.refresh()
    def add(self,s,oid,kind,rows=(),**kwargs):
        old=s.store.committed;e=dict(seq=s.status()['sequence']+1,order_id=oid,kind=kind,**kwargs)
        rows=list(rows);s.append(e,rows,proposed(scope_pin(S),old,e,rows)[0])
    def order(self,s,oid,side,qty,fills):
        self.add(s,oid,'INTENT',symbol='EURUSD',side=side,quantity=qty);self.add(s,oid,'ACK_ACCEPT')
        for fid,q,p,alloc in fills:self.add(s,oid,'FILL',[dict(fill_id=fid,position_id=pid,kind=k,quantity=v) for pid,k,v in alloc],fill_id=fid,quantity=q,price=p)
    def refresh(self):
        st=self.s.status();base=dict(environment='demo',broker='synthetic',account_alias='A',journal_id='recon',scope_sha256=scope_pin(S),journal_head=st['head'],allocation_head=st['allocation_head'],sequence=st['sequence'],watermark=12345,observed_ms=1000,complete=True,positions=[dict(position_id=10,symbol='EURUSD',side='LONG',quantity='2',entry='12',sl='9',tp='16')])
        self.expected=dict(copy.deepcopy(base),schema='TBPROTECTIONREVIEW01');self.observed=dict(copy.deepcopy(base),schema='TBEXECINVENTORY01')
    def run_check(self):
        return reconcile(self.s,S,self.expected,self.observed,dict(expected=pin(self.expected),observed=pin(self.observed)),1100,500)
    def test_exact_recovered_position(self):
        r=self.run_check();self.assertEqual(r['status'],'MATCH_DIAGNOSTIC_ONLY');self.assertFalse(r['order_authorized']);self.assertFalse(r['source_authenticated'])
    def test_missing_extra(self):
        self.observed['positions'][0]['position_id']=11;r=self.run_check();self.assertEqual((r['missing'],r['unexpected']),([10],[11]))
    def test_quantity_and_entry(self):
        self.observed['positions'][0].update(quantity='1',entry='12.01');self.assertEqual(self.run_check()['mismatched'],[10])
    def test_protection_mismatch_and_absence(self):
        self.observed['positions'][0].update(sl='8',tp=None);r=self.run_check();self.assertEqual((r['protection_mismatched'],r['unprotected']),([10],[10]))
    def test_reviewed_wrong_basis(self):
        self.expected['positions'][0]['entry']='12.01'
        with self.assertRaises(ValueError):self.run_check()
    def test_repin_invalid_scope_heads_freshness(self):
        for key,value in [('broker','wrong'),('journal_head','0'*64),('allocation_head','0'*64),('sequence',0),('watermark',1),('observed_ms',500),('complete',False)]:
            old=self.observed[key];self.observed[key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):self.run_check()
            self.observed[key]=old
    def test_unresolved_order(self):
        self.add(self.s,3,'INTENT',symbol='EURUSD',side='LONG',quantity='1');self.refresh()
        r=self.run_check();self.assertEqual(r['unresolved'],[3]);self.assertEqual(r['status'],'HOLD_MISMATCH')
    def test_bad_external_pin(self):
        with self.assertRaises(ValueError):reconcile(self.s,S,self.expected,self.observed,dict(expected='0'*64,observed=pin(self.observed)),1100,500)
    def test_missing_reviewed_protection(self):
        self.expected['positions'][0]['sl']=None
        with self.assertRaises(ValueError):self.run_check()
if __name__=='__main__':unittest.main()
