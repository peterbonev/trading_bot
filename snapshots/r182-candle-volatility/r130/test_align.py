import unittest
from r130.align import SwingState,short_features,M
from fibonacci import Structure,Bar
class TestAlignment(unittest.TestCase):
 def test_h1_equivalence(self):
  a=Structure();b=SwingState(60*M)
  prices=[10,9,7,9,10,12,10,9,10,11,13,12,11,10,9,10,11]
  for i,p in enumerate(prices):
   t=(i+1)*60*M;v=(p,p+.1,p-.1,p)
   self.assertEqual(a.update(Bar(t,*v),.1),b.push(t,*v,.1))
 def test_no_future_pivot(self):
  s=SwingState(5*M)
  for i,p in enumerate([10,9,7,9,10,12,10]):
   self.assertIsNone(s.push((i+1)*5*M,p,p+.1,p-.1,p,.1))
  v=s.push(8*5*M,9,9.1,8.9,9,.1)
  self.assertIsNotNone(v);self.assertEqual(v.extreme.at,6*5*M)
 def test_gap(self):
  s=SwingState(5*M)
  for i,p in enumerate([10,9,7,9,10,12,10,9]):
   v=s.push((i+1)*5*M,p,p+.1,p-.1,p,.1)
  self.assertIsNotNone(v)
  self.assertIsNone(s.push(10*5*M,10,10.1,9.9,10,.1))
 def test_incomplete_candle(self):
  b={i*M:(10,10.1,9.9,10) for i in range(10) if i!=2}
  self.assertEqual(list(short_features(b,5)),[10*M])
if __name__=='__main__':unittest.main()
