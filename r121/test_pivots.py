import unittest
from r121.pivots import levels,blocks,reference,stage,sustained_stage,M
class TestPivots(unittest.TestCase):
 def test_levels(self):
  p=levels(110,90,100)
  self.assertEqual(p[:2],(100.,20))
  self.assertEqual(p[2],(107.64,112.36,120.))
  self.assertEqual(p[3],(92.36,87.64,80.))
 def test_stages(self):
  p=levels(110,90,100)
  self.assertEqual([stage(x,p,1) for x in (100,108,113,120)],[0,1,2,3])
  self.assertEqual([stage(x,p,-1) for x in (100,92,87,80)],[0,1,2,3])
 def test_persistence(self):
  p=levels(110,90,100)
  self.assertEqual(sustained_stage([121,123,111],p,1),1)
  self.assertEqual(sustained_stage([79,78,80],p,-1),3)
 def test_reference_frozen(self):
  b={i*M:(100,110,90,100) for i in range(40)}
  r=blocks(b,M)
  self.assertIsNone(reference(r,19*M,M))
  self.assertEqual(reference(r,20*M,M),reference(r,39*M,M))
  b[20*M]=(100,150,90,100)
  self.assertEqual(reference(blocks(b,M),39*M,M),reference(r,39*M,M))
 def test_missing_block(self):
  b={i*M:(100,110,90,100) for i in range(40)}
  del b[2*M]
  self.assertIsNone(reference(blocks(b,M),20*M,M))
if __name__=='__main__':unittest.main()
