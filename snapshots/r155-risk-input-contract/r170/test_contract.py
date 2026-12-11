import os
import sys
import types
import unittest
from dataclasses import replace
from r170.contract import Simulator, Frame, Quote, physical, S
from r169.tiers import Intent, M
from r126.recovery import State
from r161.hedge import Policy

# Isolated test checkout only: R164 imports two benchmark modules at module
# import time. Stub unused benchmark entry points, not sizing or cash flow.
if os.environ.get('R170_FIXTURE_IMPORTS')=='1':
    sys.modules['r162.compare']=types.SimpleNamespace(physical=physical)
    sys.modules['r163.progressive']=types.SimpleNamespace(BPS=(0,2500,5000,10000),replay=None,adapt=None)
from r164.sizing import Rules

BASE=25*M
STEP=5*M


def frame(seq,t,*,tier=None,d=1,action=None,factor=10000,receipt=None,done=None,bid=110000000,stop=None,target=None,bands=(109000000,111000000),recovery=True,grid=BASE):
    q=Quote(t,bid,bid+2000);receipt=t if receipt is None else receipt
    intent=None;decision=None;state=None
    if tier is not None:
        intent=Intent('EUR/USD',t,t,grid,d,tier,action or ('EARLY_VIRTUAL' if tier==1 else 'ADVANCE'),'FIXTURE')
        if intent.action=='ADVANCE':
            stop=stop if stop is not None else (109920000 if d==1 else 110080000)
            target=target if target is not None else (110300000 if d==1 else 109700000)
            p=dict(execution_enabled=False,signal_ms=t,quote_ms=t,stop=stop,target=target,sleeve='LONG_B' if d==1 else 'SHORT_B',factor_bp=factor,horizon_minutes=120)
            decision=dict(execution_enabled=False,reason='SHADOW_PLAN',symbol='EUR/USD',signal_ms=t,quote_ms=t,bid=q.bid,ask=q.ask,epoch=1,sequence=seq,receipt_ms=receipt,decision_ms=receipt+1 if done is None else done,plan=p)
            state=State(at=t,data=not recovery)
    return Frame(1,seq,'EUR/USD',q,receipt,intent,decision,state,None,bands)


def start(sim,d=1,factor=10000):
    a=sim.push(frame(1,BASE+STEP,tier=1,d=d))
    b=sim.push(frame(2,BASE+2*STEP,tier=2,d=d,factor=factor))
    c=sim.push(frame(3,BASE+2*STEP+2))
    return a,b,c

