import unittest
import numpy as np
from r125.blockers import evidence,entry_flags,restrict,ALL,SAFETY

class BlockerTests(unittest.TestCase):
 def setUp(self):
  self.x=100*np.exp(np.arange(-255,1)*.0001)
  self.q=np.tile(np.linspace(100.01,100.05,5)[:,None],(1,21))+np.linspace(-.005,.005,21)
 def ev(self,x=None,q=None,d=1,s='B'):
  a=self.x if x is None else x
  return evidence(a,self.q if q is None else q,a[-1],d,s)
 def test_good_entry(self):
  ev=self.ev()
  self.assertTrue(ev['valid'])
  self.assertEqual(entry_flags(ev,100,99.9,1,1),[])
  self.assertEqual(restrict(.5,[]),.5)
 def test_missing_and_invalid(self):
  for j in (0,-1):
   x=self.x.copy()
   if j==0:x[:129]=np.nan
   else:x[-1]=np.nan
   ev=self.ev(x=x)
   self.assertEqual(ev['flags'],['DATA_INVALID'])
   self.assertEqual(restrict(1,ev['flags'],()),0)
  for q in (self.q[:4],np.full((5,21),np.nan),-self.q,self.q[:,::-1]):
   self.assertFalse(self.ev(q=q)['valid'])
 def test_shock(self):
  x=self.x.copy();x[-1]*=1.01
  self.assertIn('RECENT_SHOCK',self.ev(x=x)['flags'])
  self.assertIn('VOLATILITY_EXPANSION',self.ev(x=x)['flags'])
 def test_chop(self):
  x=100*np.exp((np.arange(256)%2)*.0001)
  self.assertIn('CHOPPY',self.ev(x=x)['flags'])
 def test_correction(self):
  self.assertIn('UNCONFIRMED_CORRECTION',self.ev(d=-1,s='A')['flags'])
  self.assertNotIn('UNCONFIRMED_CORRECTION',self.ev(d=-1,s='B')['flags'])
 def test_adverse(self):
  self.assertIn('ADVERSE_FORECAST',self.ev(d=-1)['flags'])
  self.assertNotIn('ADVERSE_FORECAST',self.ev()['flags'])
 def test_stop_conflict_and_cost(self):
  q=self.q.copy();q[:,0:2]=99.8
  flags=entry_flags(self.ev(q=q),100,99.9,1,6)
  self.assertIn('STOP_RANGE_CONFLICT',flags);self.assertIn('EDGE_BELOW_COST',flags)
 def test_short_stop_conflict(self):
  q=self.q.copy();q[:,19:]=100.2
  self.assertIn('STOP_RANGE_CONFLICT',entry_flags(self.ev(q=q,d=-1),100,100.1,-1,1))
 def test_veto_and_exit(self):
  for flag in ALL:
   self.assertEqual(restrict(.5,[flag]),0)
   self.assertEqual(restrict(.5,[flag],protective_exit=True),.5)
  self.assertEqual(restrict(0,[]),0)
  with self.assertRaises(ValueError):restrict(1.1,[])
 def test_invalid_geometry(self):
  self.assertIn('DATA_INVALID',entry_flags(self.ev(),100,101,1,1))
if __name__=='__main__':unittest.main()
