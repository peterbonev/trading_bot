"""Synthetic qualification using actual execution, protection and active pointer files."""
import copy,errno,os,tempfile,unittest,traceback
from pathlib import Path
from unittest.mock import patch
from combined_execution_journal import create as execution_create,proposed
from external_execution_head import HeadStore,Session
from scoped_execution_journal import scope_pin
from demo_position_reconciliation import pin
from broker_execution_watermark import verify
from durable_protection_journal import Journal,binding,create,proposal
from protection_checkpoint_migration import plan
from active_protection_generation import Active,descriptor
from protection_generation_bootstrap import ensure_transition,ensure_successor,planned_successor
from review_evidence_store import Store
from retained_protection_generation import open_active

S=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic',account_alias='A',journal_id='generation-fault')
H='1'*64


def rows(oid,seq,ordinal,pid):
    out=[]
    for k,event in enumerate([dict(kind='INTENT',symbol='EURUSD',side='LONG',quantity='2'),dict(kind='ACK_ACCEPT'),dict(kind='FILL',fill_id=oid,quantity='2',price='10')]):
        e=dict(event,seq=seq+k,order_id=oid);a=[dict(fill_id=oid,position_id=pid,kind='OPEN',quantity='2')] if k==2 else []
        out.append(dict(event=e,allocations=a,source=dict(origin='LOCAL' if k==0 else 'BROKER',ordinal=ordinal+k,evidence_sha256=H,native_order=None if k==0 else str(oid),native_fill=str(oid) if k==2 else None)))
    return out


def append(s,row):
    e,a=row['event'],row['allocations'];return s.append(e,a,proposed(scope_pin(S),s.store.committed,e,a)[0])


def manifest(s,records,watermark):
    return dict(schema='CTRADER_EXECUTION_CAPTURE01',profile='ctrader',scope_sha256=scope_pin(S),native_account={'ctidTraderAccountId':'123'},capture_epoch='epoch',snapshot_evidence_sha256=H,complete_reviewed=True,watermark=watermark,rows=copy.deepcopy(records),heads=list(s.store.committed))


