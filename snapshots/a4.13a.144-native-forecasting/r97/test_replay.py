import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from replay import *

T=dt.datetime(2026,1,1,tzinfo=UTC)

def series(step,n=300):
    return {T-dt.timedelta(hours=step*i):(100.,101.,99.,100.) for i in range(1,n+1)}

class Fake:
    def __init__(self):self.calls=[]
    def predict(self,x,h):
        self.calls.append((x.copy(),h));return np.tile(np.linspace(100,101,21),(len(x),h,1))

class Tests(unittest.TestCase):
    def test_alignment(self):
        b={'H1':series(1),'H4':series(4),'D1':{}}
        for i in range(4):b['H1'][T+dt.timedelta(hours=i)]=(100,101,99,100)
        origins=[dict(at=T+dt.timedelta(hours=i),direction=1,price=100.,atr=1.) for i in range(5)]
        f=Fake();r=forecast_rows(b,origins,f)
        self.assertEqual([x['h4_available'] for x in r],[True,False,False,False,False])
        self.assertEqual([h for x,h in f.calls],[4,3])
    def test_no_future_mutation(self):
        b={'H1':series(1),'H4':series(4),'D1':{}};o=[dict(at=T,direction=1,price=100.,atr=1.)]
        f=Fake();r=forecast_rows(b,o,f);b['H1'][T]=(999,999,999,999);g=Fake()
        self.assertEqual(r,forecast_rows(b,o,g));self.assertTrue(np.array_equal(f.calls[0][0],g.calls[0][0]))
    def test_no_context(self):
        f=Fake();r=forecast_rows({'H1':{},'H4':{}},[dict(at=T,direction=1,price=100.,atr=1.)],f)
        self.assertEqual(r[0]['state'],'UNKNOWN');self.assertEqual(f.calls,[])
    def test_duplicate_origins(self):
        o=dict(at=T,direction=1,price=100.,atr=1.)
        with self.assertRaises(ValueError):forecast_rows({'H1':{},'H4':{}},[o,o],Fake())
    def test_atr_warmup(self):
        rows={T+dt.timedelta(hours=i):(100+i,101+i,99+i,100+i) for i in range(60)}
        x=indicators(rows);self.assertIsNone(x[T+dt.timedelta(hours=12)][1]);self.assertEqual(x[T+dt.timedelta(hours=13)][1],2);self.assertEqual(x[T+dt.timedelta(hours=49)][2],1)
    def test_schedule_no_stale_regime(self):
        b={f:{} for f in ('H1','H4','D1')};ms=int(T.timestamp()*1000)
        r=list(schedule(b,ms,ms+HOUR));self.assertEqual(r[0]['direction'],0);self.assertIsNone(r[0]['price'])
    def test_gate_blocks_before_model(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'c';p.write_text('fixture')
            with patch('replay.audit',return_value={'decision':'HOLD'}):
                r=run(p,None,None,None,None,None,lambda _:self.fail('model loaded before admission'))
            self.assertEqual(r['decision'],'HOLD');self.assertEqual(r['warnings'],[])
    def test_completed_only(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'c';ms=int(T.timestamp()*1000);r=dict(frame='H1',full_window=True,mid2=[200,202,198,200],mid2_scale=2,start_ms=ms)
            p.write_text('\n'.join(json.dumps(x) for x in [{},r,{**r,'start_ms':ms+HOUR,'full_window':False},{**r,'start_ms':ms+2*HOUR,'mid2':None},{'kind':'END'}]));self.assertEqual(load_completed(p)['H1'],{T:(100,101,99,100)})
    def test_real_gate_hold(self):
        sys.path.insert(0,str(ROOT/'r95'))
        from candles import candles, FRAMES
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);ident=dict(venue='pepperstone_demo',symbol='XAUUSD',contract='fixture',start_ms=0,end_ms=60000)
            head=dict(kind='R95_CANDLES1',**ident,frame_alignment='UTC',market_coverage_verified=False,paired=False,price_scale=100000)
            rows=list(candles([(0,100,-1)],[(0,102,-1)],0,60000,1000,100000))
            raw=b''.join((json.dumps(x)+'\n').encode() for x in [head,*rows])
            c=p/'c';c.write_bytes(raw+(json.dumps(dict(kind='END',counts={f:sum(r['frame']==f for r in rows) for f in FRAMES},content_sha256=hashlib.sha256(raw).hexdigest()))+'\n').encode())
            cal=p/'cal';cal.write_text(json.dumps(dict(kind='R96_CALENDAR1',**ident,intervals=[dict(start_ms=0,end_ms=60000,state='OPEN',source='synthetic')])))
            r=run(c,cal,hashlib.sha256(cal.read_bytes()).hexdigest(),None,None,None,lambda _:self.fail('model loaded before admission'))
            self.assertEqual(r['decision'],'HOLD');self.assertIn('LESS_THAN_120_CALENDAR_DAYS',r['audit']['reasons'])
    def test_bad_model_shape(self):
        class Wrong:
            def predict(self,x,h):return np.zeros((len(x),h,20))
        with self.assertRaises(ValueError):forecast_rows({'H1':series(1),'H4':series(4)},[dict(at=T,direction=1,price=100.,atr=1.)],Wrong())

if __name__=='__main__':unittest.main()
