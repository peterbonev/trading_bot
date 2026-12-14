import tempfile
import unittest
from pathlib import Path
from demo_execution_journal import append, replay, GENESIS

class Journal(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)/'journal';self.p.touch();self.head=GENESIS
    def event(self,kind,**kw):
        seq=replay(self.p,self.head).seq+1
        return dict(seq=seq,order_id=1,kind=kind,**kw)
    def add(self,kind,**kw):
        r=append(self.p,self.head,self.event(kind,**kw));self.head=r['head'];return r
    def intent(self):return self.add('INTENT',quantity='2',symbol='XAUUSD',side='LONG')
    def fill(self,q='1',fid=1):return self.add('FILL',fill_id=fid,quantity=q,price='100.01')
    def accepted(self):self.intent();self.add('ACK_ACCEPT')
    def test_partial_full(self):
        self.accepted();self.assertEqual(self.fill()['orders'][0]['status'],'PARTIAL');r=self.fill('1',2)
        self.assertEqual(r['orders'][0]['notional'],'200.02');self.assertEqual(r['unresolved'],[]);self.assertFalse(r['order_authorized'])
        self.assertEqual(replay(self.p,self.head).result(),r)
    def test_unknown_fill(self):
        self.intent();self.add('ACK_UNKNOWN');self.assertEqual(self.fill()['unresolved'],[1]);self.assertEqual(self.add('ACK_ACCEPT')['orders'][0]['status'],'PARTIAL')
    def test_reject_after_fill(self):
        self.intent();self.add('ACK_UNKNOWN');self.fill()
        with self.assertRaises(ValueError):self.add('ACK_REJECT')
    def test_cancel_partial(self):
        self.accepted();self.fill();r=self.add('CANCEL_CONFIRMED');self.assertEqual(r['orders'][0]['filled'],'1');self.assertEqual(r['unresolved'],[])
    def test_duplicate(self):
        self.accepted();e=self.event('FILL',fill_id=1,quantity='1',price='100');r=append(self.p,self.head,e);self.head=r['head'];n=self.p.stat().st_size
        self.assertEqual(append(self.p,self.head,e),r);self.assertEqual(self.p.stat().st_size,n)
        e['order_id']=True
        with self.assertRaises(ValueError):append(self.p,self.head,e)
        e['order_id']=1;e['price']='101'
        with self.assertRaises(ValueError):append(self.p,self.head,e)
    def test_duplicate_fill(self):
        self.accepted();self.fill()
        with self.assertRaises(ValueError):self.fill()
    def test_overfill(self):
        self.accepted()
        with self.assertRaises(ValueError):self.fill('2.00000000000000000001')
    def test_gap(self):
        self.intent();e=self.event('ACK_ACCEPT');e['seq']+=1
        with self.assertRaises(ValueError):append(self.p,self.head,e)
    def test_torn(self):
        self.intent()
        with self.p.open('ab') as f:f.write(b'{')
        with self.assertRaises(ValueError):replay(self.p,self.head)
    def test_rollback(self):
        self.intent();old=self.head;self.add('ACK_ACCEPT')
        with self.assertRaises(ValueError):replay(self.p,old)
    def test_mutation(self):
        self.intent();self.p.write_bytes(self.p.read_bytes().replace(b'XAUUSD',b'EURUSD'))
        with self.assertRaises(ValueError):replay(self.p,self.head)
    def test_pending_fill(self):
        self.intent()
        with self.assertRaises(ValueError):self.fill()

if __name__=='__main__':unittest.main()
