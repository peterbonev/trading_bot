import copy,tempfile,unittest
from pathlib import Path
from combined_execution_journal import create,proposed
from external_execution_head import HeadStore,Session
from scoped_execution_journal import scope_pin
from demo_position_reconciliation import pin
from native_receipt_v2 import HEADER,ARM,QUOTE
from native_receipt_execution_review import compare,sha

S=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic',account_alias='A',journal_id='receipt-review')
H='1'*64
class Tests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.p=Path(td.name);self.j=self.p/'journal';self.h=self.p/'head'
        old=create(self.j,S)
        with HeadStore(self.h,old[0],initialize=old):pass
        self.s=Session(self.j,self.h,S);self.addCleanup(self.s.close);self.t=120*60000
        self.rows=[];self.ev=[]
        self.order(1,'LONG','OPEN','100.1',self.t+30000)
        self.order(2,'SHORT','CLOSE','100.9',self.t+60000)
        self.s.close();self.s=Session(self.j,self.h,S);self.addCleanup(self.s.close)
        self.mapping=dict(schema='CTRADER_EXECUTION_CAPTURE01',profile='ctrader',scope_sha256=scope_pin(S),native_account={'ctidTraderAccountId':'123'},capture_epoch='epoch',snapshot_evidence_sha256=H,complete_reviewed=True,watermark=70,rows=self.rows,heads=list(self.s.store.committed))
        self.segment=b'TBQSEQ01'+b''.join(QUOTE.pack(i,self.t+dt,b,a) for i,(dt,b,a) in enumerate([(1,99.,100.),(30000,99.,100.),(60000,101.,102.),(60000,102.,103.),(90000,101.,102.)],1))
        self.config=b'{"cost":"synthetic"}';self.exe=b'synthetic binary identity, not actual executable'
        self.corpus=dict(schema='TBMULTICORPUS01',status='STRUCTURAL_PASS',provider='synthetic',lineage='synthetic',symbol='EURUSD',source_id=1,instrument_id=2,basis='midpoint',stream_sha256=H,calendar_sha256=H,calendar_id=3,count=1000,start=1,end=500)
        self.candidate=dict(manifest_sha256=pin(self.corpus),entry_sequence=101,entry_ms=self.t+30000,deadline_ms=self.t+90000,origin=120,replay_config_sha256=sha(self.config),segment_sha256=sha(self.segment))
        self.segment_review=dict(schema='TBQSEQ01',execution_qualified=False,provider='synthetic',source='synthetic',symbol='EURUSD',parent_sha256=H,parent_count=1000,calendar_id=3,calendar_sha256=H,stream_sha256=sha(self.segment),parent_first_sequence=100,parent_last_sequence=104,parent_entry_sequence=101,entry_ms=self.candidate['entry_ms'],entry_bid=99.,entry_ask=100.,max_gap_ms=30000,plan=dict(start=120,end=122,entry_sequence=2,expected_rows=5,source_id=1,instrument_id=2,basis=2))
        self.arms=[(1,2,self.t+60000,3,102,0,101.,.02,98.),(1,2,self.t+60000,4,103,0,102.,.02,198.),(1,2,self.t+90000,5,104,1,101.,.03,97.),(1,2,self.t+60000,3,102,0,101.,.02,98.)]
        self.repack();self.refresh()
    def order(self,oid,side,kind,px,ms):
        for k,event in enumerate([dict(kind='INTENT',symbol='EURUSD',side=side,quantity='2'),dict(kind='ACK_ACCEPT'),dict(kind='FILL',fill_id=oid,quantity='2',price=px)]):
            e=dict(event,seq=len(self.rows)+1,order_id=oid);a=[dict(fill_id=oid,position_id=5,kind=kind,quantity='2')] if k==2 else []
            z=dict(origin='LOCAL' if k==0 else 'BROKER',ordinal=e['seq']*10,evidence_sha256=H,native_order=None if k==0 else str(oid),native_fill=str(oid) if k==2 else None)
            if k==2:
                ev=dict(schema='TBFILLIDENTITYREVIEW01',scope_sha256=scope_pin(S),account_pin=pin({'ctidTraderAccountId':'123'}),capture_epoch='epoch',position_id=5,event_sequence=e['seq'],event_sha256=pin(e),allocations_sha256=pin(a),capture_ordinal=z['ordinal'],native_order=z['native_order'],native_fill=z['native_fill'],executed_ms=ms)
                self.ev.append(ev);z['evidence_sha256']=pin(ev)
            self.s.append(e,a,proposed(scope_pin(S),self.s.store.committed,e,a)[0]);self.rows.append(dict(event=e,allocations=a,source=z))
    def repack(self):
        c=self.candidate;m=self.corpus
        self.raw=HEADER.pack(b'TBMBREC2',*[bytes.fromhex(x) for x in (pin(c),pin(m),c['replay_config_sha256'],c['segment_sha256'])],101,2,1,2,c['entry_ms'],c['deadline_ms'])+b''.join(ARM.pack(*x) for x in self.arms)
    def refresh(self):
        self.review=dict(schema='TBREPLAYEXECREVIEW01',mapping_sha256=pin(self.mapping),corpus_sha256=pin(self.corpus),candidate_sha256=pin(self.candidate),segment_review_sha256=pin(self.segment_review),config_sha256=sha(self.config),executable_sha256=sha(self.exe),segment_sha256=sha(self.segment),receipt_sha256=sha(self.raw),entry_evidence_sha256=pin(self.ev[0]),exit_evidence_sha256=pin(self.ev[1]),position_id=5,entry_event_sequence=3,exit_event_sequence=6,execution_heads=list(self.s.store.committed),source_identity_reviewed=True)
    def run_review(self,trusted=None):
        return compare(self.s,S,self.mapping,self.corpus,self.candidate,self.segment_review,self.config,self.exe,self.segment,self.raw,*self.ev,self.review,trusted or pin(self.review))
    def test_exact_closed_journal_and_separate_ordinals(self):
        before=self.j.read_bytes(),self.h.read_bytes();r=self.run_review();self.assertEqual(r['actual']['gross_per_unit'],'4/5')
        self.assertEqual(r['actual']['entry_capture_ordinal'],30);self.assertEqual(r['replay']['entry_sequence'],101)
        self.assertEqual([x['exit_sequence'] for x in r['replay']['result']],[102,103,104,102])
        self.assertFalse(r['actual']['net_qualified']);self.assertFalse(r['training_qualified']);self.assertEqual(before,(self.j.read_bytes(),self.h.read_bytes()))
    def test_independent_pin(self):
        with self.assertRaises(ValueError):self.run_review('0'*64)
    def test_wrong_executable(self):
        self.exe+=b'x'
        with self.assertRaises(ValueError):self.run_review()
    def test_wrong_actual_fill_evidence_repin(self):
        self.ev[0]['executed_ms']+=1;self.refresh()
        with self.assertRaises(ValueError):self.run_review()
    def test_wrong_mapping_repin(self):
        self.mapping['rows'][2]['event']['price']='100.2';self.refresh()
        with self.assertRaises(ValueError):self.run_review()
    def test_repin_wrong_receipt_ordinal(self):
        a=list(self.arms[1]);a[3]=3;a[4]=102;self.arms[1]=tuple(a);self.repack();self.refresh()
        with self.assertRaises(ValueError):self.run_review()
    def test_repin_wrong_segment_parent(self):
        self.segment_review['parent_first_sequence']=99;self.refresh()
        with self.assertRaises(ValueError):self.run_review()
    def test_repin_gap(self):
        self.segment_review['max_gap_ms']=29999;self.refresh()
        with self.assertRaises(ValueError):self.run_review()
    def test_wrong_position_or_unreviewed_identity(self):
        for k,v in [('position_id',6),('source_identity_reviewed',False),('exit_event_sequence',5)]:
            r=self.review.copy();self.review[k]=v
            with self.subTest(k=k),self.assertRaises(ValueError):self.run_review()
            self.review=r
    def test_stale_execution_head(self):
        e=dict(seq=7,order_id=3,kind='INTENT',symbol='EURUSD',side='LONG',quantity='1');self.s.append(e,[],proposed(scope_pin(S),self.s.store.committed,e,[])[0])
        with self.assertRaises(ValueError):self.run_review()
if __name__=='__main__':unittest.main()