def scenario(case,root,fault=None,damage=None):
    root=Path(root);jp,hp,ap=[root/x for x in ('execution','execution.head','active')];op=(root/'old',root/'old.head');np=(root/'new',root/'new.head');tp=root/'transition'
    records=rows(1,1,1,5)+rows(2,4,7,8);evidence_root=root/'evidence';evidence_root.mkdir()
    def session():return Session(jp,hp,S)
    def attempt(phase,fn):
        if fault is None or fault[0]!=phase:fn();return
        _,n,after,code=fault;real=os.fsync;calls=0
        def interrupt():
            if code is None:os._exit(23)
            raise OSError(code,'injected combined publication fault')
        def sync(fd):
            nonlocal calls;calls+=1
            if calls==n and not after:interrupt()
            real(fd)
            if calls==n and after:interrupt()
        if code is not None:
            with case.assertRaises(OSError),patch('os.fsync',side_effect=sync):fn()
        else:
            # Fork the writer with inherited locks; parent discards mutable
            # writer handles on leaving the phase, then opens fresh journals.
            pid=os.fork()
            if pid==0:
                try:
                    with patch('os.fsync',side_effect=sync):fn()
                except BaseException:traceback.print_exc();os._exit(24)
                os._exit(25)
            _,status=os.waitpid(pid,0)
            case.assertTrue(os.WIFEXITED(status));case.assertEqual(os.WEXITSTATUS(status),23)
    initial=execution_create(jp,S)
    with HeadStore(hp,initial[0],initialize=initial):pass
    with session() as s:
        for row in records[:3]:append(s,row)
        om=manifest(s,records[:3],4);ow=verify(s,S,om,pin(om));roster=[dict(position_id=5,sl='9',tp='12')]
        create(*op,binding(s,ow,pin(ow),roster,pin(roster)))
        with Journal(*op,s,ow,pin(ow),roster,pin(roster)) as j:
            d=descriptor(j,1)
            with Store(evidence_root) as es:
                es.retain(d,pin(d),d['schema'])
                with open_active(es,ap,pin(d),initialize=True,journal=j):pass
            req=dict(seq=1,position_id=5,amend_id=1,kind='REQUEST',revision=0,sl='9.5',tp='13',watermark=5,evidence_sha256=H)
            conf=dict(req,seq=2,kind='CONFIRMED',watermark=6)
            j.append(req,proposal(j.store.committed,req)[0]);old_heads=proposal(j.store.committed,conf)[0]
            attempt('protection',lambda:j.append(conf,old_heads))
    with session() as s:
        with Journal(*op,s,ow,pin(ow),roster,pin(roster)) as j:
            if j.status()['sequence']==1:j.append(conf,old_heads)
            case.assertEqual(j.status()['positions'][5],('9.5','13',1));case.assertEqual(j.status()['heads'],list(old_heads))
            with Active(ap,d,pin(d)) as a:case.assertEqual(a.reconcile(j,list(old_heads))['status'],'MATCH_DIAGNOSTIC_ONLY')
        for row in records[3:5]:append(s,row)
        attempt('execution',lambda:append(s,records[5]))
    with session() as s:
        if s.status()['sequence']==5:append(s,records[5])
        case.assertEqual(s.status()['sequence'],6);case.assertEqual(set(s.status()['positions']),{5,8})
        nm=manifest(s,records,10);nw=verify(s,S,nm,pin(nm));nr=[dict(position_id=5,sl='9.5',tp='13'),dict(position_id=8,sl='8',tp='14')]
        with case.assertRaises(ValueError):Journal(*op,s,ow,pin(ow),roster,pin(roster))
        review=dict(schema='TBPROTECTIONMIGRATIONREVIEW01',old_mapping=pin(om),new_mapping=pin(nm),old_roster=pin(roster),new_roster=pin(nr),old_protection_heads=list(old_heads),old_migration=None,interval_evidence_sha256=H,interval_reviewed=True)
        m=plan(s,S,om,nm,roster,nr,op,review,pin(review));base=binding(s,nw,pin(nw),nr,pin(nr));n=planned_successor(base,nr,m,pin(m),d)
        with Store(evidence_root) as es:
            for obj in (review,m,n):es.retain(obj,pin(obj),obj['schema'])
        def bootstrap(s):return ensure_successor(*np,ap,s,nw,pin(nw),nr,pin(nr),m,pin(m),d,pin(d),n,pin(n))
        attempt('transition',lambda:ensure_transition(tp,m,pin(m)));ensure_transition(tp,m,pin(m))
        attempt('bootstrap',lambda:bootstrap(s));bootstrap(s)
        if damage=='torn':
            raw=tp.read_bytes();tp.write_bytes(raw[:-1])
            with case.assertRaises(ValueError):ensure_transition(tp,m,pin(m))
            case.assertEqual(tp.read_bytes(),raw[:-1]);tp.write_bytes(raw)
            raw=np[0].read_bytes();np[0].write_bytes(raw[:-1])
            with case.assertRaises(ValueError):bootstrap(s)
            case.assertEqual(np[0].read_bytes(),raw[:-1]);np[0].write_bytes(raw);np[0].unlink()
            with case.assertRaises(ValueError):bootstrap(s)
            case.assertFalse(np[0].exists());return
        with Journal(*np,s,nw,pin(nw),nr,pin(nr),migration=m,trusted_migration=pin(m)) as j:
            case.assertEqual(descriptor(j,2,d,m),n)
            with Store(evidence_root) as es,open_active(es,ap,pin(d),trusted_successor=pin(n)) as a:attempt('active',lambda:a.activate(j))
    with session() as s,Journal(*np,s,nw,pin(nw),nr,pin(nr),migration=m,trusted_migration=pin(m)) as j,Store(evidence_root) as es,open_active(es,ap,pin(d),trusted_successor=pin(n)) as a:
        a.activate(j);case.assertEqual(a.reconcile(j,n['initial_heads'])['status'],'MATCH_DIAGNOSTIC_ONLY')
        case.assertEqual(j.status()['positions'],{5:('9.5','13',1),8:('8','14',0)});case.assertEqual(j.ledger.used,{1})
    with Store(evidence_root) as es:
        if damage=='retained_missing':
            (evidence_root/(pin(review)+'.json')).unlink();before=ap.read_bytes()
            with case.assertRaises(FileNotFoundError):open_active(es,ap,pin(n))
            case.assertEqual(before,ap.read_bytes());es.retain(review,pin(review),review['schema'])
        with open_active(es,ap,pin(n)) as a:case.assertEqual(a.status()['active'],pin(n))
        with case.assertRaises(ValueError):open_active(es,ap,pin(d))
    with session() as s:
        if damage=='active_missing':np[1].unlink()
        with case.assertRaises(ValueError):bootstrap(s)
        if damage=='active_missing':case.assertFalse(np[1].exists())


class Tests(unittest.TestCase):
    def test_success(self):
        with tempfile.TemporaryDirectory() as td:scenario(self,td)
    def test_combined_sync_errors(self):
        for phase,count in [('protection',5),('execution',5),('transition',2),('bootstrap',5),('active',4)]:
            for n in range(1,count+1):
                for after in (False,True):
                    for code in (errno.EIO,errno.ENOSPC):
                        with self.subTest(phase=phase,n=n,after=after,code=code),tempfile.TemporaryDirectory() as td:scenario(self,td,(phase,n,after,code))
    def test_combined_process_death(self):
        for phase,count in [('protection',5),('execution',5),('transition',2),('bootstrap',5),('active',4)]:
            for n in range(1,count+1):
                for after in (False,True):
                    with self.subTest(phase=phase,n=n,after=after),tempfile.TemporaryDirectory() as td:scenario(self,td,(phase,n,after,None))
    def test_missing_retained_review_refused(self):
        with tempfile.TemporaryDirectory() as td:scenario(self,td,damage='retained_missing')
    def test_torn_or_missing_artifacts_not_repaired(self):
        with tempfile.TemporaryDirectory() as td:scenario(self,td,damage='torn')
    def test_missing_active_head_not_recreated(self):
        with tempfile.TemporaryDirectory() as td:scenario(self,td,damage='active_missing')
if __name__=='__main__':unittest.main()
