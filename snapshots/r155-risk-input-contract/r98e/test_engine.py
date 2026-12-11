import unittest
from types import SimpleNamespace as C
from r98d.sequence import batches
from r98e.engine import Signal,Plan,replay
I=['demo','XAUUSD','gold',0,10000]
def terms(**kw):return dict(dict(identity=I[:3],quote_currency='USD',account_currency='USD',valid_from_ms=0,valid_to_ms=10000,evidence='SYNTHETIC',source='fixture',units_per_lot=100,min_lot='.001',lot_step='.001',max_lot=10,margin_rate='.01',commission_per_lot_side_usd=0,minimum_commission_side_usd=0,other_cost_reserve_usd=0,margin_call_ratio=1,stop_out_ratio='.5',exit_slippage_bps=0,max_tick_gap_ms=2000,margin_mode='ENTRY'),**kw)
def q(t,b,a):return (t,(b,) if b is not None else (), (a,) if a is not None else (),False)
Q=[q(1000,19999,20000),q(2000,20020,20021)]
def plan(s,t,b,a):return Plan(a-1,a+2,5000) if s.sleeve.startswith('LONG') else Plan(b+1,b-2,5000)
def run(events=Q,signals=None,factors=None,ctx=(),spec=None,paired=True,planner=plan):
    signals=[Signal(0,999,'LONG_B',2000)] if signals is None else signals
    return replay(signals,{s.ci:1 for s in signals} if factors is None else factors,ctx,batches(events,paired),spec or terms(),I,10,2000,planner)
class Tests(unittest.TestCase):
    def test_long(self):self.assertAlmostEqual(float(run()['final_usd']),100.4)
    def test_short(self):self.assertAlmostEqual(float(run([q(1000,20000,20001),q(2000,19979,19980)],[Signal(0,999,'SHORT_B',2000)])['final_usd']),100.4)
    def test_same_ms_target_first(self):self.assertEqual(run([Q[0],q(1000,20020,20021),q(1000,19980,19981)])['settled'][0]['reason'],'TARGET')
    def test_same_ms_stop_first(self):self.assertEqual(run([Q[0],q(1000,19980,19981),q(1000,20020,20021)])['settled'][0]['reason'],'STOP')
    def test_stopout(self):self.assertEqual(run([Q[0],q(2000,14000,14001)])['stop_outs'],1)
    def test_margin_reject(self):self.assertEqual(run(spec=terms(margin_rate=1))['ledger'][0]['status'],'MINIMUM_INFEASIBLE')
    def test_half(self):self.assertAlmostEqual(float(run(factors={0:.5})['final_usd']),100.2)
    def test_veto(self):self.assertEqual(run(factors={0:0})['decision'],'NO_FEASIBLE_TRADES')
    def test_no_same_ms_reentry(self):self.assertEqual(run([Q[0],q(1000,20020,20021)],[Signal(0,999,'LONG_B',2000),Signal(1,999,'LONG_A',1990)])['ledger'][1]['status'],'BUSY')
    def test_gap(self):self.assertIsNone(run([Q[0],q(4000,20020,20021)])['final_usd'])
    def test_ambiguous(self):self.assertEqual(run([q(0,19999,None),q(1,None,20000),q(1000,19999,20000)],paired=False)['issues'][0]['reason'],'AMBIGUOUS_TRADING_BATCH')
    def test_async_single_side(self):self.assertAlmostEqual(float(run([q(0,19999,None),q(1000,None,20000),q(1500,None,20021),q(2000,20020,None)],paired=False)['final_usd']),100.4)
    def test_trailing(self):
        c=C(at=1500,low=2000.5,high=None,atr=1,sd=.5,close=2001)
        z=run([Q[0],q(1500,20010,20011),q(2000,20000,20001)],ctx=[c]);self.assertEqual(z['settled'][0]['reason'],'STOP')
    def test_future(self):self.assertEqual(run()['ledger'][0],run([Q[0],q(2000,19980,19981)])['ledger'][0])
    def test_unsettled(self):self.assertEqual(run(Q[:1])['decision'],'HOLD')
    def test_geometry(self):self.assertEqual(run(planner=lambda *a:None)['ledger'][0]['status'],'GEOMETRY')
    def test_no_live(self):self.assertFalse(run()['live_trading_authorized'])
    def test_weight(self):
        s=[Signal(0,999,'LONG_B',2000),Signal(1,2999,'LONG_B',2000)]
        r=run([Q[0],q(2000,19990,19991),q(3000,19999,20000),q(4000,20020,20021)],s);self.assertEqual(r['ledger'][1]['weight'],'0.5')
    def test_signal_boundary(self):self.assertEqual(run([Q[0],q(1000,20020,20021),q(2000,20020,20021)],signals=[Signal(0,1000,'LONG_B',2000)])['ledger'][0]['at_ms'],2000)
if __name__=='__main__':unittest.main()
