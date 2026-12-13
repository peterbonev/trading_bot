"""Synthetic only: native receipt -> existing four-arm labels, no fitting."""
import json
from pathlib import Path
import tempfile
import unittest
from native_receipt_assembly import HEADER, ARM, QUOTE, assemble, sha, pin
from native_four_arm_labels import build, ARMS


class ReceiptAssembly(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.t=120*60000
        self.segment=b'TBQSEQ01'+b''.join(QUOTE.pack(i,self.t+dt,100,100.002)
            for i,dt in enumerate((1,30000,60000,90000),1))
        self.cost=self.write('cost.json',{'round_trip_bps':2})
        self.objective=self.write('objective.json',{'schema':'TBFOURARMOBJECTIVE01',
            'arms':list(ARMS),'target':'native_net_bps_by_arm'})
        self.config=self.write('config.json',{'cost_sha256':sha(self.cost.read_bytes()),
            'objective_sha256':sha(self.objective.read_bytes())})
        self.m=dict(schema='TBMULTICORPUS01',status='STRUCTURAL_PASS',provider='dukascopy',
            lineage='dukascopy',symbol='EURUSD',source_id=1,instrument_id=2,basis='midpoint',
            stream_sha256='1'*64,calendar_sha256='2'*64,calendar_id=3,count=1000,start=1,end=500)
        self.manifest=self.write('manifest.json',self.m)
        self.c=dict(manifest_sha256=pin(self.m),entry_sequence=101,entry_ms=self.t+30000,
            deadline_ms=self.t+90000,deadline=122,origin=120,dependency=60,
            packet_sha256='3'*64,replay_config_sha256=sha(self.config.read_bytes()),
            segment_sha256=sha(self.segment))
        self.roster=self.write('roster.json',[self.c])
        self.s=dict(schema='TBQSEQ01',execution_qualified=False,provider='dukascopy',
            source='dukascopy',symbol='EURUSD',parent_sha256=self.m['stream_sha256'],
            parent_count=1000,calendar_id=3,calendar_sha256=self.m['calendar_sha256'],
            stream_sha256=sha(self.segment),parent_first_sequence=100,parent_last_sequence=103,
            parent_entry_sequence=101,entry_ms=self.c['entry_ms'],entry_bid=100,
            entry_ask=100.002,max_gap_ms=30000,plan=dict(start=120,end=122,entry_sequence=2,
                expected_rows=4,source_id=1,instrument_id=2,basis=2))
        self.write('segment.json',self.s)
        (self.root/'segment.bin').write_bytes(self.segment)
        self.raw=HEADER.pack(b'TBMBREC1',*[bytes.fromhex(x) for x in
            (pin(self.c),pin(self.m),self.c['replay_config_sha256'],self.c['segment_sha256'])],
            101,2,1,2,self.c['entry_ms'],self.c['deadline_ms'])+b''.join(
                ARM.pack(1,2,self.t+60000,v) for v in (-2.,1.,3.,5.))
        (self.root/'native.bin').write_bytes(self.raw)
        self.row=dict(candidate_sha256=pin(self.c),segment_receipt='segment.json',
                      segment='segment.bin',native_receipt='native.bin')
        self.index=self.write('index.json',[self.row])
        self.out=self.root/'results.json'

    def write(self,name,data):
        p=self.root/name;p.write_text(json.dumps(data));return p

    def run_assembly(self):
        return assemble(self.manifest,self.roster,self.config,self.index,self.out)

    def rejected(self):
        with self.assertRaises(ValueError):self.run_assembly()
        self.assertFalse(self.out.exists())

    def test_label_adapter(self):
        rows=self.run_assembly()
        self.assertEqual(rows[0]['native_receipt_sha256'],sha(self.raw))
        ratio=self.write('ratio.json',dict(schema='TBRATIOOFFLINE01',status='RATIO_FORMULA_AND_ROUTE_PASS',
            **{k:self.m[k] for k in ('provider','symbol','stream_sha256','calendar_sha256','start','end')},
            splits=[dict(name='train',features_sha256='4'*64,rows=[
                dict(decision=120,feature_start=60,label_end=122,packet_sha256='3'*64)])]))
        labels=build(ratio,'train',self.manifest,self.roster,self.out,self.config,
                     self.cost,self.objective,self.root/'labels.json')
        self.assertEqual(labels['rows'][0]['target'],dict(zip(ARMS,(-2.,1.,3.,5.))))
        self.assertEqual(labels['rows'][0]['replay_receipt_sha256'],sha(self.out.read_bytes()))

    def test_wrong_parent_anchor(self):
        self.s['parent_first_sequence']=99
        self.write('segment.json',self.s);self.rejected()

    def test_corrupted_segment(self):
        (self.root/'segment.bin').write_bytes(self.segment+b'x');self.rejected()

    def test_wrong_native_pin(self):
        raw=bytearray(self.raw);raw[8]^=1
        (self.root/'native.bin').write_bytes(raw);self.rejected()

    def test_nonfinite_settlement(self):
        raw=self.raw[:-8]+ARM.pack(1,2,self.t+60000,float('nan'))[-8:]
        (self.root/'native.bin').write_bytes(raw);self.rejected()

    def test_missing_receipt(self):
        self.write('index.json',[]);self.rejected()

    def test_duplicate_receipt(self):
        self.write('index.json',[self.row,self.row]);self.rejected()

    def test_wrong_config(self):
        self.config.write_text('{}');self.rejected()

    def test_path_escape(self):
        self.row['native_receipt']='../native.bin'
        self.write('index.json',[self.row]);self.rejected()


if __name__=='__main__':unittest.main()
