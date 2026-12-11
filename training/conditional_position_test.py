import unittest
from dataclasses import replace
import numpy as np
import torch
from frozen_economics_test import models
from fit_position_test import fixture
from fit_position import inputs, Fitted, WIDTHS
from fit_method_bank import Net
from conditional_position import Risk, conditional_teacher, fit, calibrate, evaluate, estimate
from position_replay import KEEP, EXTEND, PAIR, CLOSE, Decision

# Distinct synthetic continuation paths; branch probabilities are assumed,
# not estimated from market data. Variation is confined to future events.
SCENARIOS = (
    (1,1,[101,101.5,102.5,103,103.5,104,104,104,104,104],
     [101,101.5,100,99,98,97,97,97,97,97],(.8,.2)),
    (1,1,[101,100.2,101,102.5,103,104,104,104,104,104],
     [101,100.3,101.5,102.5,103,104,105,105,105,105],(.5,.5)),
    (1,1,[101,102.5,101,100,99,97,97,97,97,97],
     [101,102.7,101,100,99,96,96,96,96,96],(.5,.5)),
    (1,-1,[101,100,99,98,97,97,97,97,97,97],
     [101,100.2,99,98,97,96,96,96,96,96],(.5,.5)),
)


def group(t,ident,s,side=1):
    _,trend,pa,pb,w=s
    a=fixture(t,ident,8,side,trend*side,[100+side*(v-100) for v in pa]);b=fixture(t,ident,8,side,trend*side,[100+side*(v-100) for v in pb]);return {**a,'capture':a['captures'][a['events'][0].market.quote.ms],'branches':(a['events'],b['events']),'weights':w}


def later(t,fold):
    # Distinct later paths, with no branches supplied to inference.
    paths=((1,1,[101,101.6,102.6,103.1,103.8,104.1,104.1,104.1,104.1,104.1]),
           (1,1,[101,100.1,101.2,102.4,103.2,104.3,104.3,104.3,104.3,104.3]),
           (1,1,[101,102.6,101.1,100.1,99,97.1,97.1,97.1,97.1,97.1]),
           (1,-1,[101,100.1,99.1,98.1,97.1,97.1,97.1,97.1,97.1,97.1]))
    return [fixture(t+240*i,fold*100+i,fold,d,s,p) for i,(d,s,p) in enumerate(paths)]


