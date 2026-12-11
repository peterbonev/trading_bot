import json
import tempfile
import unittest
from pathlib import Path
from collections import Counter
from r107.candles import candles, build, MINUTE
from r105.mt5_capture import capture, START, END
from r105.import_mt5 import ingest
from r105.test_mt5 import Fake, tick


class CandleTests(unittest.TestCase):
    def test_flags_and_order(self):
        e=[(0,100,102,2),(0,100,103,4),(1,101,103,2),(2,101,103,8),(1002,101,103,8),(1003,102,104,6)]
        b=list(candles(e,0,MINUTE,100,1000))[0]
        self.assertEqual((b['bid'],b['ask'],b['mid2']),([100,102,100,102],[103,104,103,104],[203,206,203,206]))
        self.assertEqual((b['snapshots'],b['mid_samples'],b['unknown_age'],b['stale'],b['trade_only']),(6,3,1,1,2))
    def test_no_forward_fill(self):
        b=list(candles([(0,100,102,6)],0,2*MINUTE,100,1000))
        self.assertIsNone(b[1]['mid2']);self.assertEqual(b[1]['snapshots'],0)
    def test_cross_minute_age(self):
        b=list(candles([(MINUTE-1,100,102,6),(MINUTE,101,102,2)],0,2*MINUTE,100,1))
        self.assertEqual(b[1]['mid2'],[203]*4)
    def test_no_trade_refresh(self):
        b=list(candles([(0,100,102,6),(1000,100,102,8),(1001,101,102,2)],0,MINUTE,100,1000))[0]
        self.assertEqual((b['mid_samples'],b['stale']),(1,1))
    def test_all_frames(self):
        day=1440*MINUTE;r=list(candles([(0,100,102,6),(day-1,101,103,6)],0,day,100,1000))
        self.assertEqual(Counter(x['frame'] for x in r),{'M1':1440,'M5':288,'M15':96,'H1':24,'H4':6,'D1':1})
        d=r[-1];self.assertEqual((d['mid2'],d['mid_minutes'],d['full_window'],d['all_minutes_mid_observed']),([202,204,202,204],2,True,False))
    def test_partial(self):
        r=list(candles([],MINUTE,6*MINUTE,100,1000));m=[x for x in r if x['frame']=='M5']
        self.assertEqual(len(m),1);self.assertFalse(m[0]['full_window']);self.assertEqual(m[0]['available_at_ms'],5*MINUTE)
    def test_invalid(self):
        for e in [[(0,102,100,6)],[(0,100,102,128)],[(0,100,102,6),(1,101,102,4)],[(2,100,102,6),(1,100,102,6)],[(MINUTE,100,102,6)]]:
            with self.subTest(e=e),self.assertRaises(ValueError):list(candles(e,0,MINUTE,100,1000))
    def test_integration(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);api=Fake();api.data=[tick(flags=6),tick(START+1,b=2000.00,flags=2),tick(END,flags=6)]
            pin=capture(api,'dukascopy',1,'Demo','fixture','terminal',{'XAUUSD':'XAUUSD','XAGUSD':'XAGUSD'},p/'capture')['manifest_sha256']
            m=json.loads((p/'capture/manifest.json').read_bytes());ingest(p/'capture',p/'store',pin)
            args=(p/'store',m['venue'],m['dataset'],pin,1000,p/'candles.json');r=build(*args)
            self.assertEqual(r['counts'],{'XAUUSD':12,'XAGUSD':12});self.assertEqual(build(*args),r)
            doc=json.loads((p/'candles.json').read_bytes());self.assertEqual(doc['strategy_admission'],'HOLD');self.assertEqual(doc['symbols']['XAUUSD']['candles'][0]['mid_samples'],2)
            with self.assertRaises(ValueError):build(*args[:-2],0,args[-1])
            raw=p/'store'/m['venue']/'XAUUSD'/m['dataset']/'raw'/f'{START}-{END}.json';raw.write_bytes(b'{}')
            with self.assertRaises(ValueError):build(*args)


if __name__=='__main__':unittest.main()
