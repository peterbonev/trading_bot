import unittest
from margin import replay
from datetime import datetime,timezone
I=['demo','XAUUSD','gold',0,10000]
def iso(t):return datetime.fromtimestamp(t/1000,timezone.utc).isoformat(timespec='milliseconds')
def row(i=0,t=1000,x=3000,e=2000,z=1999,p=2002,s='LONG_B'):
    return dict(ci=i,s=s,t=iso(t),exit=iso(x),free=iso(x+1),signal_ms=t-1,entry=e,initial_stop=z,exit_price=p,level=e)
def spec(**kw):return dict(dict(identity=I[:3],quote_currency='USD',account_currency='USD',valid_from_ms=0,valid_to_ms=10000,evidence='SYNTHETIC',source='fixture',units_per_lot=100,min_lot='.001',lot_step='.001',max_lot=10,margin_rate='.01',commission_per_lot_side_usd=0,minimum_commission_side_usd=0,other_cost_reserve_usd=0,margin_call_ratio=1,stop_out_ratio='.5',exit_slippage_bps=0,max_tick_gap_ms=2000,margin_mode='ENTRY'),**kw)
def q(t,b,a):return dict(at_ms=t,bid=b,ask=a)
def run(rows=None,ticks=None,terms=None,factors=None):
    rows=[row()] if rows is None else rows;ticks=[q(1000,1999.9,2000),q(2000,1999.5,1999.6),q(3000,2002,2002.1)] if ticks is None else ticks
    return replay(rows,{r['ci']:1 for r in rows} if factors is None else factors,terms or spec(),I,ticks)
class Tests(unittest.TestCase):
    def test_long(self):self.assertAlmostEqual(float(run()['final_usd']),100.4)
    def test_short(self):self.assertAlmostEqual(float(run([row(e=2000,z=2001,p=1998,s='SHORT_B')],[q(1000,2000,2000.1),q(3000,1997.9,1998)])['final_usd']),100.4)
    def test_mtm(self):self.assertAlmostEqual(float(run()['mtm_drawdown_usd']),.1)
    def test_spread(self):self.assertAlmostEqual(float(run(ticks=[q(1000,1999.5,2000),q(3000,2002,2002.1)])['mtm_drawdown_usd']),.1)
    def test_stopout(self):
        r=run(ticks=[q(1000,1999.9,2000),q(2000,1400,1401),q(3000,2002,2003)]);self.assertEqual(r['stop_outs'],1);self.assertEqual(r['final_usd'],'-20.000');self.assertTrue(r['settled'][0]['risk_breach'])
    def test_call(self):
        r=run(ticks=[q(1000,1999.9,2000),q(2000,1519,1520),q(3000,2002,2003)]);self.assertEqual((r['margin_calls'],r['stop_outs']),(1,0))
    def test_margin_reject(self):self.assertEqual(run(terms=spec(margin_rate=1))['ledger'][0]['status'],'MINIMUM_INFEASIBLE')
    def test_commission(self):self.assertEqual(run(terms=spec(minimum_commission_side_usd='.2'))['ledger'][0]['status'],'MINIMUM_INFEASIBLE')
    def test_slippage(self):self.assertLess(float(run(terms=spec(exit_slippage_bps=1))['final_usd']),100.4)
    def test_gap(self):self.assertIsNone(run(terms=spec(max_tick_gap_ms=500))['final_usd'])
    def test_missing_exit(self):self.assertEqual(run(ticks=[q(1000,1999.9,2000),q(4000,2002,2003)])['decision'],'HOLD')
    def test_late_stopout_not_scoreable(self):self.assertEqual(run(ticks=[q(1000,1999.9,2000),q(4000,1400,1401)],terms=spec(max_tick_gap_ms=5000))['decision'],'HOLD')
    def test_missing_entry(self):self.assertEqual(run(ticks=[q(2000,1999.9,2000)])['decision'],'HOLD')
    def test_unsettled(self):self.assertEqual(run(ticks=[q(1000,1999.9,2000)])['decision'],'HOLD')
    def test_empty(self):self.assertEqual(run(ticks=[])['decision'],'HOLD')
    def test_crossed(self):
        with self.assertRaises(ValueError):run(ticks=[q(1000,2001,2000)])
    def test_duplicate_tick(self):
        with self.assertRaises(ValueError):run(ticks=[q(1000,1999.9,2000),q(1000,1999.9,2000)])
    def test_entry_mismatch(self):
        with self.assertRaises(ValueError):run(ticks=[q(1000,1999.9,2000.1)])
    def test_exit_mismatch(self):
        with self.assertRaises(ValueError):run(ticks=[q(1000,1999.9,2000),q(3000,2001,2002)])
    def test_veto(self):self.assertEqual(run(factors={0:0})['decision'],'NO_FEASIBLE_TRADES')
    def test_no_same_tick_reentry(self):self.assertEqual(run([row(),row(1,t=3000,x=4000,e=2002.1,z=2001,p=2004)],ticks=[q(1000,1999.9,2000),q(3000,2002,2002.1),q(4000,2004,2004.1)])['ledger'][1]['status'],'BUSY')
    def test_future(self):self.assertEqual(run()['ledger'][0],run(ticks=[q(1000,1999.9,2000),q(3000,2003,2004)])['ledger'][0])
    def test_mark_mode(self):self.assertNotEqual(run()['minimum_margin_ratio'],run(terms=spec(margin_mode='MARK'))['minimum_margin_ratio'])
    def test_no_live(self):self.assertFalse(run()['live_trading_authorized'])
if __name__=='__main__':unittest.main()
