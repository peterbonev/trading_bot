import tempfile
import unittest
from bi5 import *
from build_candles import build
def pack(*rows):return lzma.compress(b''.join(RECORD.pack(*r) for r in rows),format=lzma.FORMAT_ALONE)
START=1795780800000
class Tests(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
    def tearDown(self):self.tmp.cleanup()
    def test_scale_pairing(self):
        raw=pack((0,110002,110000,.5,.75),(0,110003,110001,0,1))
        b,a=decode(raw,'EURUSD',START,HOUR)
        self.assertEqual(b,((START,110000000,-1),(START,110001000,-1)))
        self.assertEqual(a[0],(START,110002000,-1))
        self.assertEqual(decode(pack((1,155002,155000,1,1)),'USDJPY',START,HOUR)[0][0][1],15500000000)
    def test_url(self):
        self.assertEqual(hourly_url('EURUSD',START),'https://datafeed.dukascopy.com/datafeed/EURUSD/2026/10/27/12h_ticks.bi5')
    def test_bounds_and_scale(self):
        for symbol,start,span in [('XAUUSD',START,HOUR),('EURUSD',START+1,HOUR),('EURUSD',START,1)]:
            with self.assertRaises(ValueError):decode(pack(),symbol,start,span)
    def test_bad_rows(self):
        for rows in [((HOUR,2,1,1,1),),((0,1,2,1,1),),((0,1,0,1,1),),((0,2,1,float('nan'),1),),((0,2,1,-1,1),),((2,2,1,1,1),(1,2,1,1,1))]:
            with self.assertRaises(ValueError):decode(pack(*rows),'EURUSD',START,HOUR)
    def test_bad_container(self):
        raw=pack((0,2,1,1,1))
        for bad in (b'',raw[:-2],raw+b'extra',lzma.compress(b'x',format=lzma.FORMAT_ALONE)):
            with self.assertRaises((ValueError,lzma.LZMAError)):decode(bad,'EURUSD',START,HOUR)
    def test_empty(self):
        self.assertEqual(decode(pack(),'EURUSD',START,HOUR),((),()))
        r=ingest(self.root,pack(),'EURUSD','fixture',START,HOUR)
        self.assertFalse(r['market_coverage_verified'])
    def test_resume_and_conflict(self):
        raw=pack((0,110002,110000,1,1))
        a=ingest(self.root,raw,'EURUSD','fixture',START,HOUR)
        self.assertEqual(a,ingest(self.root,raw,'EURUSD','fixture',START,HOUR))
        with self.assertRaises(ValueError):ingest(self.root,pack((0,110003,110000,1,1)),'EURUSD','fixture',START,HOUR)
        self.assertEqual(verified_pair(self.root,'EURUSD','fixture',START,HOUR)[1],a)
    def test_corrupt_page(self):
        ingest(self.root,pack((0,110002,110000,1,1)),'EURUSD','fixture',START,HOUR)
        p=basepath(self.root,'EURUSD','fixture')/'bid'/f'{START}-{START+HOUR}.bin'
        p.write_bytes(p.read_bytes()[:-1]+b'x')
        with self.assertRaises(ValueError):verified_pair(self.root,'EURUSD','fixture',START,HOUR)
    def test_missing_page(self):
        out=self.root/'bars.jsonl'
        ingest(self.root,pack(),'EURUSD','fixture',START,HOUR)
        with self.assertRaises(FileNotFoundError):build(self.root,'EURUSD','fixture',START,START+2*HOUR,HOUR,out)
        self.assertFalse(out.exists())
    def test_candles(self):
        ingest(self.root,pack((0,110002,110000,1,1),(60000,110004,110002,1,1)),'EURUSD','fixture',START,HOUR)
        out=self.root/'bars.jsonl';r=build(self.root,'EURUSD','fixture',START,START+HOUR,HOUR,out)
        self.assertEqual(r['ticks'],2);self.assertEqual(r['counts']['M1'],60)
        rows=[json.loads(x) for x in out.read_text().splitlines()]
        self.assertEqual(rows[1]['bid'],[110000000]*4);self.assertFalse(rows[0]['market_coverage_verified'])
        self.assertEqual(sum(x.get('status')=='NO_EVENTS' for x in rows if x.get('frame')=='M1'),58)
        self.assertEqual(r,build(self.root,'EURUSD','fixture',START,START+HOUR,HOUR,out))
    def test_daily(self):
        start=START//DAY*DAY
        self.assertEqual(decode(pack((DAY-1,2,1,1,1)),'GBPUSD',start,DAY)[0][0][0],start+DAY-1)
if __name__=='__main__':unittest.main(verbosity=2)
