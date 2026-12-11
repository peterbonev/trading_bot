import unittest
from r150.scheduler import Scheduler,M
from r150.worker import Worker
class Fake:
    def __init__(self):self.completed={};self.held=False;self.calls=[];self.epoch=None
    def reset(self,e):self.epoch=e;self.completed.clear()
    def drain(self):pass
    def submit(self,*x):self.calls.append(x);return True
def row(n,t):
    return dict(frame='M'+str(n),start_ms=t-n*M,end_ms=t,observed_at_ms=t,full_window=True,all_minutes_mid_observed=True,mid2=[220000000]*4,mid2_scale=200000000)
class Tests(unittest.TestCase):
    def setUp(self):
        self.w=Fake();self.s=Scheduler(self.w)
        for i in range(1,651):
            rows=[row(1,i*M)]
            if i%5==0:rows.append(row(5,i*M))
            self.s.push(1,'EUR/USD',rows)
    def test_priority(self):
        self.assertEqual(self.w.calls[-1][2:4],(5,650*M))
        self.assertTrue(any(x[2]==1 for x in self.w.calls))
        self.assertTrue(all(x[2]==5 for x in self.w.calls if x[3]>=640*M and x[3]%(5*M)==0))
    def populate(self,late=False):
        for n in (1,5):
            for j in (1,2):
                t=650*M-j*n*M
                self.w.completed[(1,'EUR/USD',n,t)]=([[1.1]*21]*7,100,201 if late else 100,t,0,1)
    def test_evidence(self):
        self.populate();e=self.s.evidence('EUR/USD',650*M,650*M,200)
        self.assertIsNotNone(e);self.assertEqual(e[5].current_origin,645*M)
    def test_late(self):
        self.populate(True);self.assertIsNone(self.s.evidence('EUR/USD',650*M,650*M,200))
    def test_missing(self):
        self.populate();del self.w.completed[(1,'EUR/USD',5,645*M)]
        self.assertIsNone(self.s.evidence('EUR/USD',650*M,650*M,200))
    def test_reset(self):
        self.populate();self.s.reset(2);self.assertFalse(self.w.completed);self.assertFalse(self.s.history)
    def test_warmup_and_bounds(self):
        self.assertLessEqual(len(self.s.history[('EUR/USD',1)]),258)
        self.assertEqual(len(self.w.calls[0][-1]),256)
        self.assertEqual(self.w.calls[0][3],128*M)
if __name__=='__main__':unittest.main(verbosity=2)
