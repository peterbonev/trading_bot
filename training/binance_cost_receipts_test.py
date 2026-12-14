"""Synthetic Binance cost receipt tests; no data acquisition."""
import json
import tempfile
import unittest
from pathlib import Path
from binance_native_corpus import ROW,file_pin,canonical,pin
from binance_cost_receipts import reconcile

class CostReceipt(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        self.rows=[dict(sequence=1,event_ms=1000,bid='100',ask='101',bid_qty='3',ask_qty='3'),
                   dict(sequence=2,event_ms=3000,bid='110',ask='111',bid_qty='3',ask_qty='3')]
        self.funding=[dict(symbol='XAUUSDT',fundingTime=2000,markPrice='105',fundingRate='0.001')]
        self.write()
    def write(self):
        stream=self.root/'quotes.tbq';side=self.root/'quotes.evidence.jsonl'
        stream.write_bytes(b'TBQSEQ01'+b''.join(ROW.pack(x['sequence'],x['event_ms'],float(x['bid']),float(x['ask'])) for x in self.rows))
        side.write_bytes(b''.join(canonical(x)+b'\n' for x in self.rows))
        r=dict(status='DIAGNOSTIC_STREAM_PASS_PROVENANCE_HOLD',blockers=[],
               corpus=dict(provider='binance',symbol='XAUUSDT',stream=dict(count=len(self.rows),stream_sha256=file_pin(stream)),
                           quote_evidence_sha256=file_pin(side)))
        report=self.root/'report.json';report.write_bytes(canonical(r));self.rp=file_pin(report)
        self.p=dict(symbol='XAUUSDT',report_sha256=self.rp,funding_sha256=pin(self.funding),
                    funding_coverage_reviewed=True,fee_schedule_reviewed=True,funding_start_ms=500,
                    funding_end_ms=4000,expected_funding_ms=[2000],entry_fee='0.001',exit_fee='0.001')
        self.c=dict(quantity='2',side='LONG',entry_ms=1000,deadline_ms=3000,entry_sequence=1,
                    cost_policy_sha256=pin(self.p),stream_sha256=file_pin(stream),manifest_sha256='1'*64,
                    segment_sha256='2'*64,replay_config_sha256='3'*64)
    def receipt(self):
        return dict(candidate_sha256=pin(self.c),complete=True,evidence_complete=True,
                    entry_sequence=1,manifest_sha256=self.c['manifest_sha256'],
                    segment_sha256=self.c['segment_sha256'],replay_config_sha256=self.c['replay_config_sha256'],
                    result=[dict(status=1,close_ms=3000,net_bps=1)]*4)
    def run_cost(self):
        return reconcile(self.root,self.rp,self.c,self.receipt(),self.p,self.funding)
    def test_cost(self):
        r=self.run_cost();self.assertEqual(len(r['result']),4)
        self.assertEqual(r['result'][0]['net_usdt'],'17.368')
        self.assertFalse(r['execution_qualified'])
    def test_size(self):
        self.rows[1]['bid_qty']='1';self.write()
        with self.assertRaises(ValueError):self.run_cost()
    def test_ambiguous_exit(self):
        self.rows.append(dict(self.rows[-1],sequence=3));self.write()
        with self.assertRaises(ValueError):self.run_cost()
    def test_missing_funding(self):
        self.funding=[];self.write()
        with self.assertRaises(ValueError):self.run_cost()
    def test_bad_evidence(self):
        with (self.root/'quotes.evidence.jsonl').open('ab') as f:f.write(b'corrupt')
        with self.assertRaises(ValueError):self.run_cost()

if __name__=='__main__':unittest.main()
