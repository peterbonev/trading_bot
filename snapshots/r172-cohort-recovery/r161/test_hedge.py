import random
import unittest
from decimal import Decimal as D
from dataclasses import replace
from hedge import Quote,Policy,replay,scenarios,S,UNIT

class Tests(unittest.TestCase):
    def run_case(self,name,mode,gated=False,**kw):
        return replay(scenarios()[name],mode,gated=gated,**kw)
    def test_matched_paths(self):
        for name,path in scenarios().items():
            a,b=(replay(path,m,gated=False) for m in ('hedge','net'))
            with self.subTest(name=name):
                self.assertEqual([x['net'] for x in a['rows']],[x['net'] for x in b['rows']])
                self.assertLessEqual(a['pnl'],b['pnl']);self.assertGreaterEqual(a['max_margin'],b['max_margin'])
                self.assertFalse(a['execution_enabled']);self.assertFalse(b['data_qualified'])
    def test_continuation(self):
        for name in ('bull_continuation','bear_continuation'):
            a,b=(self.run_case(name,m) for m in ('hedge','net'))
            self.assertEqual((a['pnl'],b['pnl']),(184000000,206000000))
            self.assertEqual((a['turnover_units'],b['turnover_units']),(6000,4000))
    def test_reversal(self):
        for name in ('bull_to_bear','bear_to_bull'):
            a,b=(self.run_case(name,m) for m in ('hedge','net'))
            self.assertEqual((a['pnl'],b['pnl']),(-6000000,16000000))
    def test_false_confirmation(self):
        for name in ('false_bull_confirmation','false_bear_confirmation'):
            a,b=(self.run_case(name,m) for m in ('hedge','net'))
            self.assertEqual((a['pnl'],b['pnl']),(-176000000,-154000000))
            self.assertEqual(a['exits'][0]['reason'],'CONTRADICTION')
    def test_timeout_cost(self):
        a,b=(self.run_case('flat_timeout',m) for m in ('hedge','net'))
        self.assertEqual((a['pnl'],b['pnl']),(-66000000,-22000000))
        self.assertEqual((a['fees'],b['fees']),(30000000,10000000))
    def test_margin(self):
        a,b=(self.run_case('tight_margin',m,True,policy=Policy(initial=50*S)) for m in ('hedge','net'))
        self.assertEqual(a['turnover_units'],0);self.assertEqual(len(a['vetoes']),1);self.assertEqual(b['pnl'],206000000)
    def test_confirmation_gate(self):
        a,b=(self.run_case('bull_continuation',m,True) for m in ('hedge','net'))
        self.assertEqual(a['exits'][0]['reason'],'CONFIRM_VETO_FLAT');self.assertEqual(b['exits'][0]['reason'],'EXIT')
        self.assertGreater(a['vetoes'][0]['stress_loss'],2*S)
    def test_gap(self):
        for m in ('hedge','net'):
            r=self.run_case('adverse_gap',m,True);self.assertEqual(r['exits'][0]['reason'],'BASKET_STOP');self.assertLess(r['pnl'],-2*S)
    def test_spread(self):
        for m in ('hedge','net'):
            r=self.run_case('wide_spread',m,True);self.assertEqual(r['pnl'],0);self.assertEqual(len(r['vetoes']),1)
    def test_unresolved(self):
        r=replay(scenarios()['bull_continuation'][:1],'hedge');self.assertTrue(r['unresolved']);self.assertIsNone(r['pnl'])
    def test_causality(self):
        q=scenarios()['bull_continuation'][0]
        for bad in (replace(q,available=q.at),replace(q,available=-1)):
            with self.assertRaisesRegex(ValueError,'AVAILABILITY'):replay([bad],'net')
        with self.assertRaisesRegex(ValueError,'QUOTE'):replay([q,q],'net')
    def test_no_pyramiding(self):
        q=scenarios()['bull_continuation'][0];r=replay([q,replace(q,at=2000,available=1999)],'hedge');self.assertEqual(r['max_gross_units'],3000);self.assertEqual(r['turnover_units'],3000)
    def test_random_decimal_parity(self):
        rng=random.Random(161)
        for i in range(240):
            bias=rng.choice((-1,1));confirm=rng.choice((-1,0,1));mid=[110000000]+[110000000+rng.randrange(-200,201)*1000 for _ in range(2)]
            spreads=[rng.randrange(1,11)*2000 for _ in range(3)]
            action=['EARLY_LONG' if bias==1 else 'EARLY_SHORT','CONFIRM_LONG' if confirm==1 else 'CONFIRM_SHORT' if confirm==-1 else 'NONE','EXIT']
            qs=[Quote((j+1)*1000,m-w//2,m+w//2,a,(j+1)*1000-1) for j,(m,w,a) in enumerate(zip(mid,spreads,action))]
            start=(2,1) if bias==1 else (1,2)
            end=(start[0],0) if confirm==1 else (0,start[1]) if confirm==-1 else start
            for mode in ('hedge','net'):
                states=[start,end,(0,0)]
                if mode=='net':states=[(max(l-s,0),max(s-l,0)) for l,s in states]
                # Independent decimal cash flows by change in leg counts.
                net=D(0);prev=(0,0)
                for q,new in zip(qs,states):
                    for d in (new[0]-prev[0],prev[1]-new[1]):
                        if d:
                            px=D(q.ask if d>0 else q.bid)/S+(D('0.00005') if d>0 else -D('0.00005'))
                            net-=D(d*UNIT)*px+D(abs(d))*D('0.05')
                    prev=new
                r=replay(qs,mode,gated=False)
                self.assertEqual(r['pnl'],int(net*S),(i,mode))
            h,n=(replay(qs,m,gated=False) for m in ('hedge','net'))
            self.assertGreater(n['pnl'],h['pnl'])

if __name__=='__main__':unittest.main(verbosity=2)
