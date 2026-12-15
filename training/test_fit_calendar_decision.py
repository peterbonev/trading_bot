import unittest
from dataclasses import replace
import numpy as np
import torch
from fit_calendar_decision import Fold, WIDTHS, fit_policy, evaluate

def sample(kind,start,seed,n=96):
    r=np.random.default_rng(seed); classes=3 if kind=='entry' else 4
    a=np.arange(n)%classes;r.shuffle(a);x=np.zeros((n,WIDTHS[kind][0]));x[:,:classes]=r.normal(0,.1,(n,classes));x[np.arange(n),a]+=2
    h=np.where(a!=0,1,0) if kind=='entry' else np.zeros(n,dtype=int)
    s=np.where(a!=0 if kind=='entry' else a==2,1.,0.);t=np.where(a!=0 if kind=='entry' else (a==1)|(a==2),2.,0.)
    i=start+np.arange(n)*3
    return Fold('synthetic-venue','a'*64,x,a,h,s,t,np.stack((i,i+1,i+2),1))

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls): torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
    def test_fit(self):
        for kind in WIDTHS:
            with self.subTest(kind=kind):
                tr,va,te=(sample(kind,1000,1),sample(kind,2000,2),sample(kind,3000,3))
                m,r=fit_policy(kind,tr,va,expert_fit_end=500,seed=13,epochs=200,lr=.003)
                q=evaluate(m,kind,te,scope=r['scope'],expert_sha256=r['expert_sha256'],fit_end=r['fit_end'])
                print(kind,'holdout',q,'calibration loss',r['history'][0],r['calibration_loss'],'weights',len(m.native()))
                self.assertGreater(q['action_accuracy'],.95)
                self.assertLess(r['calibration_loss'],r['history'][0])
                self.assertEqual(len(m.native()),sum((a+1)*b for a,b in zip(WIDTHS[kind],WIDTHS[kind][1:])))
                if kind=='entry':
                    self.assertTrue((m.layers[-1].weight[9:]==0).all());self.assertTrue((m.layers[-1].bias[9:]==0).all())
    def test_overlap(self):
        tr=sample('entry',1000,1)
        with self.assertRaises(ValueError):fit_policy('entry',tr,tr,expert_fit_end=500,seed=1)
    def test_scope(self):
        tr=sample('entry',1000,1);va=replace(sample('entry',2000,2),scope='other')
        with self.assertRaises(ValueError):fit_policy('entry',tr,va,expert_fit_end=500,seed=1)
    def test_invalid_labels(self):
        tr=sample('position',1000,1);tr.stop[tr.action==0]=1
        with self.assertRaises(ValueError):fit_policy('position',tr,sample('position',2000,2),expert_fit_end=500,seed=1)
    def test_holdout_overlap(self):
        tr=sample('entry',1000,1);va=sample('entry',2000,2)
        m,r=fit_policy('entry',tr,va,expert_fit_end=500,seed=1,epochs=1)
        with self.assertRaises(ValueError):evaluate(m,'entry',va,scope=r['scope'],expert_sha256=r['expert_sha256'],fit_end=r['fit_end'])

if __name__=='__main__': unittest.main(verbosity=2)
