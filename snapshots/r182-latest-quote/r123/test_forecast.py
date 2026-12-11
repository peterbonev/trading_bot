import unittest
import numpy as np
from r123.forecast import metrics,context,STEP
class ForecastTest(unittest.TestCase):
 def test_perfect(self):
  p=np.array([100.,200.]);y=np.array([[101.,102.,103.,104.,105.],[199.,198.,197.,196.,195.]])
  q=np.repeat(y[:,:,None],21,axis=2)
  out=metrics(p,y,q,np.repeat(p[:,None],5,axis=1))
  for r in out:
   self.assertEqual(r['mae'],0);self.assertEqual(r['skill_mae'],1);self.assertEqual(r['direction_accuracy'],1)
 def test_naive_parity(self):
  p=np.array([100.,200.]);y=np.array([[101.,102.,103.,104.,105.],[199.,198.,197.,196.,195.]])
  q=np.broadcast_to(p[:,None,None],(2,5,21))
  for r in metrics(p,y,q,np.repeat(p[:,None],5,axis=1)):
   self.assertEqual(r['skill_mae'],0);self.assertEqual(r['direction_accuracy'],0)
 def test_causal(self):
  c={i*STEP:100.+i for i in range(300)}
  x=context(c,256*STEP,STEP);self.assertEqual(x[-1],355.)
  c[256*STEP]=999.;self.assertEqual(context(c,256*STEP,STEP)[-1],355.)
 def test_flat_actual(self):
  p=np.array([100.]);y=np.full((1,5),100.);q=np.full((1,5,21),100.)
  for r in metrics(p,y,q,y):
   self.assertIsNone(r['direction_accuracy']);self.assertIsNone(r['skill_mae'])
if __name__=='__main__':unittest.main()
