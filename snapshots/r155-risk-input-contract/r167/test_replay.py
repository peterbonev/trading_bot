import datetime as dt
import hashlib
from pathlib import Path
import tempfile
import unittest
import zipfile
from r167.replay import scan,run,encoded,MINUTE,MAX_GAP
from r95.candles import candles

M=MINUTE

def ticks(n,start=0):
    return [(start+i*M,110000000+i*1000,110002000+i*1000) for i in range(n)]


def predictor(n,t,x,h):return [[x[-1]]*21 for _ in range(h)]

class Tests(unittest.TestCase):
    def go(self,rows,end,start=0,evaluate=None,**kw):
        r=scan(rows,'EURUSD',start,start if evaluate is None else evaluate,end,**kw)
        self.assertFalse(r['execution_enabled']);self.assertFalse(r['data_qualified']);self.assertFalse(r['forecast_qualified']);self.assertEqual(r['admission'],'HOLD');return r
    def test_exact_r95_candle_parity(self):
        q=ticks(61);q.insert(2,(M,110003000,110005000));r=self.go(q,61*M)
        b=[(t,x,-1) for t,x,_ in q if t<60*M];a=[(t,x,-1) for t,_,x in q if t<60*M]
        h=hashlib.sha256();counts={}
        for row in candles(b,a,0,60*M,0,100000000,True):
            h.update(encoded(dict(row,epoch=1,symbol='EUR/USD',observed_at_ms=row['end_ms'],diagnostic_only=True,execution_enabled=False)))
            counts[row['frame']]=counts.get(row['frame'],0)+1
        self.assertEqual(r['candle_sha256'],h.hexdigest());self.assertEqual(r['counts']['duplicate_timestamps'],1)
        self.assertEqual(r['candles'],{**dict.fromkeys(r['candles'],0),**counts})
    def test_equal_time_order_and_terminal(self):
        q=[(0,110000000,110002000),(0,110003000,110005000),(M,110010000,110012000)]
        a=self.go(q,2*M);b=self.go([q[1],q[0],q[2]],2*M)
        self.assertNotEqual(a['candle_sha256'],b['candle_sha256']);self.assertEqual(a['candles']['M1'],1);self.assertEqual(a['counts']['terminal_open_minutes'],1)
    def test_gap_short_empty_not_filled(self):
        r=self.go([(0,110000000,110002000),(3*M,110000000,110002000)],4*M)
        self.assertEqual(r['candles']['M1'],3);self.assertEqual(r['complete_candles']['M1'],1);self.assertEqual(r['counts']['evaluation_observed_minutes'],2)
    def test_long_gap_resets(self):
        q=ticks(130)+ticks(3,130*M+MAX_GAP);r=self.go(q,134*M+MAX_GAP,predictor=predictor)
        self.assertEqual(r['counts']['long_gap_resets'],1);self.assertEqual(r['counts']['discarded_open_minutes'],1);self.assertEqual(r['candles']['M1'],131);self.assertEqual(r['forecast_origins']['M1'],2)
    def test_future_and_malformed_rejected(self):
        for rows in ([(-1,1,2)],[(M,1,2),(0,1,2)],[(0,2,1)],[(2*M,1,2)],[(0,True,2)]):
            with self.subTest(rows=rows),self.assertRaises(ValueError):self.go(rows,2*M)
    def test_actual_scheduler_and_technical(self):
        r=self.go(ticks(1000),1000*M,predictor=predictor)
        self.assertEqual(r['forecast_origins'],{'M1':872,'M5':72});self.assertEqual(r['counts']['forecast_ready'],70);self.assertEqual(r['counts']['forecast_failures'],0);self.assertEqual(r['technical_readiness']['M15_momentum'],32)
        self.assertEqual(r['complete_candles']['M1'],999);self.assertEqual(r,self.go(ticks(1000),1000*M,predictor=predictor))
    def test_forecast_missing_and_failed(self):
        a=self.go(ticks(700),700*M);b=self.go(ticks(700),700*M,predictor=lambda *x:[])
        self.assertFalse(a['predictor_invoked']);self.assertTrue(b['predictor_invoked']);self.assertEqual(b['counts']['forecast_attempts'],b['counts']['forecast_failures']);self.assertEqual(b['counts']['forecast_ready'],0);self.assertEqual(a['candle_sha256'],b['candle_sha256'])
    def test_late_quote_no_backdating(self):
        q=[(0,110000000,110002000),(M+1000,110010000,110012000)]
        r=self.go(q,2*M);row=next(candles([(0,110000000,-1)],[(0,110002000,-1)],0,M,0,100000000,True))
        want=hashlib.sha256(encoded(dict(row,epoch=1,symbol='EUR/USD',observed_at_ms=M+1000,diagnostic_only=True,execution_enabled=False))).hexdigest();self.assertEqual(r['candle_sha256'],want)
    def test_warmup_and_evaluation_separate(self):
        r=self.go(ticks(1000),1000*M,evaluate=800*M,predictor=predictor)
        self.assertEqual(r['counts']['evaluation_ticks'],200);self.assertEqual(r['counts']['evaluation_observed_minutes'],200);self.assertLessEqual(r['counts']['forecast_ready'],40)
    def test_empty_is_not_qualification(self):
        r=self.go([],M);self.assertFalse(r['predictor_invoked']);self.assertEqual(sum(r['candles'].values()),0);self.assertEqual(r['counts']['terminal_open_minutes'],0)
    def test_archive_to_original_pipeline(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'DAT_ASCII_EURUSD_T_202607.zip';start=int(dt.datetime(2026,7,31,5,tzinfo=dt.timezone.utc).timestamp()*1000)
            with zipfile.ZipFile(p,'w') as z:z.writestr('DAT_ASCII_EURUSD_T_202607.csv',b'20260731 000000000,1.10000,1.10002,0\n20260731 000100000,1.10001,1.10003,0\n20260731 000100000,1.10002,1.10004,0\n')
            pin=hashlib.sha256(p.read_bytes()).hexdigest();r=run(d,'EURUSD',{'202607':pin},start,start,start+60*M)
            self.assertEqual(r['counts']['ticks'],3);self.assertEqual(r['counts']['duplicate_timestamps'],1);self.assertEqual(r['candles']['M1'],1);self.assertEqual(r['model_status'],'NOT_REQUESTED');self.assertEqual(r['venue'],'histdata_generic_ascii_ticks')
            with self.assertRaisesRegex(ValueError,'ARCHIVE_SHA256'):run(d,'EURUSD',{'202607':'0'*64},start,start,start+60*M)
            with self.assertRaisesRegex(ValueError,'MODEL_HOLD:MODEL_MISSING'):run(d,'EURUSD',{'202607':pin},start,start,start+60*M,model=Path(d)/'missing.onnx')
    def test_calendar_gap_regime_not_relaxed(self):
        # Two separated six-day sessions: H4/D1 regimes cannot warm up to 50 bars.
        q=ticks(6*1440)+ticks(6*1440,8*1440*M)
        r=self.go(q,14*1440*M)
        self.assertEqual(r['counts']['long_gap_resets'],1);self.assertNotIn('H4_regime',r['technical_readiness']);self.assertNotIn('D1_regime',r['technical_readiness']);self.assertEqual(r['counts'].get('technical_nominations',0),0)

if __name__=='__main__':unittest.main(verbosity=2)
