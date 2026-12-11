import unittest
import numpy as np
from r120.compare import swings,fib,features,ohlc,M
class CompareTest(unittest.TestCase):
 def test_pivot_confirmation(self):
  bars={i*M:(p,p+.1,p-.1,p) for i,p in enumerate([8,7,5,7,8,10,9,8,7])}
  a=swings(bars,M,[7*M,8*M,9*M])
  self.assertIsNone(a[7*M])
  self.assertEqual(a[8*M][0][0],2*M)
  self.assertEqual(a[8*M][1][0],5*M)
 def test_gap_resets(self):
  bars={i*M:(p,p+.1,p-.1,p) for i,p in enumerate([8,7,5,7,8,10,9,8])}
  bars[10*M]=(7,7.1,6.9,7)
  self.assertIsNone(swings(bars,M,[11*M])[11*M])
 def test_fibonacci(self):
  p=np.linspace(7,8,20)
  f=fib(p,1,((0,-1,5),(M,1,10)))
  self.assertAlmostEqual(f['depth'],.4)
  self.assertIsNone(fib(p,-1,((0,-1,5),(M,1,10))))
 def test_aligned_revision(self):
  p=np.linspace(95,100,20);q=np.tile(np.linspace(99,90,21)[:,None],(1,21))
  old=np.vstack([q[0],q[:-1]])
  r=features(p,q,old,20,None)
  self.assertAlmostEqual(r['revision_score'],0)
  self.assertAlmostEqual(r['acceleration'],0)
  self.assertTrue(r['alerts']['persistent'])
  self.assertFalse(r['alerts']['revision'])
  self.assertFalse(r['alerts']['dynamic_fib618'])
 def test_ohlc_complete(self):
  b={i*M:(1,3,1,2) for i in range(10)}
  del b[M];self.assertEqual(list(ohlc(b,5)),[5*M])
if __name__=='__main__':unittest.main()
