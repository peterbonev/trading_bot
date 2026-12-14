import tempfile
import unittest
from pathlib import Path
import binance_funding_v2_test as base
from binance_funding_v2 import reconcile, sha
from parent_quote_index import ParentIndex

class Index(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base.FundingV2.setUpClass();cls.addClassCleanup(base.FundingV2.doClassCleanups)
    def setUp(self):
        self.f=base.FundingV2();self.f.setUp();self.addCleanup(self.f.doCleanups)
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)/'p';self.e=Path(tmp.name)/'e'
        self.p.write_bytes(self.f.parent);self.e.write_bytes(self.f.sidecar)
    def index(self):
        f=self.f;return ParentIndex(self.p,self.e,len(f.rows),sha(f.parent),sha(f.sidecar))
    def run_index(self,idx,limit=100):
        f=self.f;return reconcile(None,None,f.segment,f.raw,f.report,f.candidate,f.policy,f.funding,f.lib,f.trusted(),parent_index=idx,max_segment_rows=limit)
    def test_equivalence_reuse(self):
        with self.index() as i:
            expected=self.f.run_cost();self.assertEqual(self.run_index(i),expected)
            self.p.unlink();self.e.unlink();self.assertEqual(self.run_index(i),expected)
    def test_budget(self):
        with self.index() as i:
            with self.assertRaises(ValueError):self.run_index(i,4)
    def test_tail(self):
        with self.e.open('ab') as f:f.write(b'x')
        with self.assertRaises(ValueError):self.index()
    def test_pin(self):
        raw=self.e.read_bytes().replace(b'"bid_qty": "3"',b'"bid_qty": "4"',1);self.e.write_bytes(raw)
        with self.assertRaises(ValueError):self.index()
    def test_long_line(self):
        self.e.write_bytes(b'x'*16385+b'\n')
        with self.assertRaises(ValueError):self.index()
    def test_segment(self):
        with self.index() as i:
            bad=bytearray(self.f.segment);bad[20]^=1
            with self.assertRaises(ValueError):list(i.segment_rows(bad,1,100))
    def test_offset(self):
        with self.index() as i:
            with self.assertRaises(ValueError):list(i.segment_rows(self.f.segment,2,100))

if __name__=='__main__':unittest.main()
