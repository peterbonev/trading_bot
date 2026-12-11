import unittest
from r117.follow import summarize,sign,context
class FollowTest(unittest.TestCase):
 def test_continuation(self):
  r=[dict(at=0,exit_at=1,model=1,actual_bps=10),dict(at=1,exit_at=2,model=1,actual_bps=20)]
  a=summarize(r,'model',1,5,True)
  self.assertEqual((a['gross_bps'],a['net_bps'],a['turnover_sides'],a['position_entries']),(30,25,2,1))
 def test_reverse(self):
  r=[dict(at=0,exit_at=1,model=1,actual_bps=10),dict(at=1,exit_at=2,model=-1,actual_bps=-20)]
  a=summarize(r,'model',1,5,True)
  self.assertEqual((a['gross_bps'],a['net_bps'],a['turnover_sides'],a['position_entries']),(30,20,4,2))
 def test_gap(self):
  r=[dict(at=0,exit_at=1,model=1,actual_bps=10),dict(at=2,exit_at=3,model=1,actual_bps=-20)]
  a=summarize(r,'model',1,5,True)
  self.assertEqual((a['gross_bps'],a['net_bps'],a['turnover_sides'],a['position_entries']),(-10,-20,4,2))
 def test_context_causal(self):
  c={t:float(t+1) for t in range(300)}
  x=context(c,256,1);self.assertEqual(x[-1],256)
  c[256]=999999
  self.assertEqual(context(c,256,1)[-1],256)
  self.assertIsNone(context({},256,1))
 def test_sign(self):
  self.assertEqual([sign(x) for x in [-1,0,1]],[-1,0,1])
if __name__=='__main__':unittest.main()
