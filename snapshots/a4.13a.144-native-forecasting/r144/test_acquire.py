import unittest
from test_bi5 import pack,START
from acquire import *
import tempfile
class Tests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=self.tmp.name
    def tearDown(self):self.tmp.cleanup()
    def test_rate_limit(self):
        calls=[]
        r=acquire(self.root,'EURUSD','fixture',START,START+3*HOUR,3,lambda s,t:(calls.append(t) or 429,None),lambda _:None)
        self.assertEqual(calls,[START]);self.assertEqual(r['stop'],'HTTP_429');self.assertEqual(r['imported'],0)
    def test_resume_budget(self):
        calls=[]
        def fetcher(s,t):calls.append(t);return 200,pack((0,110002,110000,1,1))
        a=acquire(self.root,'EURUSD','fixture',START,START+2*HOUR,1,fetcher,lambda _:None)
        b=acquire(self.root,'EURUSD','fixture',START,START+2*HOUR,1,fetcher,lambda _:None)
        self.assertEqual(a['stop'],'BUDGET');self.assertEqual(b['cached'],1);self.assertEqual(b['ticks'],2)
        self.assertEqual(calls,[START,START+HOUR]);self.assertFalse(b['market_coverage_verified'])
    def test_missing_not_empty(self):
        r=acquire(self.root,'EURUSD','fixture',START,START+HOUR,1,lambda *_:(404,None),lambda _:None)
        self.assertEqual(r['stop'],'HTTP_404');self.assertFalse(basepath(self.root,'EURUSD','fixture').exists())
    def test_invalid(self):
        r=acquire(self.root,'EURUSD','fixture',START,START+HOUR,1,lambda *_:(200,b'error'),lambda _:None)
        self.assertEqual(r['stop'],'INVALID_OR_CONFLICTING_FILE');self.assertFalse(basepath(self.root,'EURUSD','fixture').exists())
if __name__=='__main__':unittest.main(verbosity=2)