class ConditionalTests(unittest.TestCase):
    def test_one_action_across_branches(self):
        g=group(66000,801,SCENARIOS[0]);p,k=g['position'],g['policy']
        best,values=conditional_teacher(p,g['branches'],k,g['weights'],(.5,),(3.,))
        self.assertEqual(best.decision.action,PAIR);self.assertGreater(best.mean_gain,0);self.assertEqual(best.underperform,0)
        ext=next(v for v in values if v.decision.action==EXTEND);self.assertGreater(best.mean_gain,ext.mean_gain)
        self.assertEqual(values[0].mean_gain,0)
        # Same origin, different suffix distribution: still a single chosen action.
        for i,expected in ((1,EXTEND),(2,KEEP),(3,CLOSE)):
            h=group(66240+i*240,802+i,SCENARIOS[i]);v,_=conditional_teacher(h['position'],h['branches'],h['policy'],h['weights'],(.5,),(3.,));self.assertEqual(v.decision.action,expected)
        print('conditional values',[(v.decision.action,round(v.mean_gain,4),round(v.downside,4),round(v.underperform,4)) for v in values])

    def test_reject_distribution_and_guard(self):
        g=group(66000,801,SCENARIOS[0]);p,k=g['position'],g['policy'];a,b=g['branches']
        for paths,w in (((a,a),(.5,.5)),((a,b),(.3,.3)),((a,b),(.0,1.)),((a,[replace(b[0],ack='unknown'),*b[1:]]),(.5,.5))):
            with self.assertRaises(ValueError):conditional_teacher(p,paths,k,w,(.5,),(3.,))
        paths=tuple([replace(path[0],market=replace(path[0].market,halted=True)),*path[1:]] for path in (a,b));self.assertIsNone(conditional_teacher(p,paths,k,(.5,.5),(.5,),(3.,)))
        best,_=conditional_teacher(p,(a,b),k,(.8,.2),(.5,),(3.,),Risk(min_gain=1e6));self.assertEqual(best.decision.action,KEEP)

    def test_ambiguous_context(self):
        bank,_=models();a=group(66000,801,SCENARIOS[0]);b=group(66240,802,SCENARIOS[1])
        def x(g):return inputs(bank,g['capture'],g['position'],g['branches'][0][0].market,g['policy'])
        np.testing.assert_array_equal(x(a),x(b))
        # Same observable state, conflicting optimal labels in two distributions.
        for g,action in ((a,PAIR),(b,EXTEND)):
            v,_=conditional_teacher(g['position'],g['branches'],g['policy'],g['weights'],(.5,),(3.,));self.assertEqual(v.decision.action,action)

    def test_validation_admits_only_measured_improvement(self):
        bank,_=models();net=Net(WIDTHS)
        with torch.no_grad():
            for p in net.parameters():p.zero_()
            net.layers[-1].bias[CLOSE]=8.
        f=Fitted(bank,net.eval(),68000*60000,frozenset(),[],(0,0,0,0),.5)
        # Controlled reversal fixture: a CLOSE policy genuinely improves these
        # validation paths. The later holdout remains outside threshold tuning.
        v=[later(69000,9)[-1]];h=[later(71400,10)[-1]]
        s=calibrate(f,v);self.assertTrue(s.enabled);self.assertEqual(s.fitted.confidence,.9)
        self.assertGreater(evaluate(s,h)['mean_gain'],0)
        blocked=calibrate(f,[later(69000,9)[0]]);self.assertFalse(blocked.enabled)

    def test_fit_and_validation_only_admission(self):
        torch.set_num_threads(1);torch.manual_seed(31);bank,_=models()
        groups=[group(66000+240*i,810+i,SCENARIOS[i%4],1 if i<4 else -1) for i in range(8)]
        f=fit(bank,groups,after_ms=65000*60000,sl_axis=(.5,),tp_axis=(3.,),epochs=80)
        self.assertEqual(f.counts,(2,2,2,2));self.assertLess(f.history[-1],f.history[0]);self.assertLess(f.value_loss[-1],f.value_loss[0]);before=f.model.native().copy()
        validation=later(69000,9);holdout=later(71400,10);s=calibrate(f,validation);r=evaluate(s,holdout)
        q=holdout[0];p=q['position'];m=q['events'][0].market;c=q['captures'][m.quote.ms];k=q['policy']
        self.assertEqual(estimate(f,c,p,m,k,Decision(KEEP,p.revision)),(0.,0.,0.))
        g,d,u=estimate(f,c,p,m,k,Decision(PAIR,p.revision,.5,3.));self.assertTrue(np.isfinite(g));self.assertGreaterEqual(d,0);self.assertTrue(0<=u<=1)
        self.assertEqual(r['resolved'],4);np.testing.assert_array_equal(before,f.model.native())
        self.assertTrue(not s.enabled or s.report['mean_gain']>0)
        blocked=calibrate(f,validation,min_gain=1e6);self.assertFalse(blocked.enabled);self.assertEqual(evaluate(blocked,holdout)['mean_gain'],0)
        with self.assertRaises(ValueError):evaluate(s,[{**validation[0],'fold':10}])
        with self.assertRaises(ValueError):fit(bank,[groups[0],groups[0]],after_ms=65000*60000,sl_axis=(.5,),tp_axis=(3.,),epochs=1)
        print('conditional fit',f.counts,f.history[0],f.history[-1],'value loss',f.value_loss);print('validation',s.enabled,s.fitted.confidence,s.report,'trials',[(t,v['mean_gain'],v['updates']) for t,v in s.trials]);print('holdout',r)

if __name__=='__main__':unittest.main()
