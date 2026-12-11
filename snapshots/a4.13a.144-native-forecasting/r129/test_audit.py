import unittest
from types import SimpleNamespace
from r129.audit import technical_checks,excursions,stats,geometry_trace,M,START
class TestAudit(unittest.TestCase):
 def test_technical(self):
  e=SimpleNamespace(d1=1,h4=1,di=1,rsi=50,adx=25,h1_momentum=(1,1,1),m15_momentum=(1,1,1))
  self.assertTrue(all(technical_checks(e,1,'B').values()))
  e.adx=19
  self.assertEqual([k for k,v in technical_checks(e,1,'B').items() if not v],['ADX'])
 def test_excursions(self):
  b={START+M:(100,102,99,101),START+2*M:(101,101,101,101)}
  a=excursions(b,START,1,1)
  self.assertAlmostEqual(a['terminal'],100);self.assertAlmostEqual(a['mfe'],200);self.assertAlmostEqual(a['mae'],100)
  self.assertAlmostEqual(excursions(b,START,-1,1)['terminal'],-100)
  self.assertIsNone(excursions(b,START,1,2))
 def test_missing(self):
  self.assertEqual(stats([{'outcome':None}]),{'n':1,'scoreable':0})
 def test_distance(self):
  s=SimpleNamespace(span=1)
  c=SimpleNamespace(event=SimpleNamespace(at=0,direction=1,variant='B',swing=s,level=100),feature=SimpleNamespace(at=0,atr=1,bb_mean=100,bb_sd=1,adx=25))
  self.assertEqual(geometry_trace(c,SimpleNamespace(at=0),102,0)[0],'ENTRY_DISTANCE')
if __name__=='__main__':unittest.main()
