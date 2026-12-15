"""Synthetic executions through the real reopened journal and cost adapter."""
import copy
from fractions import Fraction
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from combined_execution_journal import create, proposed
from external_execution_head import HeadStore, Session
from scoped_execution_journal import scope_pin
from review_evidence_store import pin
from multifill_execution_attribution import review as attribute
from execution_cost_provenance import review

S=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic',account_alias='A',journal_id='cost-integration')
H='1'*64
ACCOUNT={'ctidTraderAccountId':'123'}


def records(side='LONG',partial=False,shared=False):
    other='SHORT' if side=='LONG' else 'LONG'
    data=[('OPEN',side,'2','100'),('CLOSE',other,'1','110'),('OPEN',side,'3','120'),
          ('CLOSE',other,'2','130'),('CLOSE',other,'2','90')]
    rows=[];evs=[]
    for oid,(kind,sd,qty,px) in enumerate(data[:4] if partial else data,1):
        total='3' if oid==1 and shared else qty
        for e in [dict(kind='INTENT',symbol='EURUSD',side=sd,quantity=total),dict(kind='ACK_ACCEPT'),
                  dict(kind='FILL',fill_id=oid,quantity=total,price=px)]:
            e.update(seq=len(rows)+1,order_id=oid);k=e['kind'];a=[]
            z=dict(origin='LOCAL' if k=='INTENT' else 'BROKER',ordinal=e['seq']*10,evidence_sha256=H,
                   native_order=None if k=='INTENT' else str(oid),native_fill=str(oid) if k=='FILL' else None)
            if k=='FILL':
                a=[dict(position_id=5,fill_id=oid,kind=kind,quantity=qty)]
                if oid==1 and shared:a.append(dict(position_id=9,fill_id=oid,kind='OPEN',quantity='1'))
                ev=dict(schema='TBFILLIDENTITYREVIEW02',scope_sha256=scope_pin(S),account_pin=pin(ACCOUNT),
                        capture_epoch='epoch',event_sequence=e['seq'],event_sha256=pin(e),allocations_sha256=pin(a),
                        capture_ordinal=z['ordinal'],native_order=z['native_order'],native_fill=z['native_fill'],executed_ms=oid*100)
                evs.append(ev);z['evidence_sha256']=pin(ev)
            rows.append(dict(event=e,allocations=a,source=z))
    return rows,evs


def session(root):return Session(root/'journal',root/'head',S)


def append(s,row):
    e,a=row['event'],row['allocations'];return s.append(e,a,proposed(scope_pin(S),s.store.committed,e,a)[0])


def setup(root,rows):
    heads=create(root/'journal',S)
    with HeadStore(root/'head',heads[0],initialize=heads):pass
    with session(root) as s:
        for row in rows:append(s,row)


def inputs(s,rows,evs):
    m=dict(schema='CTRADER_EXECUTION_CAPTURE01',profile='ctrader',scope_sha256=scope_pin(S),native_account=ACCOUNT,
           capture_epoch='epoch',snapshot_evidence_sha256=H,complete_reviewed=True,watermark=len(rows)*10,rows=rows,heads=list(s.store.committed))
    r=dict(schema='TBREPLAYEXECREVIEW02',mapping_sha256=pin(m),evidence_sha256=pin(evs),position_id=5,execution_heads=list(s.store.committed))
    a=attribute(s,S,m,evs,r,pin(r))
    costs=dict(schema='TBEXECUTIONCOSTREVIEW01',attribution_sha256=pin(a),currency='USD',contract_multiplier='100',
               contract_kind='LINEAR_QUOTE',coverage='ALL_COSTS_THROUGH_LAST_FILL',
               fills=[dict(event_sequence=z['event']['seq'],native_fill=z['source']['native_fill'],
                           full_fill_quantity=z['event']['quantity'],commission='3',currency='USD') for z in rows if z['event']['kind']=='FILL'],
               funding=[dict(native_id='fund1',position_id=5,executed_ms=150,amount='0.5',currency='USD')])
    contract=dict(schema='TBLINEARCONTRACTREVIEW01',scope_sha256=scope_pin(S),symbol='EURUSD',quote_currency='USD',
                  quantity_unit='CONTRACTS',multiplier='100',kind='LINEAR_QUOTE')
    return m,r,costs,contract


