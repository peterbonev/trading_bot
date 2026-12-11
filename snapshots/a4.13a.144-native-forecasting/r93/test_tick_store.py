import tempfile
import unittest
from pathlib import Path
from tick_store import Stream, Store, Page, RECORD, digest


def page(rows=(), more=False): return Page(tuple(rows),more,digest(repr((rows,more)).encode()))


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.s=Store(self.tmp.name,Stream('pepperstone_demo','XAUUSD','bid','spec1'))
        self.calls=[]
    def fetch(self,s,a,b):
        self.calls.append((a,b)); return page(((a,100, -1),))
    def test_roundtrip(self):
        r=self.s.acquire(10,20,self.fetch,4)
        self.assertEqual(r['records'],3); self.assertEqual(RECORD.size,24)
        self.assertEqual(list(self.s.replay(10,20,4)),[(10,100,-1),(14,100,-1),(18,100,-1)])
    def test_resume_no_request(self):
        self.s.acquire(10,20,self.fetch,4); self.calls.clear()
        r=self.s.acquire(10,20,self.fetch,4)
        self.assertEqual((r['requests'],r['cached'],self.calls),(0,3,[]))
    def test_split(self):
        def f(s,a,b): return page(((a,100,-1),),b-a>2)
        r=self.s.acquire(10,18,f,8)
        self.assertEqual((r['requests'],r['split'],r['leaves'],r['records']),(7,3,4,4))
        self.assertEqual([x[0] for x in self.s.replay(10,18,8)],[10,12,14,16])
    def test_interrupted_split_resume(self):
        def f(s,a,b):
            if a==14: raise ConnectionError('interrupted')
            return page(((a,100,-1),),b-a>4)
        with self.assertRaises(ConnectionError): self.s.acquire(10,18,f,8)
        with self.assertRaises(FileNotFoundError): list(self.s.replay(10,18,8))
        r=self.s.acquire(10,18,self.fetch,8)
        self.assertEqual((r['requests'],r['cached'],self.calls),(1,2,[(14,18)]))
    def test_empty(self):
        r=self.s.acquire(10,20,lambda *a:page(),10)
        self.assertEqual((r['empty'],r['records']),(1,0));self.assertEqual(list(self.s.replay(10,20,10)),[])
        self.assertEqual(self.s.acquire(10,20,self.fetch,10)['requests'],0)
    def test_one_ms_truncation(self):
        with self.assertRaises(ValueError): self.s.acquire(10,11,lambda *a:page(more=True),1)
        self.assertFalse(self.s.path(10,11).exists())
    def test_invalid_page_not_committed(self):
        for bad in (page(((20,1,-1),)),page(((12,1,0),(11,1,0))),page(((10,0,0),)),page(((10,1,-2),)),page(((10,True,0),)),Page((),None,'a'*64),Page((),False,'bad')):
            with self.assertRaises(ValueError): self.s.acquire(10,20,lambda *a:bad,10)
            self.assertFalse(self.s.path(10,20).exists())
    def test_corruption(self):
        self.s.acquire(10,20,self.fetch,10);p=self.s.path(10,20);raw=p.read_bytes();p.write_bytes(raw[:-1]+bytes([raw[-1]^1]))
        with self.assertRaises(ValueError): self.s.acquire(10,20,self.fetch,10)
        self.assertEqual(len(self.calls),1)
    def test_truncation_on_disk(self):
        self.s.acquire(10,20,self.fetch,10);self.s.path(10,20).write_bytes(b'bad')
        with self.assertRaises(ValueError): list(self.s.replay(10,20,10))
    def test_cross_broker_identity(self):
        self.s.acquire(10,20,self.fetch,10)
        other=Store(self.tmp.name,Stream('dukascopy_demo','XAUUSD','bid','spec1'))
        other.path(10,20).write_bytes(self.s.path(10,20).read_bytes())
        with self.assertRaises(ValueError): other.read(10,20)
    def test_scale_conflict(self):
        with self.assertRaises(ValueError): Store(self.tmp.name,Stream('pepperstone_demo','XAUUSD','bid','spec1',100))
    def test_bad_path(self):
        with self.assertRaises(ValueError): Stream('../bad','XAUUSD','bid','spec1')
    def test_equal_timestamp_preserved(self):
        rows=((10,101,0),(10,102,0),(10,101,0))
        self.s.acquire(10,20,lambda *a:page(rows),10)
        self.assertEqual(tuple(self.s.replay(10,20,10)),rows)
    def test_missing_leaf(self):
        self.s.acquire(10,20,self.fetch,5);self.s.path(15,20).unlink()
        g=self.s.replay(10,20,5)
        with self.assertRaises(FileNotFoundError): next(g)
    def test_bad_window_and_span(self):
        for a,b,span in ((20,10,1),(10,20,0),(10,20,604800001)):
            with self.assertRaises(ValueError): self.s.acquire(a,b,self.fetch,span)
    def test_no_partial_leaf(self):
        with self.assertRaises(ValueError): self.s.encode(10,20,page(more=True),False)
    def test_large_epoch(self):
        t=2200000000000;self.s.acquire(t,t+1,self.fetch,1)
        self.assertEqual(list(self.s.replay(t,t+1,1))[0][0],t)

if __name__=='__main__': unittest.main()
