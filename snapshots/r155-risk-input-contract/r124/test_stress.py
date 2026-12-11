import unittest
import numpy as np
from r124.stress import generate,NAMES,GROUPS,baseline,summarize
class StressTest(unittest.TestCase):
 def test_all_generators(self):
  for name in NAMES:
   for i in (0,1,127):
    x,y=generate(name,i)
    self.assertEqual(x.shape,(256,));self.assertEqual(y.shape,(20,))
    self.assertGreaterEqual(np.isfinite(x).sum(),128)
    self.assertTrue(np.all(x[np.isfinite(x)]>0));self.assertTrue(np.all(y>0));self.assertTrue(np.isfinite(x[-1]))
    a,b=generate(name,i);np.testing.assert_array_equal(x,a);np.testing.assert_array_equal(y,b)
 def test_counterfactual(self):
  a,b=generate('future_jump_up',3)
  for n in GROUPS['unannounced']:
   c,d=generate(n,3);np.testing.assert_array_equal(a,c)
  self.assertFalse(np.array_equal(b,generate('future_jump_down',3)[1]))
 def test_baselines(self):
  x=np.exp(np.arange(256)*.0001)
  b=baseline(x);np.testing.assert_allclose(b[1],x[-1]*np.exp(np.arange(1,21)*.0001))
  self.assertTrue(np.all(b[0]==x[-1]))
 def test_perfect_forecast(self):
  x,y=generate('linear_up',0);q=np.broadcast_to(y[None,:,None],(1,20,21))
  r=summarize(x[None,:],y[None,:],q,baseline(x)[None,:])
  self.assertEqual(r['first5_skill'],1);self.assertEqual(r['first5_direction'],1)
 def test_flat(self):
  x,y=generate('flat',0);q=np.broadcast_to(y[None,:,None],(1,20,21))
  r=summarize(x[None,:],y[None,:],q,baseline(x)[None,:])
  self.assertIsNone(r['first5_skill']);self.assertIsNone(r['first5_direction'])
if __name__=='__main__':unittest.main()
