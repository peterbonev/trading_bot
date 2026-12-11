import unittest
from types import SimpleNamespace
from r169.tiers import Tracker, EpisodeTracker, Observer, review, M, Grid, Observation
from r121.pivot_core import stage
from r126.recovery import State
from r128.retest import Episode, advance

S=5*M

def bar(i,c=1.1,*,frame=5,hi=None,lo=None,late=0,quality='FULL_OPEN'):
    s=frame*M;t=(i+1)*s
    p=lambda x:round(x*200000000)
    return dict(frame='M'+str(frame),start_ms=t-s,end_ms=t,observed_at_ms=t+late,quality=quality,full_window=True,all_minutes_mid_observed=True,mid2_scale=200000000,mid2=[p(c),p(c if hi is None else hi),p(c if lo is None else lo),p(c)])


def path(d=1):
    return [bar(i,hi=1.101,lo=1.099) for i in range(5)]+[bar(i,1.1+d*x) for i,x in enumerate((.0009,.0014,.0021),5)]


def sequence(d=1):
    a=Tracker(5);e=EpisodeTracker('EUR/USD');return [(o,e.push(o)) for r in path(d) if (o:=a.push(r))]


def plan(i,factor=10000):
    d=i.direction;q=i.observed+1
    p=dict(execution_enabled=False,signal_ms=i.at,quote_ms=q,sleeve='LONG_B' if d==1 else 'SHORT_B',factor_bp=factor,stop=109900000 if d==1 else 110200000,target=110200000 if d==1 else 109900000)
    return dict(execution_enabled=False,reason='SHADOW_PLAN',symbol=i.symbol,signal_ms=i.at,quote_ms=q,bid=110000000,ask=110002000,plan=p)

