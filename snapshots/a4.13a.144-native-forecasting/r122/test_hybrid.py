import unittest
from types import SimpleNamespace
import numpy as np
from r122.hybrid import decisions,model_evidence,grid_state,select,settle,account_stress,START,M
from r121.pivots import levels
class TestHybrid(unittest.TestCase):
 def states(self,d=1,p=100):
  g=levels(110,90,100)
  return {n:dict(direction=d,grid=g,observed_grid=g,price=p) for n in (1,5)}
 def model(self,p=100):
  q=np.tile(np.linspace(100,125,22)[:,None],(1,21))
  prev=np.vstack([q[0],q[:-1]])
  return {n:(np.linspace(95,p,20),q,prev) for n in (1,5)}
 def candidate(self,d,v):return SimpleNamespace(event=SimpleNamespace(direction=d,variant=v))
 def test_no_model_no_trade(self):
  z=decisions(self.candidate(1,'B'),self.states(),{},20)
  self.assertEqual(z['both'],0)
 def test_early_not_entry(self):
  z=decisions(self.candidate(1,'A'),self.states(-1,108),self.model(108),20)
  self.assertEqual(z['fib'],0)
 def test_confirmation_admission(self):
  z=decisions(self.candidate(1,'A'),self.states(-1,113),self.model(113),20)
  self.assertEqual(z['fib'],1)
  self.assertLessEqual(z['both'],z['fib'])
 def test_opposite_veto(self):
  z=decisions(self.candidate(1,'B'),self.states(-1,80),self.model(80),20)
  self.assertEqual(z['both'],0)
 def test_alignment(self):
  p=np.linspace(95,100,20);q=np.tile(np.linspace(100,125,22)[:,None],(1,21));prev=np.vstack([q[0],q[:-1]])
  z=model_evidence(p,q,prev,20,1,levels(110,90,100))
  self.assertEqual(z['revision'],0);self.assertTrue(z['dynamic']);self.assertEqual(z['projected'],3)
 def test_forecast_does_not_change_structural_state(self):
  bars={i*M:(100,100.1,99.9,100+i*.001) for i in range(25)}
  # Valid rising prices bounded by high; no opposite stage3.
  out,_=grid_state(bars,M,[21*M,25*M])
  self.assertEqual(out[21*M]['direction'],1);self.assertEqual(out[25*M]['direction'],1)
 def test_select_does_not_create(self):
  self.assertEqual(select([],{},5)['n'],0)
  row=dict(ci=1,t='2025-01-01T01:00:00+00:00',exit='2025-01-01T02:00:00+00:00',free='2025-01-01T02:00:00.001+00:00',s='LONG_B',entry=1.,level=1.,gross=10.)
  self.assertEqual(select([row],{1:0.},5)['n'],0)
  self.assertEqual(select([row],{1:.5},5)['weighted_bps'],2.5)
 def test_gap_exit_is_not_dropped(self):
  en=START+M
  c=SimpleNamespace(event=SimpleNamespace(direction=1,variant='A',at=START,level=100),strategy='LONG_A')
  p=SimpleNamespace(entry=100.,stop=95.,target=110.,horizon_minutes=60)
  b={en:(100.,101.,99.,100.),en+3*M:(90.,92.,88.,91.)}
  r=settle(c,1,p,en,sorted(b),b,{},0)
  self.assertEqual(r['reason'],'GAP_EXIT_PROXY')
  self.assertEqual(r['exit_price'],90.)
 def test_account_risk_budget(self):
  t='2025-09-10T01:00:00+00:00'
  row=dict(ci=1,t=t,exit='2025-09-10T02:00:00+00:00',free='2025-09-10T02:00:00.001+00:00',s='LONG_B',entry=1.,level=1.,initial_stop=.99,exit_price=1.01)
  a=account_stress([row],{1:.5},1,'test',1.)
  self.assertEqual(a['evidence'],'SYNTHETIC')
  self.assertFalse(a['live_trading_authorized'])
  self.assertEqual(a['ledger'][0]['status'],'ACCEPTED')
  self.assertLessEqual(float(a['ledger'][0]['risk_usd']),.125)
if __name__=='__main__':unittest.main()
