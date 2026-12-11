import unittest
from dataclasses import replace
from r161.hedge import Policy, Quote, S, replay
from r162.compare import ARMS, Event, simulate, scripted, random_paths, benchmark

class Tests(unittest.TestCase):
    def run_case(self,name,arm):
        ev,p=scripted()[name];return simulate(ev,arm,policy=p)
    def test_matched_r161(self):
        for name,(ev,p) in scripted().items():
            with self.subTest(name=name):
                b=simulate(ev,'B',policy=p);old=replay([x.q for x in ev],'net',policy=p)
                self.assertEqual(b['pnl'],old['pnl']);self.assertEqual([x['net'] for x in b['rows']],[x['net'] for x in old['rows']]);self.assertEqual(b['max_margin'],old['max_margin'])
    def test_continuation(self):
        for name in ('bull_continuation','bear_continuation'):
            self.assertEqual([self.run_case(name,a)['pnl'] for a in ARMS],[78000000,206000000,206000000,206000000])
    def test_reversal(self):
        for name in ('bull_to_bear','bear_to_bull'):
            self.assertEqual([self.run_case(name,a)['pnl'] for a in ARMS],[68000000,16000000,16000000,-52000000])
    def test_false_confirmation(self):
        self.assertEqual([self.run_case('false_bull_confirmation',a)['pnl'] for a in ARMS],[-102000000,-154000000,-154000000,-154000000])
    def test_wrong_missing_forecast(self):
        for name in ('forecast_wrong','forecast_missing'):
            c=self.run_case(name,'C');self.assertEqual(c['pnl'],28000000);self.assertEqual(c['vetoes'],['FORECAST_VETO']);self.assertEqual(c['rows'][1]['net'],0)
    def test_forecast_does_not_nominate(self):
        ev,p=scripted()['bull_continuation'];ev=[replace(ev[0],q=replace(ev[0].q,action='NONE'),forecast=1,forecast_at=1),ev[1],ev[2]]
        self.assertEqual(simulate(ev,'C')['turnover'],0)
    def test_stale_forecast(self):
        ev,p=scripted()['bull_continuation'];ev=[ev[0],replace(ev[1],q=replace(ev[1].q,at=400000,available=399999),forecast_at=1),replace(ev[2],q=replace(ev[2].q,at=401000,available=400999))]
        self.assertIn('FORECAST_VETO',simulate(ev,'C')['vetoes'])
    def test_future_forecast(self):
        ev,p=scripted()['bull_continuation'];ev[1]=replace(ev[1],forecast_at=ev[1].q.at)
        with self.assertRaisesRegex(ValueError,'FORECAST_AVAILABILITY'):simulate(ev,'C')
    def test_future_action(self):
        ev,p=scripted()['bull_continuation'];ev[0]=replace(ev[0],q=replace(ev[0].q,available=ev[0].q.at))
        with self.assertRaisesRegex(ValueError,'AVAILABILITY'):simulate(ev,'B')
    def test_gap_timeout(self):
        for a in ('B','C','D'):
            self.assertEqual(self.run_case('adverse_gap',a)['pnl'],-322000000)
            self.assertEqual(self.run_case('flat_timeout',a)['pnl'],-22000000)
        self.assertEqual(self.run_case('adverse_gap','A')['turnover'],0)
    def test_risk_cap(self):
        ev,p=scripted()['bull_continuation'];p=replace(p,risk=150000000)
        r=simulate(ev,'B',policy=p);self.assertEqual(r['rows'][1]['net'],0);self.assertIn('RISK_OR_SPREAD',r['vetoes'])
    def test_margin_restriction(self):
        ev,p=scripted()['bull_continuation'];p=replace(p,initial=25*S)
        for a in ARMS:self.assertEqual(simulate(ev,a,policy=p)['turnover'],0)
    def test_unresolved(self):
        ev,p=scripted()['bull_continuation'];r=simulate(ev[:1],'B');self.assertTrue(r['unresolved']);self.assertIsNone(r['pnl'])
    def test_repeat_early_does_not_add(self):
        ev,p=scripted()['bull_continuation'];r=simulate([ev[0],replace(ev[0],q=replace(ev[0].q,at=2000,available=1999))],'B');self.assertEqual(r['turnover'],1000)
    def test_random_parity_and_bounds(self):
        for ev in random_paths():
            b=simulate(ev,'B');old=replay([x.q for x in ev],'net')
            self.assertEqual(b['pnl'],old['pnl'])
            for a in ARMS:
                r=simulate(ev,a);self.assertFalse(r['unresolved']);self.assertFalse(r['execution_enabled']);self.assertLessEqual(max(abs(x['net']) for x in r['rows']),2000)
    def test_reproducibility(self):
        self.assertEqual(benchmark(),benchmark())

if __name__=='__main__':unittest.main(verbosity=2)