class Tests(unittest.TestCase):
    def test_grid_is_prior_complete_block(self):
        a=Tracker(5);obs=[a.push(r) for r in path()];self.assertTrue(all(o.grid is None for o in obs[:5]));g=obs[5].grid
        self.assertEqual(g.end,5*S);self.assertEqual(g.observed,5*S);self.assertAlmostEqual(g.levels[0],1.1);self.assertAlmostEqual(g.levels[2][1],1.101236);self.assertEqual(obs[5].crosses,((1,1),))
    def test_mirrored_progression(self):
        for d in (-1,1):
            v=sequence(d)[-3:];self.assertEqual([i.tier for _,i in v],[1,2,3]);self.assertEqual([i.direction for _,i in v],[d]*3);self.assertEqual([i.action for _,i in v],['EARLY_VIRTUAL','ADVANCE','ADVANCE']);self.assertEqual([review(i)['tier_ceiling_bp'] for _,i in v],[2500,5000,10000]);self.assertTrue(all(not review(i)['effective_ceiling_bp'] for _,i in v))
    def test_skipped_early_and_skipped_confirmation(self):
        a=Tracker(5);e=EpisodeTracker('EUR/USD')
        for r in path()[:5]:e.push(a.push(r))
        i=e.push(a.push(bar(5,1.1021)));self.assertEqual(i.reason,'NO_SEQUENTIAL_EARLY');self.assertEqual(i.tier,0)
        a=Tracker(5);e=EpisodeTracker('EUR/USD')
        for r in path()[:6]:e.push(a.push(r))
        i=e.push(a.push(bar(6,1.1021)));self.assertEqual((i.action,i.reason),('INVALIDATE','SKIPPED_TIER'))
    def test_repeated_level_no_new_allocation(self):
        a=Tracker(5);e=EpisodeTracker('EUR/USD')
        for r in path()[:6]:e.push(a.push(r))
        i=e.push(a.push(bar(6,1.10091)));self.assertEqual(i.tier,1);self.assertEqual(i.action,'NONE');self.assertEqual(review(i)['effective_ceiling_bp'],0)
    def test_retreat_invalidates(self):
        a=Tracker(5);e=EpisodeTracker('EUR/USD')
        for r in path()[:7]:e.push(a.push(r))
        i=e.push(a.push(bar(7,1.1009)));self.assertEqual((i.action,i.reason),('INVALIDATE','LEVEL_INVALIDATED'))
    def test_grid_rollover(self):
        a=Tracker(5);e=EpisodeTracker('EUR/USD')
        for r in path()+[bar(8,1.1021),bar(9,1.1021)]:e.push(a.push(r))
        i=e.push(a.push(bar(10,1.1021)));self.assertEqual((i.action,i.reason),('INVALIDATE','GRID_ROLLOVER'))
    def test_invalid_and_missing_reset(self):
        for row in (bar(6,quality='CLOSED'),bar(6,quality='INVALID'),bar(7)):
            a=Tracker(5);e=EpisodeTracker('EUR/USD')
            for r in path()[:6]:e.push(a.push(r))
            i=e.push(a.push(row));self.assertEqual(i.action,'INVALIDATE');self.assertEqual(i.reason,'DATA_OR_CLOCK')
    def test_late_previous_bar_and_observation(self):
        a=Tracker(5);rs=path();rs[4]=replace_dict(rs[4],observed_at_ms=6*S)
        for r in rs[:5]:a.push(r)
        self.assertIsNone(a.push(rs[5]).grid)
        a=Tracker(5);e=EpisodeTracker('EUR/USD')
        for r in path()[:5]:e.push(a.push(r))
        i=e.push(a.push(bar(5,1.1009,late=M+1)));self.assertEqual(i.action,'NONE')
    def test_same_price_on_new_grid_no_cross(self):
        a=Tracker(5)
        for r in path()+[bar(8,1.1021),bar(9,1.1021)]:a.push(r)
        self.assertEqual(a.push(bar(10,1.1021)).crosses,())
    def test_malformed_bar(self):
        for change in (dict(mid2_scale=1),dict(full_window=False),dict(observed_at_ms=1),dict(mid2=[220000000,219000000,221000000,220000000])):
            with self.assertRaises(ValueError):Tracker(5).push(replace_dict(bar(0),**change))
    def test_bounded_and_direction_flip(self):
        a=Tracker(5)
        for k in range(25):a.push(bar(k,1.1+k*.00001,hi=1.1+k*.00001+.00002,lo=1.1+k*.00001-.00002))
        o=a.push(bar(25,1.09));self.assertEqual(o.direction,1);self.assertIn((-1,3),o.crosses);self.assertEqual(o.local_direction,-1);self.assertLessEqual(len(a.history),20);self.assertLessEqual(len(a.block),5)
    def test_review_only_restricts_original_plan(self):
        for _,i in sequence()[-2:]:
            for factor in (5000,10000):
                r=review(i,plan(i,factor),State(at=i.at,data=False));self.assertEqual(r['effective_ceiling_bp'],r['tier_ceiling_bp']*factor//10000);self.assertEqual(r['risk_ceiling'],200000000*r['effective_ceiling_bp']//10000);self.assertFalse(r['execution_enabled']);self.assertEqual(r['admission'],'HOLD')
        _,i=sequence()[-3];self.assertEqual(review(i,plan(i),State(at=i.at,data=False))['effective_ceiling_bp'],0)
    def test_plan_and_recovery_vetoes(self):
        _,i=sequence()[-2];p=plan(i);s=State(at=i.at,data=False)
        for bad in (None,replace_dict(p,reason='GEOMETRY_VETO'),replace_dict(p,symbol='GBP/USD'),replace_dict(p,quote_ms=i.at+M+1),replace_dict(p,plan=replace_dict(p['plan'],factor_bp=15000)),replace_dict(p,plan=replace_dict(p['plan'],sleeve='SHORT_B')),replace_dict(p,plan=replace_dict(p['plan'],stop=p['ask']))):
            self.assertEqual(review(i,bad,s)['effective_ceiling_bp'],0)
        for bad in (None,State(at=i.at),State(at=i.at,data=False,shock=True),State(at=i.at,data=False,volatility=True),State(at=i.at-S,data=False)):
            self.assertEqual(review(i,p,bad)['effective_ceiling_bp'],0)
    def test_retest_phase_not_tier(self):
        _,i=sequence()[-2];p=plan(i);s=State(at=i.at,data=False);g=(1.1,.002,(1.100764,1.101236,1.102),(1.099236,1.098764,1.098))
        q=SimpleNamespace(label='DIRECTIONAL_BREAKOUT',direction=1);ep=advance(Episode(),i.at-3*S,1.1009,q,g)
        for t,price in ((i.at-2*S,1.100764),(i.at-S,1.1009),(i.at,1.1009)):ep=advance(ep,t,price,q,g)
        self.assertEqual((ep.phase,ep.tier),('CONFIRMED',1));self.assertEqual(review(i,p,s,retest=ep,strict_retest=True)['effective_ceiling_bp'],0)
        # Independent strict R128 gate, not a phase-to-tier mapping.
        ep=advance(Episode(),i.at-3*S,1.1014,q,g)
        for t,price in ((i.at-2*S,1.101236),(i.at-S,1.1014),(i.at,1.1014)):ep=advance(ep,t,price,q,g)
        self.assertEqual((ep.phase,ep.tier),('CONFIRMED',2));self.assertEqual(review(i,p,s,retest=ep,strict_retest=True)['effective_ceiling_bp'],5000)
    def test_batch_consumer(self):
        ob=Observer('EUR/USD');out=[]
        for k,r in enumerate(path()):out.extend(ob.push([bar(k*5+4,frame=1),r]))
        self.assertEqual([i.tier for _,i in out[-3:]],[1,2,3]);self.assertEqual(ob.trackers[1].frame,1)

def replace_dict(x,**kw):return dict(x,**kw)

if __name__=='__main__':unittest.main(verbosity=2)
