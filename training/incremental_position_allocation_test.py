import tempfile
import unittest
from pathlib import Path
from scoped_execution_journal import Journal, create
from incremental_position_allocation import Cursor, step_pin

SCOPE=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic',account_alias='A',journal_id='J')

def intent(s,o,side,q):
    return dict(seq=s,order_id=o,kind='INTENT',symbol='EURUSD',side=side,quantity=q)
def ack(s,o):
    return dict(seq=s,order_id=o,kind='ACK_ACCEPT')
def fill(s,o,f,q,p):
    return dict(seq=s,order_id=o,kind='FILL',fill_id=f,quantity=q,price=p)
def alloc(f,p,k,q):
    return dict(fill_id=f,position_id=p,kind=k,quantity=q)


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/'journal'
        self.h=create(self.path,SCOPE)
        self.j=Journal(self.path,SCOPE,self.h);self.addCleanup(self.j.close)
        self.c=Cursor(SCOPE);self.log=[]
    def receipt(self,event):
        r=self.j.append(event,self.h);self.h=r['head'];return r
    def advance(self,event,rows=()):
        rows=list(rows);r=self.receipt(event);p=step_pin(self.c.head,r,rows)
        self.c.advance(event,r,rows,p);self.log.append((event,r,rows,p));return r
    def status(self):
        return self.c.status(self.h,self.c.head)
    def base(self):
        self.advance(intent(1,1,'LONG','4'));self.advance(ack(2,1))
        self.advance(fill(3,1,1,'2','10'),[alloc(1,10,'OPEN','2')])
        self.advance(fill(4,1,2,'2','12'),[alloc(2,10,'OPEN','2')])
    def test_partial_and_reversal(self):
        self.base();self.advance(intent(5,2,'SHORT','6'));self.advance(ack(6,2))
        self.advance(fill(7,2,3,'1','13'),[alloc(3,10,'CLOSE','1')])
        self.assertEqual(self.status()['positions'][10],('EURUSD','LONG',3,33))
        self.advance(fill(8,2,4,'5','14'),[alloc(4,10,'CLOSE','3'),alloc(4,11,'OPEN','2')])
        self.assertEqual(self.status()['positions'],{11:('EURUSD','SHORT',2,28)})
    def test_replay_and_reopen(self):
        self.base();self.j.close()
        with Journal(self.path,SCOPE,self.h) as j:
            self.assertEqual(j.status()['head'],self.h)
        c=Cursor(SCOPE)
        for args in self.log:c.advance(*args)
        self.assertEqual(c.status(self.h,self.c.head),self.status())
    def test_receipt_and_pin_refusal(self):
        event=intent(1,1,'LONG','4');r=self.receipt(event);p=step_pin(self.c.head,r,[])
        for bad in (dict(r,scope_sha256='0'*64),dict(r,sequence=True),dict(r,appended=False),dict(r,order_authorized=True)):
            with self.assertRaises(ValueError):self.c.advance(event,bad,[],step_pin(self.c.head,bad,[]))
        with self.assertRaises(ValueError):self.c.advance(event,r,[],'0'*64)
        self.c.advance(event,r,[],p)
        with self.assertRaises(ValueError):self.c.advance(event,r,[],p)
    def test_bad_allocation_atomic(self):
        self.base();self.advance(intent(5,2,'SHORT','4'));self.advance(ack(6,2))
        old_h=self.h;old_p=self.c.head;old=self.status()
        event=fill(7,2,3,'4','13');r=self.receipt(event)
        for rows in ([alloc(3,10,'CLOSE','2')], [alloc(3,10,'CLOSE','3'),alloc(3,99,'CLOSE','1')],
                     [alloc(3,10,'CLOSE','4'),alloc(3,10,'OPEN','1')], [alloc(3,10,'OPEN','4')]):
            with self.assertRaises(ValueError):self.c.advance(event,r,rows,step_pin(old_p,r,rows))
            self.assertEqual(self.c.status(old_h,old_p),old)
        rows=[alloc(3,10,'CLOSE','4')];self.c.advance(event,r,rows,step_pin(old_p,r,rows))
        self.assertEqual(self.status()['positions'],{})
    def test_pending_tail_and_wrong_account(self):
        self.base();other=Cursor(dict(SCOPE,account_alias='B'))
        with self.assertRaises(ValueError):other.advance(*self.log[0])
        self.receipt(intent(5,2,'LONG','1'))
        with self.assertRaises(ValueError):self.status()
    def test_retired_id(self):
        self.base();self.advance(intent(5,2,'SHORT','4'));self.advance(ack(6,2))
        self.advance(fill(7,2,3,'4','13'),[alloc(3,10,'CLOSE','4')])
        self.advance(intent(8,3,'LONG','1'));self.advance(ack(9,3))
        event=fill(10,3,4,'1','10');r=self.receipt(event);rows=[alloc(4,10,'OPEN','1')]
        with self.assertRaises(ValueError):self.c.advance(event,r,rows,step_pin(self.c.head,r,rows))
    def test_unresolved(self):
        self.advance(intent(1,1,'LONG','4'))
        self.assertEqual(self.status()['unresolved'],[1])
        self.assertFalse(self.status()['order_authorized'])

if __name__=='__main__':unittest.main()
