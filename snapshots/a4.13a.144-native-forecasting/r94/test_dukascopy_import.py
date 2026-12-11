import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from dukascopy_import import decode, ingest, scaled, SCALE
from tick_store import Store, Stream


def raw(rows=(), symbol='XAUUSD', dataset='run1', start=10,end=20):
    return ('\n'.join([f'R94JFOREX1,dukascopy_demo,{symbol},{dataset},{start},{end},SDK_RETURNED',
                      'epoch_ms,bid,ask,bid_volume,ask_volume',*rows,f'END,{len(rows)}'])+'\n').encode()


class Tests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        self.data=raw(['10,100.12345,100.2,0.1,2','10,100.12,100.21,0,1','19,100,101,2,3'])
    def decode(self,d):return decode(d,'XAUUSD','run1',10,20)
    def ingest(self,d=None):return ingest(self.root,self.data if d is None else d,'XAUUSD','run1',10,20)
    def test_exact_and_duplicate(self):
        b,a=self.decode(self.data);self.assertEqual(b[0],(10,10012345000,10000000));self.assertEqual([x[0] for x in a],[10,10,19])
    def test_bad_values(self):
        for v in ('NaN','Infinity','-1','0','0.000000001','1e30'):
            with self.assertRaises(ValueError):scaled(v,True)
    def test_bad_ticks(self):
        for row in ('20,1,2,0,0','9,1,2,0,0','10,2,1,0,0','10,1,2,-1,0','10,1,2,0','x,1,2,0,0'):
            with self.assertRaises(ValueError):self.decode(raw([row]))
    def test_out_of_order(self):
        with self.assertRaises(ValueError):self.decode(raw(['11,1,2,0,0','10,1,2,0,0']))
    def test_identity(self):
        for d in (raw(symbol='XAGUSD'),raw(dataset='run2'),raw(end=21)):
            with self.assertRaises(ValueError):self.decode(d)
    def test_partial(self):
        with self.assertRaises(ValueError):self.decode(self.data.rsplit(b'END,',1)[0])
    def test_empty(self):
        r,s=self.ingest(raw());self.assertEqual(r['paired_ticks'],0);self.assertFalse(r['market_coverage_verified'])
    def test_binary_roundtrip(self):
        r,s=self.ingest();self.assertEqual(r['paired_ticks'],3)
        for side,expected in zip(('bid','ask'),self.decode(self.data)):
            store=Store(self.root,Stream('dukascopy_demo','XAUUSD',side,'run1',SCALE,SCALE))
            self.assertEqual(tuple(store.replay(10,20,10)),expected)
    def test_resume(self):
        self.ingest();_,s=self.ingest();self.assertEqual([s[x]['requests'] for x in ('bid','ask')],[0,0])
    def test_conflicting_raw(self):
        self.ingest()
        with self.assertRaises(ValueError):self.ingest(raw(['10,1,2,0,0']))
    def test_invalid_no_publication(self):
        with self.assertRaises(ValueError):self.ingest(raw(['10,2,1,0,0']))
        self.assertEqual(list(self.root.iterdir()),[])
    def test_interrupted_pair(self):
        original=Store.acquire
        def fail(store,*args,**kwargs):
            if store.stream.side=='ask':raise ConnectionError('interrupted')
            return original(store,*args,**kwargs)
        with patch.object(Store,'acquire',fail):
            with self.assertRaises(ConnectionError):self.ingest()
        self.assertFalse((self.root/'dukascopy_demo/XAUUSD/run1/receipts/10-20.json').exists())
        _,s=self.ingest();self.assertEqual((s['bid']['requests'],s['ask']['requests']),(0,1))
    def test_corrupted_binary(self):
        self.ingest();p=self.root/'dukascopy_demo/XAUUSD/run1/ask/10-20.bin';p.write_bytes(b'bad')
        with self.assertRaises(ValueError):self.ingest()

if __name__=='__main__':unittest.main()
