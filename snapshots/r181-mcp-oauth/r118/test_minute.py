import unittest
from r118.minute import bar_closes,score_rows,WINDOWS,M
class MinuteTest(unittest.TestCase):
 def test_bars(self):
  b={i*M:(1,9,1,float(i+1)) for i in range(10)}
  self.assertEqual(bar_closes(b,5),{0:5.,5*M:10.})
  del b[2*M]
  self.assertEqual(bar_closes(b,5),{5*M:10.})
  self.assertEqual(len(bar_closes(b,1)),9)
 def test_windows(self):
  self.assertEqual(len(WINDOWS),8)
  self.assertTrue(all(b-a==720*M for a,b in WINDOWS))
  self.assertTrue(all(a[1]<b[0] for a,b in zip(WINDOWS,WINDOWS[1:])))
 def test_latency(self):
  rows=[dict(at=0,exit_at=M,model=1,path_consensus=1,momentum=-1,always_long=1,always_short=-1,actual_direction=1,return_0=10.,return_1=-5.)]
  s=score_rows(rows,1,M)['all']
  self.assertEqual(s['directional']['model']['accuracy'],1)
  self.assertEqual(s['replay']['0']['model']['2']['net_bps'],8)
  self.assertEqual(s['replay']['1']['model']['2']['net_bps'],-7)
 def test_missing_execution(self):
  rows=[dict(at=0,exit_at=M,model=1,path_consensus=1,momentum=-1,always_long=1,always_short=-1,actual_direction=1,return_0=10.,return_1=None)]
  s=score_rows(rows,1,M)['all']
  self.assertEqual(s['replay']['1']['model']['0']['intervals'],0)
if __name__=='__main__':unittest.main()
