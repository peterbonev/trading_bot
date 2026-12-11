import json
import tempfile
import unittest
from pathlib import Path
from r108.coverage import M, DAY, START, END, plan, windows, collect, audit, calendar, canonical, sha


def row(t):return [t//1000,'100','101','0',0,t,6,'0']


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.p=plan('dukascopy_mt5_demo','XAUUSD','fixture',0,4*M,2*M)
    def tearDown(self):self.tmp.cleanup()
    def cal(self):
        return calendar(self.p,[dict(start_ms=0,end_ms=2*M,state='OPEN',source='fixture'),dict(start_ms=2*M,end_ms=3*M,state='CLOSED',source='fixture'),dict(start_ms=3*M,end_ms=4*M,state='UNKNOWN',source='fixture')])
    def check(self):
        c=self.cal();return audit(self.root,self.p,c,sha(canonical(c)))
    def test_horizon(self):
        p=plan('pepperstone_mt5_demo','XAGUSD','fixture');w=list(windows(p))
        self.assertEqual((END-START,len(w),w[0][0],w[-1][1]),(120*DAY,2880,START,END))
    def test_resume(self):
        def stop(a,b):
            if a:raise RuntimeError('simulated outage')
            return [row(a),row(a)]
        with self.assertRaises(RuntimeError):collect(self.root,self.p,stop)
        self.assertEqual(self.check()['quality_minutes']['closed_missing_page'],1)
        self.assertEqual(collect(self.root,self.p,lambda a,b:[]),dict(fetched=1,cached=1,empty=1))
        self.assertEqual(self.check()['quality_minutes'],dict(open_observed=1,open_empty=1,open_missing_page=0,closed_empty=1,closed_observed=0,closed_missing_page=0,unknown=1))
    def test_closed_events(self):
        collect(self.root,self.p,lambda a,b:[row(a)])
        r=self.check();self.assertEqual(r['quality_minutes']['closed_observed'],1);self.assertEqual(r['strategy_admission'],'HOLD')
    def test_wrong_plan(self):
        collect(self.root,self.p,lambda a,b:[])
        with self.assertRaises(ValueError):collect(self.root,{**self.p,'symbol':'XAGUSD'},lambda a,b:[])
    def test_boundary_and_order(self):
        for data in ([row(2*M)],[row(1),row(0)],None):
            with self.assertRaises(ValueError):collect(self.root,self.p,lambda a,b:data)
    def test_tamper(self):
        collect(self.root,self.p,lambda a,b:[]);p=self.root/'pages'/f'0-{2*M}.json';p.write_bytes(p.read_bytes()+b' ')
        with self.assertRaises(ValueError):self.check()
    def test_canonical_mutation(self):
        collect(self.root,self.p,lambda a,b:[row(a)])
        p=self.root/'pages'/f'0-{2*M}.json';obj=json.loads(p.read_bytes());obj['rows'][0][1]='99';p.write_bytes(canonical(obj))
        with self.assertRaises(ValueError):collect(self.root,self.p,lambda a,b:[])
    def test_open_missing(self):
        def stop(a,b):raise RuntimeError('outage')
        with self.assertRaises(RuntimeError):collect(self.root,self.p,stop)
        self.assertEqual(self.check()['quality_minutes']['open_missing_page'],2)
    def test_bad_calendar(self):
        with self.assertRaises(ValueError):calendar(self.p,[])
        collect(self.root,self.p,lambda a,b:[])
        with self.assertRaises(ValueError):audit(self.root,self.p,self.cal(),'0'*64)
    def test_unknown_not_closed(self):
        collect(self.root,self.p,lambda a,b:[])
        self.assertEqual(self.check()['quality_minutes']['unknown'],1)


if __name__=='__main__':unittest.main()
