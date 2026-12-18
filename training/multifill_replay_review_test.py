"""Synthetic journal + native V2 receipt review; optional real C exporter test."""
import argparse, copy, subprocess, tempfile, unittest
from pathlib import Path
from combined_execution_journal import create,proposed
from external_execution_head import HeadStore,Session
from scoped_execution_journal import scope_pin
from review_evidence_store import pin
from native_receipt_v2 import HEADER,ARM,QUOTE
from multifill_replay_review import compare,sha

S=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic',account_alias='A',journal_id='multifill-replay')
H='1'*64
T=38400*60000


class Fixture:
    def __init__(self,root,partial=False):
        self.root=Path(root);self.j=self.root/'journal';self.h=self.root/'head';heads=create(self.j,S)
        with HeadStore(self.h,heads[0],initialize=heads):pass
        self.records=[];self.evidence=[];acct={'ctidTraderAccountId':'123'};scope=scope_pin(S)
        data=[('OPEN','LONG','2','100'),('CLOSE','SHORT','1','110'),('OPEN','LONG','3','120'),('CLOSE','SHORT','2','130'),('CLOSE','SHORT','2','90')]
        with Session(self.j,self.h,S) as s:
            for oid,(kind,side,qty,px) in enumerate(data[:4] if partial else data,1):
                for e in [dict(kind='INTENT',symbol='EURUSD',side=side,quantity=qty),dict(kind='ACK_ACCEPT'),dict(kind='FILL',fill_id=oid,quantity=qty,price=px)]:
                    e.update(seq=len(self.records)+1,order_id=oid);k=e['kind'];a=[]
                    z=dict(origin='LOCAL' if k=='INTENT' else 'BROKER',ordinal=e['seq']*10,evidence_sha256=H,native_order=None if k=='INTENT' else str(oid),native_fill=str(oid) if k=='FILL' else None)
                    if k=='FILL':
                        a=[dict(position_id=5,fill_id=oid,kind=kind,quantity=qty)]
                        ev=dict(schema='TBFILLIDENTITYREVIEW02',scope_sha256=scope,account_pin=pin(acct),capture_epoch='epoch',event_sequence=e['seq'],event_sha256=pin(e),allocations_sha256=pin(a),capture_ordinal=z['ordinal'],native_order=z['native_order'],native_fill=z['native_fill'],executed_ms=T+oid*100)
                        self.evidence.append(ev);z['evidence_sha256']=pin(ev)
                    s.append(e,a,proposed(scope,s.store.committed,e,a)[0]);self.records.append(dict(event=e,allocations=a,source=z))
            self.mapping=dict(schema='CTRADER_EXECUTION_CAPTURE01',profile='ctrader',scope_sha256=scope,native_account=acct,capture_epoch='epoch',snapshot_evidence_sha256=H,complete_reviewed=True,watermark=len(self.records)*10,rows=self.records,heads=list(s.store.committed))
            self.attr=dict(schema='TBREPLAYEXECREVIEW02',mapping_sha256=pin(self.mapping),evidence_sha256=pin(self.evidence),position_id=5,execution_heads=list(s.store.committed))
        quotes=[(1,T+50,99.999,100.001),(2,T+100,99.998,100.),(3,T+100,99.999,100.001),(4,T+60000,101.,101.002),(5,T+60000,101.01,101.012)]+[(4+k,T+k*60000,100.,100.002) for k in range(2,15)]
        self.segment=b'TBQSEQ01'+b''.join(QUOTE.pack(*q) for q in quotes)
        self.config=b'{"fixture":"native-v2-long","round_trip_bps":2,"adverse_exit_bps":3,"amendment_bps":1}'
        self.exe=b'synthetic identity only'
        self.corpus=dict(schema='TBMULTICORPUS01',status='STRUCTURAL_PASS',provider='synthetic',lineage='synthetic',symbol='EURUSD',source_id=1,instrument_id=2,basis='midpoint',stream_sha256=H,calendar_sha256=H,calendar_id=7,count=2000,start=24000,end=40000)
        self.candidate=dict(manifest_sha256=pin(self.corpus),entry_sequence=1002,entry_ms=T+100,deadline_ms=T+15*60000,origin=38400,replay_config_sha256=sha(self.config),segment_sha256=sha(self.segment))
        self.seg=dict(schema='TBQSEQ01',execution_qualified=False,provider='synthetic',source='synthetic',symbol='EURUSD',parent_sha256=H,parent_count=2000,calendar_id=7,calendar_sha256=H,stream_sha256=sha(self.segment),parent_first_sequence=1001,parent_last_sequence=1018,parent_entry_sequence=1002,entry_ms=T+100,entry_bid=99.998,entry_ask=100.,max_gap_ms=60000,plan=dict(start=38400,end=38415,entry_sequence=2,expected_rows=18,source_id=1,instrument_id=2,basis=2))
        fill=101*(1-3/10000);cost=.02;net=10000*((fill-100-cost)/100)
        self.arms=[(1,2,T+60000,4,1004,0,fill,cost,net)]*4;self.repack()
    def repack(self):
        self.raw=HEADER.pack(b'TBMBREC2',*[bytes.fromhex(x) for x in (pin(self.candidate),pin(self.corpus),sha(self.config),sha(self.segment))],1002,2,1,2,T+100,T+15*60000)+b''.join(ARM.pack(*x) for x in self.arms)
    def request(self):
        return dict(schema='TBMULTIFILLREPLAYREVIEW01',attribution_sha256=pin(self.attr),corpus_sha256=pin(self.corpus),candidate_sha256=pin(self.candidate),segment_review_sha256=pin(self.seg),config_sha256=sha(self.config),executable_sha256=sha(self.exe),segment_sha256=sha(self.segment),receipt_sha256=sha(self.raw),source_identity_reviewed=True)
    def run(self,request=None,trusted=None):
        r=self.request() if request is None else request
        with Session(self.j,self.h,S) as s:
            return compare(s,S,self.mapping,self.evidence,self.attr,self.corpus,self.candidate,self.seg,self.config,self.exe,self.segment,self.raw,r,trusted or pin(r))


