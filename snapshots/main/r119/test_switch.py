import unittest
import numpy as np
from r119.switch import slope,classify
class TestSwitch(unittest.TestCase):
 def test_up_to_down(self):
  p=np.linspace(90,100,20); f=np.linspace(99,90,20); q=np.tile(f[:,None],(1,21))
  r=classify(p,f,q,20)
  self.assertEqual(r['direction'],1);self.assertTrue(r['reversal']);self.assertTrue(r['alerts']['sustained_switch'])
 def test_down_to_up(self):
  p=np.linspace(110,100,20);f=np.linspace(101,110,20);q=np.tile(f[:,None],(1,21))
  r=classify(p,f,q,15)
  self.assertEqual(r['direction'],-1);self.assertTrue(r['reversal']);self.assertTrue(r['alerts']['quartile_switch'])
 def test_no_reversal(self):
  p=np.linspace(90,100,20);f=np.linspace(101,110,20);q=np.tile(f[:,None],(1,21))
  r=classify(p,f,q,20);self.assertFalse(r['reversal']);self.assertFalse(r['alerts']['median_switch'])
 def test_last_three(self):
  p=np.linspace(90,100,20);f=np.r_[np.linspace(99,90,19),101];q=np.tile(f[:,None],(1,21))
  r=classify(p,f,q,20);self.assertTrue(r['slope_reversal']);self.assertFalse(r['reversal'])
 def test_flat(self):
  self.assertEqual(slope([3]*20),0)
  with self.assertRaises(ValueError):classify([3]*20,[3]*20,np.ones((20,21)),20)
 def test_future_not_prediction(self):
  p=np.linspace(90,100,20);q=np.tile(np.linspace(99,90,20)[:,None],(1,21))
  a=classify(p,np.linspace(99,90,20),q,20);b=classify(p,np.linspace(101,110,20),q,20)
  self.assertEqual(a['alerts'],b['alerts']);self.assertNotEqual(a['reversal'],b['reversal'])
if __name__=='__main__':unittest.main()
