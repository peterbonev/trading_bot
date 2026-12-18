import copy,tempfile,unittest
from pathlib import Path
from combined_execution_journal import create,proposed
from external_execution_head import HeadStore,Session
from scoped_execution_journal import scope_pin
from review_evidence_store import pin
from multifill_execution_attribution import review

S=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic',account_alias='A',journal_id='multifill')
H='1'*64
class Tests(unittest.TestCase):
    def run_case(self,side='LONG',partial=False,shared=False):
        with tempfile.TemporaryDirectory() as td:
            j,h=Path(td)/'j',Path(td)/'h';heads=create(j,S)
            with HeadStore(h,heads[0],initialize=heads):pass
            other='SHORT' if side=='LONG' else 'LONG';records=[];evs=[]
            acct={'ctidTraderAccountId':'123'};scope=scope_pin(S)
            data=[('OPEN',side,'2','100'),('CLOSE',other,'1','110'),('OPEN',side,'3','120'),('CLOSE',other,'2','130'),('CLOSE',other,'2','90')]
            with Session(j,h,S) as s:
                for oid,(kind,sd,qty,px) in enumerate(data[:4] if partial else data,1):
                    total='3' if oid==1 and shared else qty
                    for e in [dict(kind='INTENT',symbol='EURUSD',side=sd,quantity=total),dict(kind='ACK_ACCEPT'),dict(kind='FILL',fill_id=oid,quantity=total,price=px)]:
                        e.update(seq=len(records)+1,order_id=oid);k=e['kind'];a=[]
                        z=dict(origin='LOCAL' if k=='INTENT' else 'BROKER',ordinal=e['seq']*10,evidence_sha256=H,native_order=None if k=='INTENT' else str(oid),native_fill=str(oid) if k=='FILL' else None)
                        if k=='FILL':
                            a=[dict(position_id=5,fill_id=oid,kind=kind,quantity=qty)]
                            if oid==1 and shared:a.append(dict(position_id=9,fill_id=oid,kind=kind,quantity='1'))
                            ev=dict(schema='TBFILLIDENTITYREVIEW02',scope_sha256=scope,account_pin=pin(acct),capture_epoch='epoch',event_sequence=e['seq'],event_sha256=pin(e),allocations_sha256=pin(a),capture_ordinal=z['ordinal'],native_order=z['native_order'],native_fill=z['native_fill'],executed_ms=oid*100)
                            evs.append(ev);z['evidence_sha256']=pin(ev)
                        s.append(e,a,proposed(scope,s.store.committed,e,a)[0]);records.append(dict(event=e,allocations=a,source=z))
            with Session(j,h,S) as s:
                m=dict(schema='CTRADER_EXECUTION_CAPTURE01',profile='ctrader',scope_sha256=scope,native_account=acct,capture_epoch='epoch',snapshot_evidence_sha256=H,complete_reviewed=True,watermark=len(records)*10,rows=records,heads=list(s.store.committed))
                r=dict(schema='TBREPLAYEXECREVIEW02',mapping_sha256=pin(m),evidence_sha256=pin(evs),position_id=5,execution_heads=list(s.store.committed));before=j.read_bytes(),h.read_bytes()
                x=review(s,S,m,evs,r,pin(r));self.assertEqual(before,(j.read_bytes(),h.read_bytes()))
                bad=copy.deepcopy(m);bad['rows'][2]['event']['price']='101';br=dict(r,mapping_sha256=pin(bad))
                with self.assertRaises(ValueError):review(s,S,bad,evs,br,pin(br))
                with self.assertRaises(ValueError):review(s,S,m,evs,r,'0'*64)
                e=dict(kind='INTENT',symbol='EURUSD',side=side,quantity='1',seq=len(records)+1,order_id=10)
                s.append(e,[],proposed(scope,s.store.committed,e,[])[0])
                with self.assertRaises(ValueError):review(s,S,m,evs,r,pin(r))
                return x
    def test_closed_long(self):self.assertEqual(self.run_case()['realized_gross'],'-10')
    def test_closed_short(self):self.assertEqual(self.run_case('SHORT')['realized_gross'],'10')
    def test_partial(self):
        x=self.run_case(partial=True);self.assertEqual(x['remaining_basis'],'230');self.assertEqual(x['realized_gross'],'40')
    def test_shared_fill(self):self.assertEqual(self.run_case(shared=True)['realized_gross'],'-10')
if __name__=='__main__':unittest.main()