def run_review(s,rows,evs):
    m,r,c,k=inputs(s,rows,evs)
    return review(s,S,m,evs,r,pin(r),c,pin(c),k,pin(k))


WORKER='''
import os,sys
from pathlib import Path
from journal_cost_integration_test import records,session,append
root,n,phase=sys.argv[1:];real=os.fsync;calls=0
with session(Path(root)) as s:
    def crash(fd):
        global calls
        calls+=1
        if calls==int(n) and phase=='before':os._exit(23)
        real(fd)
        if calls==int(n) and phase=='after':os._exit(23)
    os.fsync=crash
    append(s,records()[0][-1])
'''
RECOVER='''
import sys
from pathlib import Path
from journal_cost_integration_test import records,session,append,run_review
root=Path(sys.argv[1]);rows,evs=records()
with session(root) as s:
    if s.status()['sequence']==len(rows)-1:append(s,rows[-1])
    assert s.status()['sequence']==len(rows)
    r=run_review(s,rows,evs)
    assert r['completed_net']=='-2031/2' and r['journal_quantity_bound'] and not r['net_qualified']
    print(r['completed_net'])
'''


class Tests(unittest.TestCase):
    def case(self,side='LONG',partial=False,shared=False):
        rows,evs=records(side,partial,shared)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);setup(root,rows)
            before=(root/'journal').read_bytes(),(root/'head').read_bytes()
            with session(root) as s:
                result=run_review(s,rows,evs)
                self.assertEqual(before,((root/'journal').read_bytes(),(root/'head').read_bytes()))
                self.assertTrue(result['journal_quantity_bound']);self.assertFalse(result['net_qualified'])
                return result
    def test_long(self):self.assertEqual(self.case()['completed_net'],'-2031/2')
    def test_short(self):self.assertEqual(self.case('SHORT')['completed_net'],'1969/2')
    def test_partial(self):
        r=self.case(partial=True);self.assertIsNone(r['completed_net']);self.assertEqual(r['net_through_last_fill'],'7975/2')
    def test_shared(self):
        r=self.case(shared=True);self.assertEqual(r['allocated_commission'],'14');self.assertEqual(r['completed_net'],'-2029/2')
    def test_repin_false_quantity_and_stale_heads(self):
        rows,evs=records()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);setup(root,rows)
            with session(root) as s:
                m,r,c,k=inputs(s,rows,evs)
                bad=copy.deepcopy(c);bad['fills'][0]['full_fill_quantity']='3'
                with self.assertRaises(ValueError):review(s,S,m,evs,r,pin(r),bad,pin(bad),k,pin(k))
                e=dict(kind='INTENT',symbol='EURUSD',side='LONG',quantity='1',seq=len(rows)+1,order_id=10)
                s.append(e,[],proposed(scope_pin(S),s.store.committed,e,[])[0])
                with self.assertRaises(ValueError):review(s,S,m,evs,r,pin(r),c,pin(c),k,pin(k))
    def test_independent_execution_restart(self):
        rows,_=records()
        for n in range(1,6):
            for phase in ('before','after'):
                with self.subTest(n=n,phase=phase),tempfile.TemporaryDirectory() as td:
                    root=Path(td);setup(root,rows[:-1]);args=[str(root)]
                    death=subprocess.run([sys.executable,'-B','-c',WORKER,*args,str(n),phase],timeout=10)
                    self.assertEqual(death.returncode,23)
                    fresh=subprocess.run([sys.executable,'-B','-c',RECOVER,*args],capture_output=True,text=True,timeout=10)
                    self.assertEqual(fresh.returncode,0,fresh.stderr);self.assertEqual(fresh.stdout.strip(),'-2031/2')


if __name__=='__main__':unittest.main()
