import hashlib
import json
import unittest
from collections import Counter
from r108.coverage import M, DAY, plan, windows
from r110 import test_bridge
from r111.candles import candles, build


def p(n,span=1):return plan('dukascopy_mt5_demo','XAUUSD','fixture',0,n*M,span*M)
def q(t,b=100,a=102,f=6):return ('QUOTE_SNAPSHOT',t,b,a,f)
def minutes(events,n,age=1000,span=1):return [r for r in candles(events,p(n,span),100,age) if r['frame']=='M1']


class Tests(unittest.TestCase):
    def test_invalid_resets(self):
        for status,b,a,f,key in [('UNAVAILABLE',0,102,2,'unavailable'),('CROSSED',103,102,6,'crossed'),('UNKNOWN_FLAGS',100,102,128,'unknown_flags')]:
            e=[('PAGE',0,M,'RETURNED'),q(0),(status,1,b,a,f),q(2,101,102,2),q(3,101,103,4)]
            r=minutes(e,1)[0];self.assertEqual((r[key],r['unknown_age'],r['mid_samples'],r['mid2']),(1,1,2,[202,204,202,204]))
    def test_conflict(self):
        r=minutes([('PAGE',0,M,'RETURNED'),q(0),q(1,101,102,4),q(2,101,102,2),q(3,101,103,4)],1)[0]
        self.assertEqual((r['flag_conflict'],r['mid_samples'],r['unknown_age']),(1,2,1))
    def test_gap_resets(self):
        for state,key in [('MISSING','missing_minutes'),('EMPTY','empty_page_minutes')]:
            e=[('PAGE',0,M,'RETURNED'),q(M-1),('PAGE',M,2*M,state),('PAGE',2*M,3*M,'RETURNED'),q(2*M,101,102,2)]
            r=minutes(e,3,3*M);self.assertEqual((r[1][key],r[2]['unknown_age'],r[2]['mid_samples']),(1,1,0))
    def test_silent_resets(self):
        r=minutes([('PAGE',0,3*M,'RETURNED'),q(M-1),q(2*M,101,102,2)],3,3*M,3)
        self.assertEqual((r[1]['silent_minutes'],r[2]['unknown_age'],r[2]['mid_samples']),(1,1,0))
    def test_contiguous(self):
        r=minutes([('PAGE',0,M,'RETURNED'),q(M-1),('PAGE',M,2*M,'RETURNED'),q(M,101,102,2)],2,1)
        self.assertEqual(r[1]['mid2'],[203]*4)
    def test_ties_and_trade(self):
        r=minutes([('PAGE',0,M,'RETURNED'),q(0,f=2),q(0,100,103,4),q(1,101,103,2),q(1002,101,103,8)],1)[0]
        self.assertEqual((r['mid2'],r['mid_samples'],r['trade_only'],r['stale']),( [203,204,203,204],2,1,1))
    def test_bad_stream(self):
        for e in [[],[('PAGE',0,M,'RETURNED')],[('PAGE',0,M,'EMPTY'),q(0)],[('PAGE',0,M,'RETURNED'),q(M)],[('PAGE',0,M,'EMPTY'),('PAGE',M,2*M,'EMPTY')]]:
            with self.subTest(e=e),self.assertRaises(ValueError):minutes(e,1)
    def test_horizon(self):
        plan120=plan('dukascopy_mt5_demo','XAUUSD','fixture',0,120*DAY,60*M)
        counts=Counter(r['frame'] for r in candles((('PAGE',a,b,'MISSING') for a,b in windows(plan120)),plan120,100,1000))
        self.assertEqual(counts,{'M1':172800,'M5':34560,'M15':11520,'H1':2880,'H4':720,'D1':120})


class Integration(unittest.TestCase):
    def setUp(self):self.fixture=test_bridge.Tests();self.fixture.setUp()
    def tearDown(self):self.fixture.tearDown()
    def test_build(self):
        f=self.fixture;pin=f.build()['manifest_sha256'];out=f.root/'candles.jsonl';r=build(f.dst,pin,out)
        self.assertEqual(r,build(f.dst,pin,out));self.assertEqual(r['strategy_admission'],'HOLD')
        lines=out.read_bytes().splitlines(keepends=True);footer=json.loads(lines[-1]);self.assertEqual(footer['content_sha256'],hashlib.sha256(b''.join(lines[:-1])).hexdigest())
        self.assertEqual(r['sha256'],hashlib.sha256(out.read_bytes()).hexdigest());self.assertEqual((r['minute_totals']['missing_minutes'],r['minute_totals']['empty_page_minutes'],r['minute_totals']['unavailable']),(1,1,1))
        with self.assertRaises(ValueError):build(f.dst,pin,out,0)
    def test_late_corruption(self):
        f=self.fixture;pin=f.build()['manifest_sha256'];out=f.root/'candles.jsonl';(f.dst/'pages'/f'{2*M}-{3*M}.bin').write_bytes(b'bad')
        with self.assertRaises(ValueError):build(f.dst,pin,out)
        self.assertFalse(out.exists());self.assertEqual(list(f.root.glob('.r111-*')),[])


if __name__=='__main__':unittest.main()
