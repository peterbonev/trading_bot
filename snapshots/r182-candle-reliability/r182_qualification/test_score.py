import copy
import hashlib
import json
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
import score as m

T = 1735689600000  # synthetic 2025-01-01 UTC
END = T + 120*m.DAY


def candidate(symbol, i, d=1):
    return {'id': hashlib.sha256(f'{symbol}:{i}'.encode()).hexdigest(), 'symbol': symbol,
            'at': T+i*m.HORIZON, 'direction': d, 'bid': '100', 'ask': '100.01',
            'stop': '99.9' if d == 1 else '100.11', 'target': '100.3' if d == 1 else '99.7',
            'qty': '10', 'reduce_qty': '5', 'multiplier': '1', 'fee_per_qty': '0.001'}


def path(c, win=True):
    d=c['direction']; t=c['at']
    if win: b,a=('100.31','100.32') if d == 1 else ('99.68','99.69')
    else: b,a=('99.89','99.90') if d == 1 else ('100.12','100.13')
    return {'id':c['id'],'quotes':[{'at':t,'bid':c['bid'],'ask':c['ask']}]+[
        {'at':t+dt,'bid':b,'ask':a} for dt in range(2000,m.HORIZON+1,2000)]}


def build(n=1, split=False, source='SYNTHETIC'):
    rows=[candidate(s,i,1 if i%2==0 else -1) for s in m.SYMBOLS for i in range(n)]
    digest=m.canonical(rows); manifest=m.freeze(rows,digest,T,END,source); mid=m.canonical(manifest)
    ds=[]; os=[]
    for i,c in enumerate(rows):
        win=not split or i%n<n//2
        ds.append({'id':c['id'],'model':m.MODEL,'decision':'APPROVE' if win else 'REJECT','at':c['at']+1000,
                   'attempted':True,'reserved_nano_usd':m.RESERVE_NANO})
        os.append(path(c,win))
    return manifest,rows,digest,{'manifest_id':mid,'rows':ds},{'manifest_id':mid,'rows':os}


