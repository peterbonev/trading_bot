import unittest
from dataclasses import replace
from technical import *
from fibonacci import Pivot,Swing,Event

class Tests(unittest.TestCase):
    def features(self,sign=1,n=60):
        a=Indicators('H1');return [a.push(i*HOUR,100+sign*i,101+sign*i,99+sign*i,100+sign*i) for i in range(1,n+1)]
    def test_up(self):
        x=self.features()[-1];self.assertEqual((x.rsi,x.adx,x.di,x.regime,x.atr),(100,100,1,1,2));self.assertAlmostEqual(x.roc,100*(160/148-1))
    def test_down(self):
        x=self.features(-1)[-1];self.assertEqual((x.rsi,x.adx,x.di,x.regime),(0,100,-1,-1))
    def test_flat(self):
        a=Indicators('H1');x=[a.push(i*HOUR,100,100,100,100) for i in range(1,61)][-1];self.assertEqual((x.rsi,x.adx,x.di,x.atr,x.bb_sd),(50,0,0,0,0))
    def test_warmup(self):
        x=self.features();self.assertIsNone(x[13].atr);self.assertEqual(x[14].atr,2);self.assertIsNone(x[26].adx);self.assertEqual(x[27].adx,100);self.assertIsNone(x[32].hist);self.assertIsNotNone(x[33].hist);self.assertEqual(x[48].regime,0)
    def test_bb(self):
        x=self.features()[-1];self.assertEqual(x.bb_mean,150.5);self.assertAlmostEqual(x.bb_sd,pstdev(range(141,161)))
    def test_gap_momentum(self):
        a=Indicators('H1');[a.push(i*HOUR,100,101,99,100) for i in range(1,61)];self.assertIsNone(a.push(62*HOUR,100,101,99,100).momentum)
    def test_bad_input(self):
        a=Indicators('H1');a.push(HOUR,100,101,99,100)
        for t in (HOUR,HOUR+1):
            with self.assertRaises(ValueError):a.push(t,100,101,99,100)
    def test_evidence_no_future(self):
        t=48*HOUR;x=self.features()[-1];f={k:{t:replace(x,at=t)} for k in FRAMES};self.assertIsNotNone(evidence(t,f));f['M15']={t+15*M:replace(x,at=t+15*M)};self.assertIsNone(evidence(t,f))
    def test_plan(self):
        t=60*HOUR;s=Swing(Pivot(0,-1,90),Pivot(HOUR,1,110));e=Event(t,s,500,1,'B',100);x=replace(self.features()[-1],atr=2,bb_mean=105,bb_sd=6,adx=30)
        p=geometry(e,x,100.5,(99,),0);self.assertIsNotNone(p);self.assertEqual((p.strategy,p.horizon_minutes),('LONG_B',120));self.assertAlmostEqual(p.target,115.44)
        short=replace(e,direction=-1);y=replace(x,bb_mean=95);p=geometry(short,y,99.5,(101,),0);self.assertEqual(p.strategy,'SHORT_B');self.assertAlmostEqual(p.target,84.56)
    def test_correction(self):
        t=60*HOUR;s=Swing(Pivot(0,-1,90),Pivot(HOUR,1,110));e=Event(t,s,500,1,'A',100);x=replace(self.features()[-1],atr=2,bb_mean=100,bb_sd=5,adx=30)
        p=geometry(e,x,100.5,(99,),0);self.assertEqual((p.strategy,p.horizon_minutes,p.target),('LONG_A',60,102.36));self.assertIsNone(geometry(e,x,100.5,(99,),1000))
    def test_geometry_rejections(self):
        t=60*HOUR;s=Swing(Pivot(0,-1,90),Pivot(HOUR,1,110));e=Event(t,s,500,1,'B',100);x=replace(self.features()[-1],atr=2,bb_mean=105,bb_sd=6,adx=30)
        for z in (replace(x,at=t+HOUR),replace(x,atr=0),replace(x,bb_sd=0),replace(x,bb_mean=150)):self.assertIsNone(geometry(e,z,100.5,(99,),0))
        self.assertIsNone(geometry(e,x,104,(99,),0))
    def test_proposal_invalid_availability(self):
        r=dict(frame='H1',available_at_ms=HOUR,end_ms=HOUR,start_ms=0,full_window=True,mid2=[200,202,198,200],mid2_scale=2)
        with self.assertRaises(ValueError):list(proposals([r,r]))
        with self.assertRaises(ValueError):list(proposals([dict(r,end_ms=2*HOUR)]))

    def test_future_prefix(self):
        a=Indicators('H1');prefix=[a.push(i*HOUR,100+i,101+i,99+i,100+i) for i in range(1,61)]
        a.push(61*HOUR,500,501,499,500);self.assertEqual(prefix,self.features())
    def test_actual_gate_hold(self):
        import tempfile,json,hashlib
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'r95'))
        from candles import candles,FRAMES as ALL_FRAMES
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);ident=dict(venue='pepperstone_demo',symbol='XAUUSD',contract='fixture',start_ms=0,end_ms=M)
            h=dict(kind='R95_CANDLES1',**ident,frame_alignment='UTC',market_coverage_verified=False,paired=False,price_scale=100000)
            rows=list(candles([(0,100,-1)],[(0,102,-1)],0,M,1000,100000))
            raw=b''.join((json.dumps(x)+'\n').encode() for x in [h,*rows]);c=p/'c'
            c.write_bytes(raw+(json.dumps(dict(kind='END',counts={f:sum(r['frame']==f for r in rows) for f in ALL_FRAMES},content_sha256=hashlib.sha256(raw).hexdigest()))+'\n').encode())
            cal=p/'cal';cal.write_text(json.dumps(dict(kind='R96_CALENDAR1',**ident,intervals=[dict(start_ms=0,end_ms=M,state='OPEN',source='synthetic')])))
            r=run(c,cal,hashlib.sha256(cal.read_bytes()).hexdigest(),None,None)
            self.assertEqual((r['decision'],r['candidates']),('HOLD',[]))

if __name__=='__main__':unittest.main()
