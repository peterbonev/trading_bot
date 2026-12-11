import unittest
from events import MINUTE,SCALE
from forecast import Scheduler
from orchestrator import Orchestrator,ExposureEvidence
from protection import Position
from test_events import q,P
M=MINUTE
def row(n,t,observed=None,good=True):
    return dict(frame='M'+str(n),start_ms=t-n*M,end_ms=t,observed_at_ms=t if observed is None else observed,full_window=True,all_minutes_mid_observed=good,mid2=[2*P]*4,mid2_scale=2*SCALE)
def predict(n,t,x,h):return [[x[-1]]*21 for _ in range(h)]
class Tests(unittest.TestCase):
    def warmed(self,p=predict):
        s=Scheduler(p)
        for i in range(1,651):
            rows=[row(1,i*M)]
            if i%5==0:rows.append(row(5,i*M))
            s.push(rows)
        return s
    def test_alignment(self):
        s=self.warmed();t=650*M;e=s.evidence(t,t);self.assertIsNotNone(e)
        for n in (1,5):
            self.assertEqual((e[n].current_origin,e[n].prior_origin),(t-n*M,t-2*n*M))
            self.assertEqual(len(e[n].past),20);self.assertEqual(len(e[n].current),7)
        self.assertLessEqual(len(s.closes[1]),258);self.assertLessEqual(len(s.pred[1]),4)
    def test_warmup(self):
        calls=[];s=Scheduler(lambda *args:(calls.append(args) or predict(*args)))
        for i in range(1,128):s.push([row(1,i*M)])
        self.assertEqual(calls,[]);s.push([row(1,128*M)]);self.assertEqual(len(calls),1)
        self.assertIsNone(s.evidence(128*M,128*M))
    def test_missing_origin(self):
        s=self.warmed(lambda n,t,x,h:[] if n==5 and t==645*M else predict(n,t,x,h))
        self.assertIsNone(s.evidence(650*M,650*M));self.assertEqual(s.failures,1)
    def test_future_availability(self):
        s=Scheduler(predict)
        for i in range(1,651):
            rows=[row(1,i*M)]
            if i%5==0:rows.append(row(5,i*M,observed=651*M if i==645 else i*M))
            s.push(rows)
        self.assertIsNone(s.evidence(650*M,650*M))
    def test_gap(self):
        s=self.warmed();s.push([row(1,651*M,good=False)])
        self.assertNotIn(651*M,s.closes[1])
    def test_epoch_reset(self):
        o=Orchestrator(predict);o.push(q(1,0));o.push(q(2,M))
        self.assertTrue(o.schedulers['EUR/USD'].closes[1])
        o.push(q(1,2*M,ep=2));self.assertFalse(o.schedulers['EUR/USD'].closes[1])
    def test_predictor_failure_exit(self):
        def fail(*args):raise RuntimeError('fixture model absent')
        o=Orchestrator(fail)
        for i in range(129):o.push(q(i+1,i*M))
        p=Position(1,'EUR/USD',1000,128*M,130*M,P-100000,P+200000,P-50000,P+50000,'LONG_B',1)
        o.register_fixture(p)
        r=o.push(q(130,129*M,bid=P-100000),ExposureEvidence(1000,1,True,True,1))
        self.assertEqual(r['alerts'][0]['reason'],'STOP_BREACHED');self.assertGreater(o.schedulers['EUR/USD'].failures,0)
        self.assertFalse(r['execution_enabled']);self.assertTrue(r['forecast_failed'])
if __name__=='__main__':unittest.main(verbosity=2)
