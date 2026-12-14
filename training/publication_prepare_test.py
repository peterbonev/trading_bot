import os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import combined_execution_journal as c
from external_execution_head import HeadStore,Session
S=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic',account_alias='A',journal_id='prepare')
E=dict(seq=1,order_id=1,kind='INTENT',symbol='EURUSD',side='LONG',quantity='2')
class Prepare(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.j,self.h=Path(d.name)/'j',Path(d.name)/'h';self.old=c.create(self.j,S)
        with HeadStore(self.h,self.old[0],initialize=self.old):pass
        self.nxt,self.raw,_=c.proposed(self.old[0],self.old,E,[])
    def test_one_proposal_five_barriers_and_wire(self):
        before=self.j.read_bytes()
        with Session(self.j,self.h,S) as s:
            with patch.object(c,'proposed',wraps=c.proposed) as p,patch('os.fsync',wraps=os.fsync) as sync:
                self.assertEqual(s.append(E,[],self.nxt),self.nxt);self.assertEqual(p.call_count,1);self.assertEqual(sync.call_count,5)
        self.assertEqual(self.j.read_bytes(),before+self.raw)
        with Session(self.j,self.h,S) as s:self.assertEqual(s.store.committed,self.nxt)
    def test_mismatch_before_prepare(self):
        with Session(self.j,self.h,S) as s:
            with patch.object(s.store,'prepare',wraps=s.store.prepare) as p,self.assertRaises(ValueError):s.append(E,[],self.old)
            self.assertEqual(p.call_count,0);self.assertEqual(s.status()['sequence'],0)
    def test_mutated_after_prepare_refused(self):
        with Session(self.j,self.h,S) as s:
            e=dict(E);prepare=s.store.prepare
            def change(*args):prepare(*args);e['quantity']='3'
            before=self.j.read_bytes()
            with patch.object(s.store,'prepare',side_effect=change),self.assertRaises(ValueError):s.append(e,[],self.nxt)
            self.assertEqual(self.j.read_bytes(),before)
            with self.assertRaises(ValueError):s.status()
        with Session(self.j,self.h,S) as s:self.assertEqual(s.store.committed,self.old)
if __name__=='__main__':unittest.main()
