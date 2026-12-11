import unittest,tempfile,sqlite3,os
from pathlib import Path
from dataclasses import replace
from types import SimpleNamespace
from events import *
from protection import Position,alert,tighten,bands
from orchestrator import Orchestrator,replay,ExposureEvidence
from candles import candles
M=60000
P=110000000
def q(i,t,ep=1,s='EUR/USD',bid=P):return Quote(ep,i,s,t,bid,bid+2000)
class Tests(unittest.TestCase):
    def test_batch_parity(self):
        ticks=[q(i+1,t,bid=P+i*1000) for i,t in enumerate((0,100,60000,180000,299999,300000))]
        st=Stream(1,'EUR/USD');out=[]
        for x in ticks:out+=st.push(x)
        ref=list(candles([(x.at,x.bid,-1) for x in ticks[:-1]],[(x.at,x.ask,-1) for x in ticks[:-1]],0,300000,0,SCALE,True))
        self.assertEqual([{k:r[k] for k in z} for r,z in zip(out,ref)],ref)
        self.assertEqual(len(out),len(ref));self.assertEqual(out[-1]['frame'],'M5')
    def test_prefix_and_no_flush(self):
        s=Stream(1,'EUR/USD');self.assertEqual(s.push(q(1,0)),[])
        self.assertEqual(s.push(q(2,59999)),[])
        r=s.push(q(3,60003));self.assertEqual(r[0]['observed_at_ms'],60003)
        self.assertEqual(r[0]['available_at_ms'],60000)
        self.assertEqual(r[0]['bid'],[P]*4)
    def test_missing(self):
        s=Stream(1,'EUR/USD');s.push(q(1,0));r=s.push(q(2,5*M))
        self.assertEqual(sum(x['status']=='NO_EVENTS' for x in r if x['frame']=='M1'),4)
        self.assertFalse(r[-1]['all_minutes_mid_observed'])
    def test_partial(self):
        s=Stream(1,'EUR/USD');s.push(q(1,4*M));r=s.push(q(2,5*M))
        self.assertFalse(r[-1]['full_window'])
    def test_regression(self):
        for bad in (q(1,2),q(2,0),q(2,2,ep=2),q(2,2,s='GBP/USD'),q(2,MAX_GAP+2)):
            s=Stream(1,'EUR/USD');s.push(q(1,1))
            with self.assertRaises(ValueError):s.push(bad)
            self.assertTrue(s.hold)
    def test_epoch(self):
        o=Orchestrator();o.push(q(1,0));o.push(q(2,M))
        self.assertEqual(o.push(q(1,2*M,ep=2))['candles'],[])
        with self.assertRaises(ValueError):o.push(q(3,3*M,ep=1))
        self.assertTrue(o.held)
    def test_symbols(self):
        o=Orchestrator();o.push(q(1,0));o.push(q(2,0,s='GBP/USD'))
        r=o.push(q(3,M));self.assertEqual(r['candles'][0]['symbol'],'EUR/USD')
        self.assertEqual(o.push(q(4,M,s='GBP/USD'))['candles'][0]['symbol'],'GBP/USD')
    def test_indicator_reset(self):
        o=Orchestrator()
        for i in range(31):o.push(q(i+1,i*M,bid=P+i*100))
        t=o.tech['EUR/USD'];self.assertEqual(t.ind['M15'].n,2)
        o.push(q(32,45*M));self.assertEqual(t.ind['M15'].n,0)
        self.assertFalse(t.features['M15'])
    def test_higher_frames(self):
        s=Stream(1,'EUR/USD');r=[]
        for i in range(1441):r+=s.push(q(i+1,i*M))
        self.assertEqual({f:sum(x['frame']==f for x in r) for f in FRAMES},{'M1':1440,'M5':288,'M15':96,'H1':24,'H4':6,'D1':1})
        self.assertTrue(all(x['full_window'] and x['all_minutes_mid_observed'] and not x['market_coverage_verified'] for x in r))
    def pos(self):return Position(1,'EUR/USD',1000,0,120*M,P-100000,P+200000,P-50000,P+50000,'LONG_B',1)
    def check_alert(self,p,quote,**kw):
        args=dict(observed_amount=p.amount,trade_generation=1,trade_online=True,feed_online=True,receipt_age_ms=1,max_age_ms=2000)
        args.update(kw);r=alert(p,quote,**args);self.assertFalse(r['execution_enabled']);return r['reason']
    def test_protection(self):
        p=self.pos()
        self.assertEqual(self.check_alert(p,q(1,1)),'MONITOR')
        self.assertEqual(self.check_alert(p,q(2,2,bid=P-100000)),'STOP_BREACHED')
        self.assertEqual(self.check_alert(p,q(2,2,bid=P-50000)),'LOWER_BAND')
        self.assertEqual(self.check_alert(p,q(2,2,bid=P+50000)),'UPPER_BAND')
        self.assertEqual(self.check_alert(p,q(2,120*M)),'TIME')
        self.assertEqual(self.check_alert(p,q(2,120*M,bid=P-100000)),'STOP_BREACHED')
        self.assertEqual(self.check_alert(p,q(2,2),observed_amount=0),'FLAT_OBSERVED')
        for kw in ({'observed_amount':None},{'observed_amount':2000},{'feed_online':False},{'trade_generation':2},{'receipt_age_ms':2001}):
            self.assertEqual(self.check_alert(p,q(2,2),**kw),'HOLD_UNKNOWN')
    def test_short(self):
        p=replace(self.pos(),amount=-1000,stop=P+100000,target=P-200000,sleeve='SHORT_B')
        self.assertEqual(self.check_alert(p,q(1,1,bid=P+98000)),'STOP_BREACHED')
        self.assertEqual(self.check_alert(p,q(1,1,bid=P+48000)),'UPPER_BAND')
        self.assertEqual(self.check_alert(p,q(1,1,bid=P-52000)),'LOWER_BAND')
    def test_trailing(self):
        p=self.pos();c=SimpleNamespace(at=M,low=1.0998,high=1.1002,atr=.0005,sd=.0002,close=1.1)
        r=tighten(p,c,M,1000);self.assertGreater(r.stop,p.stop)
        self.assertEqual(tighten(p,c,M-1,1000),p)
        self.assertEqual(tighten(replace(p,sleeve='LONG_A'),c,M,1000).stop,p.stop)
        self.assertEqual(tighten(r,c,M,1000),r)
    def test_bands(self):
        s=Stream(1,'EUR/USD');rows=[]
        for i in range(20*60+1):rows.extend(x for x in s.push(q(i+1,i*M,bid=P+i*100)) if x['frame']=='H1')
        lo,hi=bands(rows,20*60*M);self.assertLess(lo,hi)
        with self.assertRaises(ValueError):bands(rows[:-1],20*60*M)
        with self.assertRaises(ValueError):bands([*rows[:-1],dict(rows[-1],observed_at_ms=20*60*M+1)],20*60*M)
    def test_orchestrated_exit(self):
        o=Orchestrator();o.push(q(1,0));o.register_fixture(self.pos())
        e=ExposureEvidence(1000,1,True,True,1)
        r=o.push(q(2,1,bid=P-100000),e,entry_blocked=True)
        self.assertEqual(r['alerts'][0]['reason'],'STOP_BREACHED')
        self.assertTrue(r['entry_blocked']);self.assertFalse(r['execution_enabled'])
        self.assertIn('EUR/USD',o.positions)
        r=o.push(q(3,2),replace(e,amount=0))
        self.assertEqual(r['alerts'][0]['reason'],'FLAT_OBSERVED')
        self.assertNotIn('EUR/USD',o.positions)
    def test_orchestrated_epoch(self):
        o=Orchestrator();o.push(q(1,0));o.register_fixture(self.pos())
        r=o.push(q(1,M,ep=2))
        self.assertEqual(r['alerts'][0]['reason'],'HOLD_UNKNOWN')
        self.assertFalse(o.positions)
    def test_missing_exposure(self):
        o=Orchestrator();o.push(q(1,0));o.register_fixture(self.pos())
        self.assertEqual(o.push(q(2,1))['alerts'][0]['reason'],'HOLD_UNKNOWN')
    def test_target(self):
        p=replace(self.pos(),upper=P+300000)
        self.assertEqual(self.check_alert(p,q(1,1,bid=P+200000)),'TARGET_REACHED')
    def test_journal(self):
        from orchestrator import accepted
        def pack(f,g=()):
            enc=lambda rows:''.join(f'{k}={len(str(v))}:{v};' for k,v in rows)
            return enc(f)+''.join('['+enc(x)+']' for x in g)
        with tempfile.TemporaryDirectory() as name:
            path=Path(name)/'events.sqlite';db=sqlite3.connect(path);os.chmod(path,0o600)
            db.executescript('CREATE TABLE epochs(id INTEGER,channel TEXT); CREATE TABLE events(epoch INTEGER,seq INTEGER,kind TEXT,payload TEXT); CREATE TABLE accepted_books(epoch INTEGER,seq INTEGER); INSERT INTO epochs VALUES(1,"F");')
            for seq,t,mark in [(1,'12:00:00',True),(2,'12:00:30',False),(3,'12:01:00',True)]:
                raw=pack([(35,'W'),(34,seq),(52,'20261130-'+t),(55,'EUR/USD'),(268,2)], [[(269,0),(270,'1.1'),(271,'1000')],[(269,1),(270,'1.10002'),(271,'1000')]])
                db.execute('INSERT INTO events VALUES(1,?,"W",?)',(seq,raw))
                if mark:db.execute('INSERT INTO accepted_books VALUES(1,?)',(seq,))
            db.commit();db.close()
            self.assertEqual([x.sequence for x in accepted(name)],[1,3])
            r=replay(name);self.assertEqual(r['observations'],2);self.assertEqual(r['completed_candles'],{'M1':1});self.assertFalse(r['execution_enabled'])
if __name__=='__main__':unittest.main(verbosity=2)
