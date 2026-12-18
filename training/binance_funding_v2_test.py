import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from native_receipt_v2 import HEADER, ARM, QUOTE
from binance_funding_v2 import reconcile, pin, sha


class FundingV2(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp=tempfile.TemporaryDirectory();cls.addClassCleanup(tmp.cleanup)
        cls.lib=Path(tmp.name)/'libfund.so'
        root=Path(__file__).resolve().parents[1]/'experiments/a4_forecast'
        subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Wpedantic','-Werror','-ffp-contract=off','-shared','-fPIC',str(root/'native_fill_cost.c'),str(root/'native_funding_arms.c'),'-lm','-o',str(cls.lib)],check=True)
    def setUp(self):
        self.rows=[dict(sequence=i,event_ms=t,transaction_ms=t,update_id=100+i,bid=str(b),ask=str(b+1),bid_qty='3',ask_qty='3') for i,(t,b) in enumerate([(500,99),(1000,100),(3000,106),(3000,110),(4000,112),(5000,115)],1)]
        self.funding=[dict(symbol='XAUUSDT',fundingTime=t,markPrice='105',fundingRate=r) for t,r in [(2000,'0.001'),(3500,'-0.002'),(4500,'0.003')]]
        self.side='LONG';self.legacy='10';self.amend='2';self.updates=[0,1,1,2]
        self.refresh()
    def refresh(self):
        self.parent=b'TBQSEQ01'+b''.join(QUOTE.pack(x['sequence'],x['event_ms'],float(x['bid']),float(x['ask'])) for x in self.rows)
        self.sidecar=b''.join(json.dumps(x).encode()+b'\n' for x in self.rows)
        self.segment=b'TBQSEQ01'+b''.join(QUOTE.pack(i,x['event_ms'],float(x['bid']),float(x['ask'])) for i,x in enumerate(self.rows[1:],1))
        self.report=json.dumps(dict(status='DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD',blockers=[],corpus=dict(provider='binance',lineage='binance_um_tradfi',symbol='XAUUSDT',stream=dict(count=len(self.rows),stream_sha256=sha(self.parent)),quote_evidence_sha256=sha(self.sidecar)))).encode()
        self.policy=dict(symbol='XAUUSDT',report_sha256=sha(self.report),funding_sha256=pin(self.funding),funding_coverage_reviewed=True,fee_schedule_reviewed=True,funding_start_ms=500,funding_end_ms=6000,expected_funding_ms=[2000,3500,4500],entry_fee='0.001',exit_fee='0.001',legacy_round_trip_bps=self.legacy,amendment_bps=self.amend)
        self.candidate=dict(side=self.side,quantity='2',entry_ms=1000,deadline_ms=5000,entry_sequence=2,local_entry_sequence=1,source_id=1,instrument_id=2,manifest_sha256='1'*64,replay_config_sha256='2'*64,stream_sha256=sha(self.parent),segment_sha256=sha(self.segment),cost_policy_sha256=pin(self.policy))
        self.make_receipt()
    def make_receipt(self):
        self.candidate['cost_policy_sha256']=pin(self.policy);self.candidate['segment_sha256']=sha(self.segment)
        header=HEADER.pack(b'TBMBREC2',*(bytes.fromhex(x) for x in [pin(self.candidate),self.candidate['manifest_sha256'],self.candidate['replay_config_sha256'],sha(self.segment)]),2,1,1,2,1000,5000)
        d=1 if self.side=='LONG' else -1;entry=101 if d==1 else 100
        arms=[]
        for i,u in enumerate(self.updates,3):
            x=self.rows[i-1];fill=float(x['bid'])-1 if d==1 else float(x['ask'])+1
            cost=entry*(float(self.legacy)+u*float(self.amend))/10000
            net=10000*(d*(fill-entry)-cost)/entry
            arms.append(ARM.pack(1,2,x['event_ms'],i-1,i,u,fill,cost,net))
        self.raw=header+b''.join(arms)
    def trusted(self):
        return dict(parent=sha(self.parent),sidecar=sha(self.sidecar),segment=sha(self.segment),receipt=sha(self.raw),report=sha(self.report),candidate=pin(self.candidate),policy=pin(self.policy),funding=pin(self.funding),library=sha(self.lib.read_bytes()))
    def run_cost(self,trust=None):
        return reconcile(self.parent,self.sidecar,self.segment,self.raw,self.report,self.candidate,self.policy,self.funding,self.lib,self.trusted() if trust is None else trust)
    def test_long(self):
        r=self.run_cost();a,b,c,d=r['result'];self.assertAlmostEqual(a['net'],7.378)
        self.assertAlmostEqual(b['net'],15.3296);self.assertEqual(a['close_ms'],b['close_ms']);self.assertNotEqual(a['exit_sequence'],b['exit_sequence'])
        self.assertAlmostEqual(d['amendment'],.0808);self.assertFalse(r['training_qualified'])
    def test_short(self):
        self.side='SHORT';self.refresh();a=self.run_cost()['result'][0];self.assertAlmostEqual(a['funding'],.21);self.assertAlmostEqual(a['net'],-16.206)
    def test_trust(self):
        t=self.trusted();t['receipt']='0'*64
        with self.assertRaises(ValueError):self.run_cost(t)
    def test_liquidity(self):
        self.rows[3]['bid_qty']='1.9999999999999999999';self.refresh()
        with self.assertRaises(ValueError):self.run_cost()
    def test_funding_missing(self):
        self.funding.pop();self.refresh()
        with self.assertRaises(ValueError):self.run_cost()
    def test_funding_tie(self):
        self.funding[0]['fundingTime']=3000;self.refresh();self.policy['expected_funding_ms']=[3000,3500,4500];self.make_receipt()
        with self.assertRaises(ValueError):self.run_cost()
    def test_legacy_mismatch(self):
        self.policy['legacy_round_trip_bps']='20';self.make_receipt()
        with self.assertRaises(ValueError):self.run_cost()
    def test_fixed_amendment(self):
        self.updates[0]=1;self.refresh()
        with self.assertRaises(ValueError):self.run_cost()
    def test_parent_segment(self):
        self.segment=self.segment[:8]+QUOTE.pack(1,1000,99,101)+self.segment[40:];self.make_receipt()
        with self.assertRaises(ValueError):self.run_cost()
    def test_update_regression(self):
        self.rows[3]['update_id']=103;self.refresh()
        with self.assertRaises(ValueError):self.run_cost()


if __name__=='__main__':unittest.main()
