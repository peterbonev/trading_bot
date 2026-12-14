import json
import unittest
import binance_funding_v2_test as predecessor
from funding_objective_review import evaluate, OBJECTIVE
from binance_funding_v2 import pin, sha


class Objective(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        predecessor.FundingV2.setUpClass();cls.addClassCleanup(predecessor.FundingV2.doClassCleanups)
    def setUp(self):
        self.f=predecessor.FundingV2();self.f.setUp();self.addCleanup(self.f.doCleanups)
        f=self.f
        self.m=dict(schema='TBMULTICORPUS01',status='STRUCTURAL_PASS',provider='binance',lineage='binance_um_tradfi',symbol='XAUUSDT',source_id=1,instrument_id=2,count=len(f.rows),stream_sha256=sha(f.parent))
        self.o=dict(OBJECTIVE);self.c=dict(schema='TBFUNDINGREPLAYCONFIG01',objective_sha256=sha(self.raw(self.o)),cost_policy_sha256=pin(f.policy),legacy_cost_decomposition='commission_only_plus_separate_amendment',settlement='linear_usdt',**{k:f.policy[k] for k in ('legacy_round_trip_bps','amendment_bps','entry_fee','exit_fee')})
    @staticmethod
    def raw(x):return json.dumps(x,sort_keys=True).encode()
    def run_review(self,trust=None):
        f=self.f;m,c,o=map(self.raw,(self.m,self.c,self.o));f.candidate.update(manifest_sha256=pin(self.m),replay_config_sha256=sha(c));f.make_receipt()
        pins=dict(manifest=sha(m),config=sha(c),objective=sha(o))
        return evaluate(f.parent,f.sidecar,f.segment,f.raw,f.report,f.candidate,f.policy,f.funding,f.lib,f.trusted(),m,c,o,pins if trust is None else trust)
    def test_pass(self):
        r=self.run_review();self.assertAlmostEqual(r['values']['combined'],1241.049504950495);self.assertEqual(r['delta_bps']['fixed'],0);self.assertFalse(r['training_qualified'])
    def test_config(self):
        self.c['legacy_round_trip_bps']='11'
        with self.assertRaises(ValueError):self.run_review()
    def test_decomposition(self):
        self.c['legacy_cost_decomposition']='unknown'
        with self.assertRaises(ValueError):self.run_review()
    def test_objective(self):
        self.o['schema']='TBFOURARMOBJECTIVE01';self.c['objective_sha256']=sha(self.raw(self.o))
        with self.assertRaises(ValueError):self.run_review()
    def test_manifest(self):
        self.m['source_id']=3
        with self.assertRaises(ValueError):self.run_review()
    def test_pins(self):
        with self.assertRaises(ValueError):self.run_review({})

if __name__=='__main__':unittest.main()
