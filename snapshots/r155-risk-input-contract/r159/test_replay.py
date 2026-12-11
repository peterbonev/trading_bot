import os
import unittest
from r159.replay import replay, Quote, S

BINARY=os.environ['R156_BINARY']

def q(t,b=110000000,a=None,p='EUR/USD'):
    return Quote(t,p,b,b+2000 if a is None else a)

def plan(t=1000,side='LONG_A',factor=10000,**kw):
    p=dict(symbol='EUR/USD',signal_ms=t-100,decision_available_ms=t-1,quote_ms=t,execution_enabled=False,
           sleeve=side,stop=109900000 if side.startswith('LONG') else 110100000,
           target=110200000 if side.startswith('LONG') else 109800000,
           factor_bp=factor,horizon_minutes=60,lower=109000000,upper=111000000)
    p.update(kw);return p

class Tests(unittest.TestCase):
    def run_replay(self,events,**kw):
        r=replay(events,**(dict(binary=BINARY)|kw));self.assertFalse(r['execution_enabled']);self.assertFalse(r['data_qualified']);self.assertEqual(r['admission'],'HOLD');return r
    def test_long_target(self):
        r=self.run_replay([(q(1000),plan()),(q(2000,110300000),None)])
        t=r['trades'][0];self.assertEqual(t['reason'],'TARGET');self.assertEqual(t['quantity'],1000*S);self.assertEqual(t['entry'],110007000);self.assertEqual(t['exit'],110195000);self.assertEqual(t['net_pnl'],178000000);self.assertEqual(r['realized_cash'],10178000000);self.assertEqual(r['marks'][-1]['used_margin'],0);self.assertTrue(r['scoreable_fixture'])
    def test_long_stop_gap(self):
        r=self.run_replay([(q(1000),plan()),(q(2000,109800000),None)])
        self.assertEqual(r['trades'][0]['reason'],'STOP');self.assertEqual(r['realized_pnl'],-222000000)
    def test_short_target(self):
        r=self.run_replay([(q(1000),plan(side='SHORT_B')),(q(2000,109700000),None)])
        t=r['trades'][0];self.assertEqual(t['reason'],'TARGET');self.assertEqual(t['entry'],109995000);self.assertEqual(t['exit'],109805000);self.assertEqual(t['net_pnl'],180000000)
    def test_short_stop(self):
        r=self.run_replay([(q(1000),plan(side='SHORT_A')),(q(2000,110100000),None)]);self.assertEqual(r['trades'][0]['reason'],'STOP');self.assertEqual(r['realized_pnl'],-122000000)
    def test_half_veto(self):
        r=self.run_replay([(q(1000),plan(factor=5000))]);self.assertEqual(r['vetoes'][0]['reason'],'FIXTURE_RISK_VETO');self.assertFalse(r['trades']);self.assertEqual(r['realized_cash'],100*S)
    def test_insufficient_margin(self):
        r=self.run_replay([(q(1000),plan())],initial=25*S);self.assertEqual(r['vetoes'][0]['reason'],'FIXTURE_RISK_VETO')
    def test_time_exit(self):
        r=self.run_replay([(q(1000),plan(horizon_minutes=1)),(q(61000),None)]);self.assertEqual(r['trades'][0]['reason'],'TIME');self.assertEqual(r['realized_pnl'],-22000000)
    def test_band_exit(self):
        r=self.run_replay([(q(1000),plan(upper=110100000)),(q(2000,110101000),None)]);self.assertEqual(r['trades'][0]['reason'],'BAND')
    def test_stop_priority(self):
        r=self.run_replay([(q(1000),plan(horizon_minutes=1,lower=109950000)),(q(61000,109800000),None)]);self.assertEqual(r['trades'][0]['reason'],'STOP')
    def test_no_same_event_reentry(self):
        r=self.run_replay([(q(1000),plan()),(q(2000,110300000),plan(2000))]);self.assertEqual(r['vetoes'][0]['reason'],'PORTFOLIO_OCCUPIED_OR_SAME_EVENT_EXIT');self.assertEqual(len(r['trades']),1)
    def test_cross_symbol_occupied_stale(self):
        r=self.run_replay([(q(1000),plan()),(q(1500,125000000,p='GBP/USD'),plan(1500,symbol='GBP/USD'))]);self.assertTrue(r['unresolved']);self.assertFalse(r['scoreable_fixture']);self.assertTrue(r['marks'][-1]['mark_stale']);self.assertGreater(r['marks'][-1]['used_margin'],0);self.assertEqual(r['vetoes'][0]['reason'],'PORTFOLIO_OCCUPIED_OR_SAME_EVENT_EXIT')
    def test_no_final_forced_close(self):
        r=self.run_replay([(q(1000),plan())]);self.assertTrue(r['unresolved']);self.assertFalse(r['scoreable_fixture']);self.assertEqual(r['realized_cash'],100*S);self.assertEqual(r['final_observed_equity'],9978000000);self.assertEqual(r['max_observed_drawdown'],22000000)
    def test_late_plan(self):
        r=self.run_replay([(q(1000),plan(decision_available_ms=1000))]);self.assertEqual(r['vetoes'][0]['reason'],'PLAN_CLOCK')
    def test_no_future_quote(self):
        r=self.run_replay([(q(1000),plan(quote_ms=2000))]);self.assertEqual(r['vetoes'][0]['reason'],'PLAN_CLOCK')
    def test_order_and_grid(self):
        for events in ([(q(1000),None),(q(1000),None)],[(q(1000,110000001),None)]):
            with self.assertRaises(ValueError):self.run_replay(events)
    def test_native_failure(self):
        with self.assertRaisesRegex(ValueError,'ENGINE_FAILURE'):self.run_replay([(q(1000),plan())],binary='/bin/true')
    def test_sequential_account(self):
        r=self.run_replay([(q(1000),plan()),(q(2000,110300000),None),(q(3000),plan(3000,side='SHORT_B')),(q(4000,109700000),None)]);self.assertEqual(len(r['trades']),2);self.assertEqual(r['realized_pnl'],358000000);self.assertEqual(r['realized_cash'],10358000000)
    def test_empty(self):
        self.assertFalse(self.run_replay([])['scoreable_fixture'])

if __name__=='__main__':unittest.main(verbosity=2)