class Tests(unittest.TestCase):
    def make(self,rules=Rules(1,1),**kw):return Simulator('EUR/USD',rules,Policy(leverage=30),cost_bps=0,**kw)
    def test_virtual_and_later_quote(self):
        s=self.make();a,b,c=start(s);self.assertEqual((a['tier'],a['net'],b['tier'],b['net'],b['pending']),(1,0,1,0,True));self.assertEqual(c['tier'],2);self.assertEqual(c['net'],819);self.assertFalse(s.result()['execution_enabled'])
    def test_short(self):
        s=self.make();a,b,c=start(s,-1);self.assertEqual(c['net'],-819)
    def test_factor_cannot_increase(self):
        s=self.make();a,b,c=start(s,factor=5000);self.assertEqual(c['factor'],5000);self.assertEqual(c['net'],409)
        s.push(frame(4,BASE+3*STEP,tier=3,factor=10000));x=s.push(frame(5,BASE+3*STEP+2));self.assertEqual(x['factor'],5000);self.assertLessEqual(x['net'],819);self.assertEqual(x['tier'],3)
    def test_minimum_no_rounding(self):
        s=self.make(Rules(1000,1000));a,b,c=start(s);self.assertEqual(c['net'],0);self.assertEqual(c['tier'],2)
        s.push(frame(4,BASE+3*STEP,tier=3));x=s.push(frame(5,BASE+3*STEP+2));self.assertEqual(x['net'],1000)
    def test_early_not_available(self):
        s=self.make();s.push(frame(1,BASE+STEP,tier=1));t=BASE+2*STEP;s.push(frame(2,t,tier=2,done=t+100));x=s.push(frame(3,t+1));self.assertEqual(x['net'],0);self.assertEqual(s.result()['counts']['LATER_QUOTE_VETO'],1);s.push(frame(4,t+101));self.assertFalse(s.result()['episode_open'])
    def test_equal_timestamp_no_entry(self):
        s=self.make();s.push(frame(1,BASE+STEP,tier=1));t=BASE+2*STEP;s.push(frame(2,t,tier=2));self.assertEqual(s.push(frame(3,t,receipt=t+2))['net'],0);self.assertEqual(s.result()['counts']['LATER_QUOTE_VETO'],1)
    def test_source_binding_and_recovery(self):
        for bad in (lambda f:replace(f,decision=dict(f.decision,sequence=999)),lambda f:replace(f,recovery=State(at=f.quote.at)),lambda f:replace(f,bands=None)):
            s=self.make();s.push(frame(1,BASE+STEP,tier=1));t=BASE+2*STEP;s.push(bad(frame(2,t,tier=2)));s.push(frame(3,t+2));self.assertEqual(s.result()['turnover'],0);self.assertEqual(s.result()['counts']['ADVANCE_VETO'],1)
    def test_invalidation_waits(self):
        s=self.make();start(s);t=BASE+3*STEP;a=s.push(frame(4,t,tier=0,action='INVALIDATE'));self.assertGreater(a['net'],0);b=s.push(frame(5,t+2));self.assertEqual(b['net'],0);self.assertEqual(s.result()['counts']['INVALIDATED'],1)
    def test_protection_priority(self):
        s=self.make();start(s);t=BASE+3*STEP;a=s.push(frame(4,t,tier=3,bid=109800000));self.assertEqual(a['net'],0);self.assertEqual(s.result()['counts']['STOP'],1);self.assertFalse(a['pending'])
    def test_no_widening(self):
        s=self.make();start(s);old=s.pos;s.push(frame(4,BASE+3*STEP,tier=3,stop=109800000,target=110400000,bands=(108000000,112000000)));a=s.push(frame(5,BASE+3*STEP+2));self.assertEqual(a['position'],old)
    def test_requote_geometry(self):
        s=self.make();s.push(frame(1,BASE+STEP,tier=1));s.push(frame(2,BASE+2*STEP,tier=2));a=s.push(frame(3,BASE+2*STEP+2,bid=110290000));self.assertEqual(a['net'],0);self.assertEqual(s.result()['counts']['REQUOTE_VETO'],1)
    def test_stop_risk_reduces_size(self):
        s=self.make();s.push(frame(1,BASE+STEP,tier=1));s.push(frame(2,BASE+2*STEP,tier=2,stop=109700000,target=110500000));a=s.push(frame(3,BASE+2*STEP+2));self.assertGreater(a['net'],0);self.assertLess(a['net'],819)
    def test_unresolved_and_no_forced_exit(self):
        s=self.make();start(s);self.assertTrue(s.result()['unresolved']);self.assertIsNone(s.result()['pnl'])
    def test_wrong_grid(self):
        s=self.make();s.push(frame(1,BASE+STEP,tier=1));s.push(frame(2,BASE+2*STEP,tier=2,grid=BASE+1));s.push(frame(3,BASE+2*STEP+2));self.assertEqual(s.result()['turnover'],0);self.assertEqual(s.result()['counts']['EPISODE_MISMATCH'],1)
    def test_order_and_epoch(self):
        s=self.make();f=frame(1,BASE+STEP);s.push(f)
        with self.assertRaises(ValueError):s.push(f)
        with self.assertRaises(ValueError):s.push(replace(frame(2,BASE+STEP+1),epoch=2))
    def test_policy_frozen(self):
        with self.assertRaisesRegex(ValueError,'FROZEN_POLICY'):Simulator('EUR/USD',Rules(1,1),Policy(risk=3*S))
    def test_pending_invalidation(self):
        s=self.make();s.push(frame(1,BASE+STEP,tier=1));s.push(frame(2,BASE+2*STEP,tier=2));a=s.push(frame(3,BASE+2*STEP+2,tier=0,action='INVALIDATE'));self.assertEqual(a['net'],0);self.assertEqual(s.result()['counts']['PENDING_INVALIDATED'],1)

if __name__=='__main__':unittest.main(verbosity=2)
