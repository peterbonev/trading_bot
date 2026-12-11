import unittest
from r116.detect import metrics,auc,results
class TestMetrics(unittest.TestCase):
 def test_confusion(self):
  r=[{'alerts':{'x':True},'y':True},{'alerts':{'x':True},'y':False},{'alerts':{'x':False},'y':True},{'alerts':{'x':False},'y':False}]
  m=metrics(r,'x','y')
  self.assertEqual((m['tp'],m['fp'],m['fn'],m['tn']),(1,1,1,1))
  self.assertEqual(m['precision'],.5);self.assertEqual(m['recall'],.5)
 def test_auc(self):
  r=[{'s':0,'y':False},{'s':1,'y':True}]
  self.assertEqual(auc(r,'y',lambda r:r['s']),1)
  self.assertEqual(auc(r,'y',lambda r:-r['s']),0)
  self.assertEqual(auc(r,'y',lambda r:0),.5)
 def test_empty(self):
  self.assertIsNone(auc([],'y',lambda r:0))
  self.assertIsNone(metrics([],'x','y')['precision'])
if __name__=='__main__':unittest.main()
