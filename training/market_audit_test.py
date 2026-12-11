import hashlib
from pathlib import Path
import tempfile
import unittest
from market_audit import audit, M, Session

T=240*100*M


class MarketAuditTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.m=dict(source='dukascopy_demo',symbol='EURUSD',dataset='fixture',start_ms=T,end_ms=T+4*M,span_ms=2*M,open_sessions=[[T,T+2*M]],sha256={})

    def page(self,a,b,rows):
        name=f'{a}-{b}.csv';path=self.root/'EURUSD'/'fixture'/name;path.parent.mkdir(parents=True,exist_ok=True)
        raw=(f'R94JFOREX1,dukascopy_demo,EURUSD,fixture,{a},{b},SDK_RETURNED\n'+'epoch_ms,bid,ask,bid_volume,ask_volume\n'+''.join(f'{t},{x},{y},1,1\n' for t,x,y in rows)+f'END,{len(rows)}\n').encode('ascii')
        path.write_bytes(raw);self.m['sha256'][name]=hashlib.sha256(raw).hexdigest();return path

    def test_calendar_and_duplicate(self):
        self.page(T,T+2*M,[(T,'1','1.01'),(T,'1','1.01'),(T+M,'1','1.01')]);self.page(T+2*M,T+4*M,[])
        r=audit(self.root,self.m);self.assertEqual((r['verified_pages'],r['empty_pages'],r['raw_ticks'],r['identical_same_ms'],r['observed_open_minutes']),(2,1,3,1,2));self.assertEqual(r['max_open_gap_ms'],M);self.assertEqual(r['reasons'],['SHORT_HISTORY','NATIVE_H4_50_BLOCKED','NATIVE_H4_MA200_BLOCKED']);self.assertFalse(r['market_qualified'])

    def test_missing_and_empty_open(self):
        r=audit(self.root,self.m);self.assertIn('MISSING_PAGES',r['reasons']);self.assertIn('MISSING_OPEN_MINUTES',r['reasons']);self.assertIn('OPEN_QUOTE_GAP',r['reasons'])
        self.page(T,T+2*M,[]);self.page(T+2*M,T+4*M,[]);r=audit(self.root,self.m);self.assertEqual(r['missing_pages'],[]);self.assertIn('MISSING_OPEN_MINUTES',r['reasons']);self.assertEqual(r['max_open_gap_ms'],2*M)

    def test_integrity_and_ambiguity(self):
        p=self.page(T,T+2*M,[(T,'1','1.01'),(T,'1.01','1.02'),(T+M,'1','1.01')]);self.page(T+2*M,T+4*M,[(T+2*M,'1','1.01')]);r=audit(self.root,self.m);self.assertIn('AMBIGUOUS_SAME_MS',r['reasons']);self.assertIn('CALENDAR_MISMATCH',r['reasons']);p.write_bytes(p.read_bytes()+b'x');
        with self.assertRaises(ValueError):audit(self.root,self.m)
        self.m['sha256'].pop(p.name);self.assertIn('UNPINNED_PAGES',audit(self.root,self.m)['reasons'])
        self.page(T,T+2*M,[(T,'2','1')]);
        with self.assertRaises(ValueError):audit(self.root,self.m)

    def test_native_h4_contiguity(self):
        s=Session(T,T+120*60*M)
        for t in range(s.start,s.end,M):s.add(t)
        s.finish();self.assertEqual(s.max_h4,30);self.assertEqual(s.max_run,7200)
        # Native bucket alignment: missing one minute breaks consecutive run.
        s=Session(T,T+201*60*M)
        for t in range(s.start,s.end,M):
            if t!=T+100*60*M:s.add(t)
        self.assertLess(s.max_h4,50);self.assertEqual(s.max_gap,2*M)
        s=Session(T,T+200*60*M)
        for t in range(s.start,s.end,M):s.add(t)
        self.assertEqual(s.max_h4,50)

    def test_calendar_validation(self):
        self.m['open_sessions']=[[T,T+2*M],[T+M,T+4*M]]
        with self.assertRaises(ValueError):audit(self.root,self.m)
        self.m['open_sessions']=[[T,T+2*M]];self.m['end_ms']=T+1000000*M
        with self.assertRaises(ValueError):audit(self.root,self.m)


if __name__=='__main__':unittest.main()
