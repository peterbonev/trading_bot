import unittest
from dataclasses import replace
from hashlib import sha256
import numpy as np
import torch
from fit_calendar_decision import fit_policy
from test_fit_calendar_decision import sample
from fit_calendar_economics import Outcomes, fit_economics

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        torch.set_num_threads(1);torch.use_deterministic_algorithms(True)
        cls.model,cls.policy=fit_policy('entry',sample('entry',1000,1),sample('entry',2000,2),expert_fit_end=500,seed=13,epochs=200)
        cls.tr=cls.outcomes(3000,3);cls.va=cls.outcomes(4000,4)
    @classmethod
    def outcomes(cls,start,seed):
        f=sample('entry',start,seed);m=f.action!=0;a=f.action[m];i=f.intervals[m]
        return Outcomes(f.scope,cls.policy['weights_sha256'],'b'*64,f.x[m],a,np.where(a==1,10.,-5.),i,
            tuple(sha256(str(v).encode()).hexdigest() for v in i[:,1]))
    def test_fit(self):
        out,r=fit_economics(self.model,self.policy,self.tr,self.va,epochs=500,lr=.01)
        x=torch.tensor(self.va.x,dtype=torch.float64)
        with torch.no_grad():
            before=self.model(x);after=out(x)
            self.assertTrue(torch.equal(before[:,:9],after[:,:9]))
            self.assertTrue((before[:,9:]==0).all())
        self.assertLess(r['brier'],.03);self.assertLess(r['net_bps_mae'],1.)
        self.assertFalse(r['economic_qualified']);self.assertFalse(r['production_qualified'])
        print('economic fixture calibration',r['brier'],r['net_bps_mae'])
    def test_overlap(self):
        with self.assertRaises(ValueError):fit_economics(self.model,self.policy,self.tr,self.tr)
    def test_wrong_action(self):
        with self.assertRaises(ValueError):fit_economics(self.model,self.policy,replace(self.tr,action=3-self.tr.action),self.va)
    def test_wrong_cost(self):
        with self.assertRaises(ValueError):fit_economics(self.model,self.policy,self.tr,replace(self.va,cost_sha256='c'*64))
    def test_no_losses(self):
        with self.assertRaises(ValueError):fit_economics(self.model,self.policy,replace(self.tr,net_bps=np.ones(len(self.tr.x))),self.va)

if __name__=='__main__':unittest.main(verbosity=2)
