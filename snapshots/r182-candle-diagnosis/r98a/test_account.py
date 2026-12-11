import unittest
from account import replay
I=['demo','XAUUSD','gold',0,100000000]
def spec(**kw):
    return dict(dict(identity=I[:3],quote_currency='USD',account_currency='USD',valid_from_ms=0,valid_to_ms=I[4],evidence='SYNTHETIC',source='fixture',units_per_lot=100,min_lot='.001',lot_step='.001',max_lot=10,margin_rate='.01',commission_per_lot_side_usd=0,minimum_commission_side_usd=0,other_cost_reserve_usd=0),**kw)
def row(i,entry=2000,stop=1999,exit=2002,s='LONG_B',start=None):
    h=i*2 if start is None else start
    return dict(ci=i,s=s,entry=entry,initial_stop=stop,exit_price=exit,level=entry,t=f'2026-01-01T{h:02}:00:00+00:00',exit=f'2026-01-01T{h:02}:30:00+00:00',free=f'2026-01-01T{h:02}:30:00.001+00:00')
def run(rows,terms=None,factors=None):return replay(rows,factors if factors is not None else {r['ci']:1 for r in rows},terms or spec(),I)
class Tests(unittest.TestCase):
    def test_rounding(self):self.assertEqual(run([row(0)])['ledger'][0]['lots'],'0.002')
    def test_pnl(self):self.assertEqual(float(run([row(0)])['final_usd']),100.4)
    def test_short(self):self.assertEqual(float(run([row(0,stop=2001,exit=1998,s='SHORT_B')])['final_usd']),100.4)
    def test_min_risk(self):self.assertEqual(run([row(0)],spec(min_lot='.01'))['ledger'][0]['status'],'MINIMUM_RISK')
    def test_min_margin(self):self.assertEqual(run([row(0)],spec(margin_rate=1))['ledger'][0]['status'],'MINIMUM_MARGIN')
    def test_fees(self):self.assertEqual(run([row(0)],spec(minimum_commission_side_usd='.1'))['ledger'][0]['status'],'MINIMUM_RISK')
    def test_factor(self):self.assertEqual(run([row(0)],factors={0:.5})['ledger'][0]['lots'],'0.001')
    def test_veto(self):self.assertEqual(run([row(0)],factors={0:0})['decision'],'NO_FEASIBLE_TRADES')
    def test_gap(self):self.assertTrue(run([row(0,exit=1990)])['settled'][0]['risk_breach'])
    def test_weight(self):
        z=run([row(0,exit=1999),row(1,stop=1999.5),row(2)])
        self.assertEqual([x['weight'] for x in z['ledger']],['1','0.5','1'])
    def test_busy(self):self.assertEqual(run([row(0),row(1,start=0)])['ledger'][1]['status'],'BUSY')
    def test_no_future(self):
        a=run([row(0),row(1)]);b=run([row(0,exit=1990),row(1)])
        self.assertEqual(a['ledger'][0],b['ledger'][0])
    def test_isolation(self):self.assertEqual(run([row(0,exit=1999),row(1,s='LONG_A')])['ledger'][1]['weight'],'1')
    def test_identity(self):
        with self.assertRaises(ValueError):run([row(0)],spec(identity=['wrong']))
    def test_expired(self):
        with self.assertRaises(ValueError):run([row(0)],spec(valid_to_ms=1))
    def test_bad_stop(self):
        with self.assertRaises(ValueError):run([row(0,stop=2001)])
    def test_duplicate(self):
        with self.assertRaises(ValueError):run([row(0),row(0)])
    def test_empty(self):self.assertEqual(run([])['decision'],'NO_FEASIBLE_TRADES')
    def test_never_live(self):self.assertFalse(run([row(0)])['live_trading_authorized'])
if __name__=='__main__':unittest.main()
