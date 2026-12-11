import random
import unittest
from decimal import Decimal as D
from dataclasses import replace
from r161.hedge import Policy, Quote, S, STRESS, SLIP, FEE, risk, transition
from r162.compare import physical, random_paths
from r163.progressive import replay, adapt
from r163.test_progressive import phases
from r164.sizing import Rules

class Tests(unittest.TestCase):
    def test_grid_config(self):
        for args in [(0,1),(100,0),(100,3),(100,1000),(True,1),(100,100,-1)]:
            with self.assertRaises(ValueError):Rules(*args)
    def test_minimum_and_step_independent(self):
        r=Rules(1000,1)
        self.assertTrue(r.valid(1639));self.assertFalse(r.valid(639))
        with self.assertRaisesRegex(ValueError,'QUANTITY_GRID'):
            r.transition(100*S,(1000,0),(1639,0),Quote(1,109999000,110001000))
    def test_invalid_hedged_state(self):
        with self.assertRaisesRegex(ValueError,'QUANTITY_GRID'):
            Rules(1,1).transition(100*S,(1000,1000),(0,0),Quote(1,109999000,110001000))
    def test_fee_floor(self):
        r=Rules(1,1,1_000_000)
        self.assertEqual([r.fee(x) for x in (0,1,100,200,1000)],[0,1000000,1000000,1000000,5000000])
    def test_decimal_cashflow(self):
        q=Quote(1,109999000,110001000);rng=random.Random(164)
        for floor in (0,1000000):
            r=Rules(1,1,floor)
            for _ in range(120):
                a,b=(rng.randrange(-2000,2001) for _ in range(2));delta=b-a
                cash,vol=r.transition(100*S,physical(a),physical(b),q)
                px=D(q.ask+SLIP if delta>0 else q.bid-SLIP)/S
                fee=max(D(floor)/S,D(abs(delta))*D('.00005')) if delta else D(0)
                self.assertEqual(cash,int((D(100)-delta*px-fee)*S));self.assertEqual(vol,abs(delta))
    def test_legacy_replay_parity(self):
        for path in random_paths():
            for gate in (False,True):
                events=list(adapt(path))
                self.assertEqual(replay(events,forecast_gate=gate),replay(events,forecast_gate=gate,rules=Rules(1000,1000)))
    def test_reference_progression(self):
        for d in (-1,1):
            for lev in (30,100):
                for minimum,step,sizes in [(1000,1000,[0,0,1000]),(1000,1,[0,0,1639]),(100,100,[400,800,1600]),(1,1,[409,819,1639])]:
                    r=replay(phases(d),policy=Policy(leverage=lev),rules=Rules(minimum,step))
                    self.assertEqual([x['net'] for x in r['rows']],[d*x for x in sizes]+[0]);self.assertFalse(r['execution_enabled'])
    def test_no_rounding(self):
        r=Rules(100,100);q=Quote(1,109999000,110001000);p=Policy()
        self.assertEqual(r.allocate(p.initial,0,q,p,p.initial,1,100,1),0)
    def test_existing_delta_minimum(self):
        r=Rules(1000,1);q=Quote(1,109999000,110001000);p=Policy(risk=5*S)
        cash,_=r.transition(p.initial,(0,0),(1000,0),q)
        self.assertEqual(r.capacity(cash,1000,q,p,p.initial,1,1500),1000)
    def test_margin_restriction(self):
        q=Quote(1,109999000,110001000);p=Policy(initial=25*S,leverage=30)
        self.assertEqual(Rules(1000,1000).capacity(p.initial,0,q,p,p.initial,1,5000),0)
        self.assertGreater(Rules(1,1).capacity(p.initial,0,q,p,p.initial,1,5000),0)
    def test_spread_veto(self):
        p=Policy();q=Quote(1,109980000,110020000)
        self.assertEqual(Rules(1,1).capacity(p.initial,0,q,p,p.initial,1,5000),0)
    def test_exhaustive_capacity_reference(self):
        rng=random.Random(1640)
        for i in range(180):
            step=rng.choice((1,100,1000));minimum=step*rng.choice((1,2));rules=Rules(minimum,step,rng.choice((0,1000000,10000000)))
            p=Policy(initial=rng.randint(25,150)*S,leverage=rng.choice((30,100)),risk=rng.randint(1,4)*S)
            q0=Quote(1,109999000,110001000);d=rng.choice((-1,1));net=d*minimum if rng.randrange(2) else 0
            cash,_=rules.transition(p.initial,(0,0),physical(net),q0)
            mid=110000000+rng.randrange(-100,101)*1000;q=Quote(2,mid-1000,mid+1000);cap=rng.randint(1,5000)
            expected=0
            # Independent exhaustive enumeration, without optimized stress upper bound.
            for qty in range(minimum,cap+1,step):
                if not rules.valid(d*qty-net):continue
                trial,_=rules.transition(cash,physical(net),physical(d*qty),q)
                eq=rules.liquid(trial,physical(d*qty),q)
                down=replace(q,bid=q.bid-STRESS,ask=q.ask-STRESS);up=replace(q,bid=q.bid+STRESS,ask=q.ask+STRESS)
                loss=max(0,p.initial-min(rules.liquid(trial,physical(d*qty),down),rules.liquid(trial,physical(d*qty),up)))
                margin=(qty*q.ask+p.leverage-1)//p.leverage
                if qty*q.ask<=p.gross_cap and loss<=p.risk and margin+p.reserve+loss<=eq:expected=qty
            self.assertEqual(rules.capacity(cash,net,q,p,p.initial,d,cap),expected,i)
    def test_fees_accounted_at_exit(self):
        r=replay(phases(),rules=Rules(1,1,1000000));self.assertFalse(r['unresolved']);self.assertEqual(r['fees'],1639*2*5000)
    def test_fine_grid_does_not_change_risk_budget(self):
        p=Policy();q=Quote(1,109999000,110001000);rules=Rules(1,1)
        self.assertEqual(rules.capacity(p.initial,0,q,p,p.initial,1,5000),1639)
        self.assertLessEqual(rules.allocate(p.initial,0,q,p,p.initial,1,1639,1),409)

if __name__=='__main__':unittest.main(verbosity=2)
