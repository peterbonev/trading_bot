import json,tempfile,unittest,hashlib
from pathlib import Path
from candles import *
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'r94'))
from dukascopy_import import ingest
from tick_store import Page


def ticks(*tp):return [(t,p,-1) for t,p in tp]
def bars(b,a,end=60000,age=1000,paired=False,start=0):
    return list(candles(ticks(*b),ticks(*a),start,end,age,100000,paired))

class Tests(unittest.TestCase):
    def test_mid_exact(self):
        x=bars([(0,100),(500,102)],[(0,101),(500,103)])[0]
        self.assertEqual(x['mid2'],[201,205,201,205]);self.assertEqual(x['mid2_scale'],200000)
    def test_same_ms_independent(self):
        x=bars([(0,100),(0,102)],[(0,101),(0,103)])[0]
        self.assertEqual(x['bid'],[100,102,100,102]);self.assertEqual(x['mid2'],[205]*4);self.assertEqual(x['ambiguous_batches'],1)
    def test_same_ms_paired(self):
        x=bars([(0,100),(0,102)],[(0,101),(0,103)],paired=True)[0]
        self.assertEqual(x['mid2'],[201,205,201,205]);self.assertEqual(x['ambiguous_batches'],0)
    def test_no_future(self):
        x=bars([(0,100)],[(60000,102)],120000,100000)
        self.assertIsNone(x[0]['mid2']);self.assertEqual(x[0]['missing_events'],1);self.assertEqual(x[1]['mid2'],[202]*4)
    def test_stale(self):
        x=bars([(0,100),(2000,101)],[(0,102)])[0]
        self.assertEqual(x['mid2'],[202]*4);self.assertEqual(x['stale_events'],1)
    def test_crossed_recovery(self):
        x=bars([(0,100),(100,105)],[(0,102),(200,106)])[0]
        self.assertEqual(x['crossed_events'],1);self.assertEqual(x['mid2'],[202,211,202,211])
    def test_no_fill(self):
        x=bars([(0,100)],[(0,102)],120000,120000)
        self.assertEqual(x[1]['status'],'NO_EVENTS');self.assertIsNone(x[1]['mid2'])
    def test_side_only(self):
        x=bars([(0,100)],[])[0];self.assertEqual(x['status'],'SIDE_ONLY');self.assertIsNone(x['ask'])
    def test_boundary(self):
        x=bars([(59999,100),(60000,102)],[(59999,102),(60000,104)],120000)
        self.assertEqual([r['mid2'][0] for r in x],[202,206]);self.assertEqual(x[0]['available_at_ms'],60000)
    def test_aggregate(self):
        x=bars([(0,100),(60000,110),(240000,90)],[(0,102),(60000,112),(240000,92)],300000)
        m=[r for r in x if r['frame']=='M5'][0];self.assertEqual(m['mid2'],[202,222,182,182]);self.assertEqual(m['mid_minutes'],3);self.assertFalse(m['all_minutes_mid_observed']);self.assertTrue(m['full_window'])
    def test_all_frames(self):
        x=bars([],[],86400000);self.assertEqual({f:sum(r['frame']==f for r in x) for f in FRAMES},{'M1':1440,'M5':288,'M15':96,'H1':24,'H4':6,'D1':1})
    def test_partial(self):
        x=bars([],[],360000,start=60000);m=[r for r in x if r['frame']=='M5'];self.assertEqual(len(m),1);self.assertFalse(m[0]['full_window']);self.assertEqual(m[0]['minutes'],4)
    def test_invalid(self):
        for b,a,paired in [([(1,100),(0,100)],[],False), ([(0,100)],[(1,102)],True), ([(0,103)],[(0,102)],True), ([(60000,100)],[],False)]:
            with self.assertRaises(ValueError):bars(b,a,paired=paired)
    def test_r94_integration(self):
        with tempfile.TemporaryDirectory() as d:
            raw=b'R94JFOREX1,dukascopy_demo,XAUUSD,v1,0,60000,SDK_RETURNED\nepoch_ms,bid,ask,bid_volume,ask_volume\n0,100,101,0,0\nEND,1\n'
            ingest(d,raw,'XAUUSD','v1',0,60000);out=Path(d)/'candles.jsonl'
            args=(d,'dukascopy_demo','XAUUSD','v1',0,60000,60000,1000,out)
            self.assertEqual(build(*args)['M1'],1);data=out.read_bytes();self.assertEqual(build(*args)['M1'],1);self.assertEqual(out.read_bytes(),data)
            lines=data.splitlines(keepends=True);self.assertEqual(json.loads(lines[-1])['content_sha256'],hashlib.sha256(b''.join(lines[:-1])).hexdigest());self.assertEqual(json.loads(lines[1])['mid2'],[20100000000]*4)
            (Path(d)/'dukascopy_demo/XAUUSD/v1/receipts/0-60000.json').unlink()
            with self.assertRaises(FileNotFoundError):build(*args)
    def test_r93_missing_page(self):
        with tempfile.TemporaryDirectory() as d:
            for side,p in [('bid',100),('ask',102)]:
                s=Store(d,Stream('pepperstone_demo','XAUUSD',side,'v1',100000,1));s.acquire(0,120000,lambda *a:Page(((a[1],p,-1),),False,'a'*64),60000)
            out=Path(d)/'candles.jsonl';args=(d,'pepperstone_demo','XAUUSD','v1',0,120000,60000,1000,out)
            self.assertEqual(build(*args)['M1'],2);out.unlink();s.path(60000,120000).unlink()
            with self.assertRaises(FileNotFoundError):build(*args)
            self.assertFalse(out.exists())

if __name__=='__main__':unittest.main()
