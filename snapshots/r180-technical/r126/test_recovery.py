import unittest
import numpy as np
from r126.recovery import State,Policy,STEP,observe,update,flags,restrict

class RecoveryTests(unittest.TestCase):
 def setUp(self):
  self.s=State(at=0,data=False)
 def push(self,s,v):
  return update(s,s.at+STEP,v)
 def test_immediate_shock(self):
  s=self.push(self.s,(4,1))
  self.assertEqual(flags(s),('SHOCK_SUSPENSION',))
  self.assertEqual(restrict(.5,s),0)
 def test_hysteresis_and_recovery(self):
  s=self.push(self.s,(4,1))
  for v in [(2,1),(2,1),(2.1,1)]:
   s=self.push(s,v);self.assertTrue(s.shock)
  self.assertEqual(s.shock_calm,0)
  for i in range(3):
   s=self.push(s,(2,1));self.assertEqual(s.shock,i<2)
  self.assertEqual(restrict(.5,s),.5)
 def test_volatility_separate(self):
  s=self.push(self.s,(4,2.5))
  for i in range(3):s=self.push(s,(2,1.6))
  self.assertFalse(s.shock);self.assertTrue(s.volatility)
  for i in range(3):s=self.push(s,(2,1.5))
  self.assertFalse(s.volatility)
 def test_retrigger(self):
  s=self.push(self.s,(4,1))
  s=self.push(s,(1,1))
  s=self.push(s,(4,1))
  self.assertEqual(s.shock_calm,0)
  self.assertTrue(s.shock)
 def test_gap_requires_valid_recovery(self):
  s=update(self.s,2*STEP,(1,1))
  self.assertTrue(s.data)
  s=self.push(s,(1,1));self.assertTrue(s.data)
  s=self.push(s,(1,1));self.assertFalse(s.data)
 def test_invalid_breaks_calm_streak(self):
  s=self.push(self.s,(4,3))
  s=self.push(s,(1,1))
  s=self.push(s,None)
  self.assertTrue(s.data and s.shock and s.volatility)
  self.assertEqual(s.shock_calm,0)
  for i in range(3):
   s=self.push(s,(1,1));self.assertEqual(bool(flags(s)),i<2)
 def test_bad_values(self):
  for v in ((float('nan'),1),(-1,1),(1,float('inf'))):
   self.assertTrue(self.push(self.s,v).data)
 def test_time_and_policy(self):
  for t in (0,-STEP,1):
   with self.assertRaises(ValueError):update(self.s,t,(1,1))
  with self.assertRaises(ValueError):update(self.s,STEP,(1,1),Policy(shock_off=4))
 def test_protective_exit(self):
  s=self.push(self.s,(4,3))
  self.assertEqual(restrict(1,s,protective_exit=True),1)
  self.assertEqual(restrict(0,self.s),0)
  with self.assertRaises(ValueError):restrict(1.1,self.s)
 def test_observe(self):
  x=100*np.exp(np.arange(-255,1)*.0001)
  a=observe(x);self.assertIsNotNone(a)
  self.assertAlmostEqual(a[0],1,places=7);self.assertAlmostEqual(a[1],1,places=7)
  x[-1]*=1.01
  a=observe(x);self.assertGreater(a[0],4);self.assertGreater(a[1],2.5)
  x[-1]=np.nan;self.assertIsNone(observe(x))
 def test_full_history_recovery(self):
  # Constant log returns with one observed shock, followed by calm.
  # Latest 3 and 5 rolling return windows must clear before counting calm bars.
  r=np.full(280,.0001);r[260]=.01
  x=100*np.exp(np.cumsum(r));s=State();seen=[]
  for i in range(255,len(x)):
   s=update(s,(i+1)*STEP,observe(x[i-255:i+1]));seen.append((i,flags(s)))
  a=dict(seen)
  self.assertIn('SHOCK_SUSPENSION',a[260])
  self.assertIn('VOLATILITY_SUSPENSION',a[260])
  self.assertEqual(a[267],())
if __name__=='__main__':unittest.main()