class Tests(unittest.TestCase):
    def test_paired_screen_pass_but_never_qualified(self):
        args=build(60,True); r=m.score(*args); t=r['total']
        self.assertEqual(r['status'],'SCREEN_PASS_UNQUALIFIED'); self.assertFalse(r['qualified']); self.assertFalse(r['ordersAuthorized'])
        self.assertEqual(t['candidates'],180); self.assertEqual(t['accepted'],90); self.assertEqual(t['attempted'],180)
        self.assertEqual(t['baseline_accuracy'],.5);self.assertEqual(t['accepted_accuracy'],1);self.assertEqual(t['coverage'],.5)
        self.assertEqual(Decimal(t['reserved_inference_usd']),Decimal('7.3728'));self.assertGreater(Decimal(t['incremental_net_usd']),0)
        self.assertGreater(t['wilson_lower_95'],.85); self.assertEqual(r['metric_blockers'],[])
    def test_small_perfect_sample_fails(self):
        r=m.score(*build());self.assertEqual(r['status'],'SCREEN_FAIL');self.assertIn('WILSON',r['metric_blockers']);self.assertIn('EUR/USD:SAMPLE',r['metric_blockers'])
    def test_claimed_broker_source_never_qualifies(self):
        r=m.score(*build(60,True,'ICM_DEMO_CLAIMED'));self.assertEqual(r['status'],'SCREEN_PASS_UNQUALIFIED'); self.assertFalse(r['qualified'])
    def test_reject_all_not_accuracy_pass(self):
        args=build();
        for d in args[3]['rows']:d['decision']='REJECT'
        r=m.score(*args);self.assertEqual(r['total']['accepted'],0);self.assertEqual(r['total']['accepted_accuracy'],0);self.assertIn('EUR/USD:COVERAGE',r['metric_blockers']);self.assertLess(Decimal(r['total']['gated_net_usd']),0)
    def test_approval_without_incremental_net_fails(self):
        r=m.score(*build(30));self.assertIn('INCREMENTAL_NET',r['metric_blockers']);self.assertEqual(r['total']['accepted_accuracy'],1)
    def test_reduced_quantity_and_attempted_hold_cost(self):
        args=build();ds=args[3]['rows'];ds[0]['decision']='REDUCE';ds[1]['decision']='HOLD';ds[2].update(decision='HOLD',attempted=False,reserved_nano_usd=0)
        r=m.score(*args);t=r['total'];self.assertEqual(t['accepted'],1);self.assertEqual(t['attempted'],2);self.assertEqual(Decimal(t['gated_net_before_inference_usd']),Decimal('1.495'));self.assertEqual(Decimal(t['reserved_inference_usd']),Decimal('0.08192'))
    def test_missing_duplicate_and_extra_decisions_or_outcomes(self):
        for j in (3,4):
            for change in (lambda r:r.pop(),lambda r:r.append(r[0]),lambda r:r.append({'id':'f'*64})):
                args=build();change(args[j]['rows']);self.assertRaises(ValueError,m.score,*args)
    def test_cohort_mutation_and_wrong_manifest_binding(self):
        args=build();args[1][0]['qty']='100';self.assertRaises(ValueError,m.score,args[0],args[1],m.canonical(args[1]),*args[3:])
        args=build();args[3]['manifest_id']='0'*64;self.assertRaises(ValueError,m.score,*args)
    def test_overlap_window_symbol_and_geometry(self):
        for mutation in (lambda r:r.append(candidate('EUR/USD',0,-1)),lambda r:r[0].update(at=T-900000),lambda r:r[0].update(target='100.02'),lambda r:r[0].update(reduce_qty='11'),lambda r:r.pop()):
            args=build();mutation(args[1]);self.assertRaises(ValueError,m.freeze,args[1],m.canonical(args[1]),T,END,'SYNTHETIC')
        args=build();self.assertRaises(ValueError,m.freeze,args[1],args[2],T,END-1,'SYNTHETIC')
    def test_model_staleness_no_cost_and_extra_fields(self):
        for change in ({'model':'other'},{'at':T+15000},{'reserved_nano_usd':0},{'attempted':False},{'direction':-1},{'at':T-1}):
            args=build();args[3]['rows'][0].update(change);self.assertRaises(ValueError,m.score,*args)
    def test_invalid_outcome_path(self):
        for change in (lambda q:q.pop(),lambda q:q.pop(1),lambda q:q[0].update(bid='99'),lambda q:q[1].update(ask='0'),lambda q:q[1].update(at=T),lambda q:q[1].update(at=T-1)):
            args=build();change(args[4]['rows'][0]['quotes']);self.assertRaises(ValueError,m.score,*args)
    def test_stop_first_then_recovery_not_profitable(self):
        c=candidate('EUR/USD',0);r=path(c,True);r['quotes'][1].update(bid='99.80',ask='99.81');correct,net=m.outcome(c,r)
        self.assertTrue(correct);self.assertEqual(net,Decimal('-0.211'))
    def test_short_executable_ask_and_fees(self):
        c=candidate('EUR/USD',0,-1);correct,net=m.outcome(c,path(c,True));self.assertTrue(correct);self.assertEqual(net,Decimal('0.309'))
        c=candidate('EUR/USD',0,1);r=path(c,True)
        for q in r['quotes'][1:]:q.update(bid='100.011',ask='100.021')
        correct,net=m.outcome(c,r);self.assertFalse(correct);self.assertEqual(net,0)
    def test_duplicate_json_keys_and_non_decimal_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.json';p.write_text('{"a":1,"a":2}');self.assertRaises(ValueError,m.load,p)
        for x in ('NaN','1e3','-1','1.0000000001',1.0):self.assertRaises(ValueError,m.number,x)
    def test_wilson_not_point_accuracy(self):
        self.assertLess(m.wilson(85,100),.85);self.assertGreater(m.wilson(90,90),.85);self.assertEqual(m.wilson(0,0),0)


if __name__=='__main__':unittest.main(verbosity=2)