class Tests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.f=Fixture(d.name)
    def test_closed_and_read_only(self):
        f=self.f;before=f.j.read_bytes(),f.h.read_bytes();x=f.run()
        self.assertTrue(x['actual_complete']);self.assertEqual(x['actual']['realized_gross'],'-10');self.assertEqual(x['replay']['result'][0]['exit_sequence'],1004)
        self.assertEqual(before,(f.j.read_bytes(),f.h.read_bytes()));self.assertFalse(x['comparable_net'])
    def test_partial(self):
        with tempfile.TemporaryDirectory() as d:
            x=Fixture(d,partial=True).run();self.assertFalse(x['actual_complete']);self.assertEqual(x['actual']['remaining_basis'],'230')
    def test_bad_review_pin(self):
        with self.assertRaises(ValueError):self.f.run(trusted='0'*64)
    def test_repin_wrong_fill(self):
        f=self.f;f.mapping['rows'][2]['event']['price']='101';f.attr['mapping_sha256']=pin(f.mapping)
        with self.assertRaises(ValueError):f.run()
    def test_repin_wrong_parent(self):
        self.f.seg['parent_first_sequence']=1000
        with self.assertRaises(ValueError):self.f.run()
    def test_repin_wrong_ordinal(self):
        f=self.f;a=list(f.arms[0]);a[4]=1005;f.arms[0]=tuple(a);f.repack()
        with self.assertRaises(ValueError):f.run()
    def test_wrong_executable_pin(self):
        r=self.f.request();self.f.exe+=b'x'
        with self.assertRaises(ValueError):self.f.run(request=r)
    def test_repin_gap(self):
        self.f.seg['max_gap_ms']=59999
        with self.assertRaises(ValueError):self.f.run()


def native(exe):
    exe=Path(exe).resolve()
    with tempfile.TemporaryDirectory() as d:
        f=Fixture(d);segment=f.root/'native-segment';receipt=f.root/'native-receipt';f.exe=exe.read_bytes()
        subprocess.run([str(exe),'--export-v2',str(segment),str(receipt),pin(f.candidate),pin(f.corpus),sha(f.config)],check=True,timeout=120)
        assert segment.read_bytes()==f.segment,'native segment differs from independent fixture'
        f.raw=receipt.read_bytes();x=f.run()
        assert x['actual_complete'] and x['actual']['realized_gross']=='-10' and all(a['exit_sequence']==1004 for a in x['replay']['result'])
        assert not x['training_qualified'] and not x['comparable_net']
        print('Native V2 byte path -> exact multifill review PASS; synthetic diagnostic only')


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--native-exe':native(sys.argv[2])
    else:unittest.main()
