import unittest
from dataclasses import replace
from r161.hedge import Policy,Quote,S
from r162.compare import random_paths
from r163.progressive import Signal,Event,capacity,allocate,replay,adapt,benchmark


def event(t,tier=0,d=1,mid=110000000,action='NONE',**kw):
    q=Quote(t,mid-1000,mid+1000,action,t-1 if action!='NONE' else -1)
    s=Signal(tier,d,t-1,d,d,d,d,d,d,True,d,d,t-1) if tier else None
    if kw:s=replace(s,**kw)
    return Event(q,s)


def phases(d=1):return [event(1000,1,d),event(2000,2,d),event(3000,3,d),event(4000,mid=110000000+d*100000,action='EXIT')]

class Tests(unittest.TestCase):
    def go(self,events,**kw):
        r=replay(events,**kw);self.assertFalse(r['execution_enabled']);self.assertFalse(r['data_qualified']);self.assertEqual(r['admission'],'HOLD');return r
    def test_micro_lot_grid(self):
        for d in (-1,1):
            r=self.go(phases(d));self.assertEqual([x['net'] for x in r['rows']],[0,0,d*1000,0]);self.assertEqual(r['pnl'],78000000);self.assertEqual(r['vetoes'].count('SUBLOT_OR_RISK'),2)
    def test_full_progression_larger_risk_fixture(self):
        p=Policy(initial=500*S,risk=10*S)
        for d in (-1,1):
            r=self.go(phases(d),policy=p);self.assertEqual([x['net'] for x in r['rows']],[d*1000,d*2000,d*4000,0]);self.assertEqual(r['pnl'],312000000)
    def test_capacity_reference(self):
        q=event(1000).quote;p=Policy();self.assertEqual(capacity(p.initial,0,q,p,p.initial,1,5000),1000)
        self.assertEqual([allocate(p.initial,0,q,p,p.initial,1,1000,t) for t in (1,2,3)],[0,0,1000])
    def test_no_rounding_up(self):
        q=event(1000).quote;p=Policy(risk=250000000)
        self.assertEqual(capacity(p.initial,0,q,p,p.initial,1,5000),2000)
        self.assertEqual(allocate(p.initial,0,q,p,p.initial,1,2000,1),0)
        self.assertEqual(allocate(p.initial,0,q,p,p.initial,1,2000,2),1000)
    def test_missing_early_or_skipped_tier(self):
        for e in ([event(1000,2),event(2000,3)],[event(1000,1),event(2000,3)]):
            r=self.go(e);self.assertEqual(r['turnover'],0);self.assertIn('TIER_SEQUENCE',r['vetoes'])
    def test_repeat_does_not_add(self):
        r=self.go([event(1000,1),event(2000,1),event(3000,2),event(4000,2),event(5000,3),event(6000,3)],policy=Policy(initial=500*S,risk=10*S));self.assertEqual([x['net'] for x in r['rows']],[1000,1000,2000,2000,4000,4000]);self.assertEqual(r['turnover'],4000)
    def test_technical_flags(self):
        for k in ('h4','h1','m15','macd','rsi','momentum','band_ok'):
            r=self.go([event(1000,1,**{k:False if k=='band_ok' else -1})]);self.assertEqual(r['turnover'],0);self.assertEqual(r['vetoes'],['TECHNICAL_VETO'])
    def test_invalid_confirmation_closes(self):
        r=self.go([event(1000,1),event(2000,2,h4=-1)],policy=Policy(initial=500*S,risk=10*S));self.assertEqual(r['pnl'],-22000000);self.assertEqual(r['exits'][0]['reason'],'TECHNICAL_VETO')
    def test_opposite_confirmation_closes(self):
        r=self.go([event(1000,1),event(2000,2,-1)],policy=Policy(initial=500*S,risk=10*S));self.assertEqual(r['rows'][-1]['net'],0);self.assertEqual(r['exits'][0]['reason'],'OPPOSITE_FLAT')
    def test_forecast_missing_opposing(self):
        for k in ('m1','m5'):
            for v in (-1,0):
                r=self.go([event(1000,1),event(2000,2,**{k:v}),event(3000,3)],forecast_gate=True);self.assertIn('FORECAST_VETO',r['vetoes']);self.assertEqual(r['turnover'],0)
    def test_dual_forecast_pass(self):
        self.assertEqual(self.go(phases(),forecast_gate=True)['pnl'],78000000)
    def test_future_or_stale(self):
        with self.assertRaisesRegex(ValueError,'SIGNAL_CLOCK'):self.go([event(1000,1,available=1000)])
        with self.assertRaisesRegex(ValueError,'FORECAST_CLOCK'):self.go([event(1000,1,forecast_at=1000)])
        r=self.go([event(1000,1),event(400000,2,forecast_at=1)],forecast_gate=True);self.assertIn('FORECAST_VETO',r['vetoes'])
    def test_timeout_virtual_episode(self):
        r=self.go([event(1000,1),event(1201000,2),event(1202000,3)]);self.assertFalse(r['episode_open']);self.assertEqual(r['turnover'],0);self.assertEqual(r['exits'][0]['reason'],'EARLY_TIMEOUT')
    def test_stop_priority_gap(self):
        r=self.go(phases()[:3]+[event(4000,2,mid=109700000)]);self.assertEqual(r['exits'][0]['reason'],'TIER_STOP');self.assertEqual(r['pnl'],-322000000)
    def test_margin_restriction(self):
        r=self.go(phases(),policy=Policy(initial=25*S));self.assertEqual(r['turnover'],0);self.assertEqual(r['rows'][2]['reference'],0)
    def test_unresolved(self):
        r=self.go(phases()[:3]);self.assertTrue(r['unresolved']);self.assertIsNone(r['pnl'])
    def test_frozen_reference(self):
        p=Policy(initial=500*S,risk=10*S);r=self.go([event(1000,1),event(2000,2,mid=110200000),event(3000,3,mid=110400000)],policy=p,max_units=4000);self.assertEqual(r['rows'][-1]['reference'],4000);self.assertLessEqual(abs(r['rows'][-1]['net']),4000)
    def test_matched_replay(self):
        for path in random_paths():
            for gate in (False,True):
                r=self.go(adapt(path),forecast_gate=gate);self.assertFalse(r['unresolved']);self.assertFalse(r['episode_open'])
                for x in r['rows']:
                    self.assertLessEqual(abs(x['net']),x['reference']*[0,2500,5000,10000][x['tier']]//10000)
                    self.assertEqual(x['net']%1000,0)
    def test_reproducibility(self):self.assertEqual(benchmark(),benchmark())

if __name__=='__main__':unittest.main(verbosity=2)
