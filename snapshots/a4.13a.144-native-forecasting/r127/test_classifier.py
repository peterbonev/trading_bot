import unittest
import numpy as np
from r127.classifier import classify,admission,Evidence
from r126.recovery import State

class TestClassification(unittest.TestCase):
 def setUp(self):
  self.state=State(at=300000,data=False,shock=True)
  self.x=100*np.exp(np.r_[np.zeros(251),[2,4,6,8,10]]/10000)
  self.c=dict(s='LONG_B',d=1,states={'5':{'direction':1}},decisions={'5':dict(reason='OK',support={'5':2},adverse={'1':0})})
 def test_breakout_both_directions(self):
  self.assertEqual(classify(self.x,self.state).label,'DIRECTIONAL_BREAKOUT')
  e=classify(10000/self.x,self.state);self.assertEqual((e.label,e.direction),('DIRECTIONAL_BREAKOUT',-1))
 def test_fresh_shock(self):
  x=self.x.copy();x[-1]*=1.01
  self.assertEqual(classify(x,self.state).label,'FRESH_SHOCK')
 def test_one_spike(self):
  x=self.x.copy();x[-5:]=100*np.exp(np.array([10,10,10,10,10])/10000)
  self.assertEqual(classify(x,self.state).label,'UNSTABLE_ABNORMALITY')
 def test_noise(self):
  x=self.x.copy();x[-5:]=100*np.exp(np.array([6,-6,6,-6,1])/10000)
  self.assertNotEqual(classify(x,self.state).label,'DIRECTIONAL_BREAKOUT')
 def test_data_gap(self):
  x=self.x.copy();x[-23]=np.nan
  self.assertEqual(classify(x,self.state).label,'DATA_UNREADY')
 def test_reduced_risk(self):
  e=classify(self.x,self.state)
  self.assertEqual(admission(.5,self.state,e,self.c,[]),(.25,'BREAKOUT_EXCEPTION'))
  self.assertEqual(admission(0,self.state,e,self.c,[]),(0.,'ORIGINAL_VETO'))
 def test_strict_confirmation(self):
  c=dict(self.c,decisions={'5':dict(reason='OK',support={'5':1},adverse={'1':0})})
  e=classify(self.x,self.state)
  self.assertEqual(admission(1,self.state,e,c,[])[0],0)
  self.assertEqual(admission(1,self.state,e,c,[],strict=False)[0],.5)
  self.assertEqual(admission(1,self.state,e,self.c,['ADVERSE_FORECAST'])[0],0)
 def test_vetoes_and_exit(self):
  e=classify(self.x,self.state)
  for flag in ('DATA_INVALID','CHOPPY','UNCONFIRMED_CORRECTION'):
   self.assertEqual(admission(1,self.state,e,self.c,[flag])[0],0)
   self.assertEqual(admission(1,self.state,e,self.c,[flag],protective_exit=True)[0],1)
  self.assertEqual(admission(1,self.state,e,dict(self.c,s='LONG_A'),[])[0],0)
  self.assertEqual(admission(1,self.state,e,dict(self.c,d=-1),[])[0],0)
 def test_normal(self):
  s=State(at=300000,data=False)
  e=classify(self.x,s);self.assertEqual(e.label,'NORMAL')
  self.assertEqual(admission(.5,s,e,self.c,[])[0],.5)
 def test_no_data_override(self):
  e=classify(self.x,self.state)
  self.assertEqual(admission(1,State(data=True),e,self.c,[])[0],0)
if __name__=='__main__':unittest.main()
