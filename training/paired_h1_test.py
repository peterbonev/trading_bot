import datetime as dt
import gzip
import json
import lzma
import unittest
from calendar_corpus import Calendar
from paired_h1 import (Pair,MIN_H1,CANDLE,duka_pairs,duka_urls,csv_pairs,
                       month_bounds,tick_pairs,qualify,ev_pairs)

class PairedH1Test(unittest.TestCase):
    def setUp(self):
        self.start=60000
        self.end=self.start+101*60
        self.cal=Calendar(7,self.start,self.end,((self.start,self.end),))
        self.rows=[Pair(t,(1.,1.2,.9,1.1),(1.01,1.21,.91,1.11))
                   for t in range(self.start,self.end,60)]
    def report(self,rows,**kw):
        args=dict(provider='dukascopy',symbol='EURUSD',lineage='dukascopy',
                  raw_sha256=['a'*64],mode='native-paired-bar')
        args.update(kw)
        return qualify(rows,self.cal,self.start,self.end,**args)
    def test_strict_minimum(self):
        self.assertEqual(MIN_H1,101)
        x=self.report(self.rows)
        self.assertEqual(x['status'],'H1_STRUCTURAL_PASS')
        self.assertEqual(x['paired_h1'],101)
        self.assertFalse(x['execution_qualified'])
        self.assertFalse(x['training_qualified'])
        x=self.report(self.rows[:-1])
        self.assertEqual(x['paired_h1'],100)
        self.assertIn('H1_COUNT_HOLD',x['blockers'])
        self.assertIn('H1_COVERAGE_HOLD',x['blockers'])
    def test_lineage_and_duplicate(self):
        for mode in ('mixed','unknown','sampled'):
            self.assertEqual(self.report(self.rows,mode=mode)['status'],'HOLD')
        with self.assertRaises(ValueError):self.report(self.rows+[self.rows[-1]])
    def test_tick_coverage(self):
        quotes=[(t*60000+1000,1.0,1.01) for t in range(self.start,self.end)]
        p=tick_pairs(iter(quotes),self.cal,self.start,self.end,60000)
        self.assertEqual(len(p),101)
        p=tick_pairs(iter(quotes[:20]+quotes[21:]),self.cal,self.start,self.end,60000)
        self.assertEqual(len(p),100)
        self.assertEqual(self.report(p,mode='tick-derived')['status'],'HOLD')
    def test_tick_session_partial(self):
        cal=Calendar(7,self.start,self.start+120,((self.start+1,self.start+120),))
        quotes=[(t*60000+1000,1.0,1.01) for t in range(self.start+1,self.start+120)]
        p=tick_pairs(iter(quotes),cal,self.start,self.start+120,60000)
        self.assertEqual([x.start for x in p],[self.start+60])
    def test_duka_price_sides(self):
        b=lzma.compress(CANDLE.pack(3600,100,110,90,120,1.0))
        a=lzma.compress(CANDLE.pack(3600,101,111,91,121,1.0))
        p,=duka_pairs(b,a,2024,1,100)
        self.assertEqual(p.start,month_bounds(2024,1)[0]+60)
        self.assertEqual(p.bid,(1.,1.2,.9,1.1))
        self.assertEqual(p.ask,(1.01,1.21,.91,1.11))
        with self.assertRaises(ValueError):duka_pairs(a,b,2024,1,100)
        with self.assertRaises(ValueError):
            duka_pairs(b,lzma.compress(CANDLE.pack(7200,101,111,91,121,1.0)),2024,1,100)
        self.assertTrue(duka_urls('EURUSD',2024,1)[0].endswith('/00/BID_candles_hour_1.bi5'))
    def test_explicit_bid_ask_csv(self):
        raw=b'DateTime,BidOpen,BidHigh,BidLow,BidClose,AskOpen,AskHigh,AskLow,AskClose\n2024-01-02 00:00:00,1,1.2,.9,1.1,1.01,1.21,.91,1.11\n'
        p,=csv_pairs(gzip.compress(raw),schema='fxcm',stamp_format='%Y-%m-%d %H:%M:%S')
        self.assertEqual(p.ask,(1.01,1.21,.91,1.11))
        bad=b'time,open,high,low,close,spread\n2024-01-02 00:00,1,1.2,.9,1.1,.01\n'
        with self.assertRaises(ValueError):
            csv_pairs(bad,schema='candl',stamp_format='%Y-%m-%d %H:%M')
        with self.assertRaises(ValueError):
            csv_pairs(raw+raw.splitlines()[1]+b'\n',schema='fxcm',stamp_format='%Y-%m-%d %H:%M:%S')

    def test_ev_documented_gzip(self):
        start=int(dt.datetime(2025,1,6,tzinfo=dt.timezone.utc).timestamp())
        rows=[dict(ts=start+i*3600,o=1.,h=1.2,l=.9,c=1.1,
                   ao=1.01,ah=1.21,al=.91,ac=1.11,v=1.) for i in range(101)]
        encode=lambda x:gzip.compress(json.dumps(x).encode())
        p=ev_pairs(encode(rows),2025)
        cal=Calendar(7,start//60,start//60+101*60,((start//60,start//60+101*60),))
        r=qualify(p,cal,cal.start,cal.end,provider='evtradelabs',symbol='EURUSD',
                  lineage='dukascopy',raw_sha256=['a'*64],mode='native-paired-bar')
        self.assertEqual(r['paired_h1'],101)
        self.assertFalse(r['execution_qualified'])
        self.assertEqual(r['lineage'],'dukascopy')
        bad=dict(rows[0]);del bad['ao']
        with self.assertRaises(ValueError):ev_pairs(encode([bad]),2025)
        with self.assertRaises(ValueError):ev_pairs(encode(rows+[rows[-1]]),2025)

if __name__=='__main__':unittest.main()
