import unittest,math
from r128.retest import Episode,advance,restrict,STEP
from r127.classifier import Evidence
from r121.pivots import levels
class TestRetest(unittest.TestCase):
 def setUp(self):
  self.g=levels(100.1,99.9,100)
  self.b=self.g[2][1]
  self.s=Episode()
 def price(self,bps):return self.b*math.exp(bps/10000)
 def push(self,s,bps,label='NORMAL',grid=None,d=1):
  return advance(s,STEP if s.at is None else s.at+STEP,self.price(bps),Evidence(label,d),self.g if grid is None else grid)
 def start(self):return self.push(self.s,3,'DIRECTIONAL_BREAKOUT')
 def test_start_and_freeze(self):
  s=self.start();self.assertEqual((s.phase,s.tier),('BREAKOUT',2))
  t=self.push(s,2,grid=levels(110,90,100))
  self.assertEqual(t.boundary,s.boundary);self.assertEqual(t.grid,s.grid)
 def test_confirmation(self):
  s=self.start();s=self.push(s,.5)
  self.assertEqual(s.phase,'RETEST')
  s=self.push(s,1.5);self.assertEqual(s.phase,'RETEST')
  s=self.push(s,2);self.assertEqual(s.phase,'CONFIRMED')
  self.assertEqual(restrict(.5,s,1,mode='strict'),.5)
  self.assertEqual(restrict(.5,s,1,mode='strict',forecast_adverse=True),0)
  self.assertEqual(restrict(.5,s,-1),0)
 def test_failure(self):
  s=self.push(self.start(),-3);self.assertEqual(s.phase,'FAILED')
  self.assertEqual(restrict(1,s,1),0)
  self.assertEqual(self.push(s,4).phase,'FAILED')
 def test_exhaustion(self):
  s=self.push(self.start(),1.5);self.assertEqual(s.phase,'EXHAUSTION')
  self.assertEqual(restrict(1,s,1),0)
 def test_confirmation_reset(self):
  s=self.push(self.start(),.5)
  s=self.push(s,1.5);s=self.push(s,.1)
  self.assertEqual(s.streak,0)
 def test_reset(self):
  s=self.start()
  self.assertEqual(self.push(s,0,'FRESH_SHOCK').phase,'SHOCK_RESET')
  self.assertEqual(self.push(s,0,'DATA_UNREADY').phase,'DATA_RESET')
  self.assertEqual(advance(s,s.at+2*STEP,self.price(0),Evidence('NORMAL'),self.g).phase,'DATA_RESET')
 def test_expiry(self):
  s=self.start()
  for i in range(21):s=self.push(s,3)
  self.assertEqual(s.phase,'EXPIRED')
 def test_short(self):
  b=self.g[3][1];p=lambda v:b*math.exp(-v/10000)
  s=advance(Episode(),STEP,p(3),Evidence('DIRECTIONAL_BREAKOUT',-1),self.g)
  self.assertEqual((s.tier,s.direction),(2,-1))
  for i,v in enumerate((.5,1.5,2),2):s=advance(s,i*STEP,p(v),Evidence('NORMAL'),self.g)
  self.assertEqual(s.phase,'CONFIRMED')
 def test_exits_and_risk(self):
  s=self.start()
  self.assertEqual(restrict(.5,s,1,protective_exit=True),.5)
  self.assertEqual(restrict(0,Episode(),1),0)
  with self.assertRaises(ValueError):restrict(1.1,s,1)
 def test_no_start_without_level(self):
  s=advance(Episode(),STEP,100.,Evidence('DIRECTIONAL_BREAKOUT',1),self.g)
  self.assertEqual(s.phase,'IDLE')
 def test_timestamp(self):
  s=self.start()
  with self.assertRaises(ValueError):advance(s,s.at,self.price(0),Evidence('NORMAL'),self.g)
if __name__=='__main__':unittest.main()
