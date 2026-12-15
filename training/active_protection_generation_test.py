import copy,errno,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from active_protection_generation import Active,descriptor,pin

H=lambda c:c*64

def fixture():
    # Journal/status doubles: real HeadStore publication, synthetic checkpoint owners.
    def make(b):
        e=dict(scope_sha256=b['scope_sha256'],sequence=b['sequence'],head=b['execution_heads'][0],allocation_head=b['execution_heads'][1],unresolved=[])
        s=dict(sequence=0,unresolved=[],watermark=b['initial_watermark'],heads=[pin(b),pin({'evidence':b})])
        return SimpleNamespace(b=b,status=lambda:s,store=SimpleNamespace(pending=None,committed=tuple(s['heads'])),session=SimpleNamespace(status=lambda:e,store=SimpleNamespace(pending=None,committed=tuple(b['execution_heads']))))
    b=dict(schema='TBPROTECTIONBIND01',scope_sha256=H('a'),account_pin=H('b'),capture_epoch='epoch',execution_heads=[H('1'),H('2')],sequence=3,initial_watermark=4)
    old=make(b);d=descriptor(old,1)
    base=dict(b,execution_heads=[H('3'),H('4')],sequence=6,initial_watermark=9)
    migration=dict(schema='TBPROTECTIONMIGRATION01',base=base,predecessor_binding_sha256=pin(b))
    new=make(dict(base,schema='TBPROTECTIONBIND02',migration_sha256=pin(migration)));n=descriptor(new,2,d,migration)
    return old,new,d,n


def init(path):
    old,new,d,n=fixture()
    with Active(path,d,pin(d),initialize=True,journal=old):pass
    return old,new,d,n


def open_pair(path,d,n):return Active(path,d,pin(d),successor=n,trusted_successor=pin(n))


class Tests(unittest.TestCase):
    def setUp(self):
        td=tempfile.TemporaryDirectory();self.addCleanup(td.cleanup);self.p=Path(td.name)/'active';self.old,self.new,self.d,self.n=init(self.p)
    def test_activation_reopen_and_later_amendment(self):
        with open_pair(self.p,self.d,self.n) as a:
            self.assertEqual(a.reconcile(self.old,self.d['initial_heads'])['status'],'MATCH_DIAGNOSTIC_ONLY')
            a.activate(self.new);a.activate(self.new)
            with self.assertRaises(ValueError):a.reconcile(self.old,self.d['initial_heads'])
        with Active(self.p,self.n,pin(self.n)) as a:
            st=self.new.status();st['heads']=[H('5'),H('6')];st['sequence']=1;self.new.store.committed=tuple(st['heads'])
            self.assertFalse(a.reconcile(self.new,st['heads'])['order_authorized'])
            with self.assertRaises(ValueError):a.reconcile(self.new,self.n['initial_heads'])
        with self.assertRaises(ValueError):Active(self.p,self.d,pin(self.d))
    def test_wrong_pins_and_lineage(self):
        with self.assertRaises(ValueError):Active(self.p,self.d,H('0'))
        for k,v in [('capture_epoch','other'),('number',3),('execution_sequence',3),('predecessor',H('0'))]:
            n=dict(self.n,**{k:v})
            with self.subTest(k=k),self.assertRaises(ValueError):open_pair(self.p,self.d,n)
    def test_unsettled_or_wrong_successor(self):
        with open_pair(self.p,self.d,self.n) as a:
            before=self.p.read_bytes()
            for k,v in [('sequence',1),('unresolved',[7]),('heads',[H('0'),H('1')])]:
                st=self.new.status();old=st[k];st[k]=v
                with self.subTest(k=k),self.assertRaises(ValueError):a.activate(self.new)
                st[k]=old
            with self.assertRaises(ValueError):a.activate(self.old)
            self.assertEqual(before,self.p.read_bytes())
    def test_pending_refuses_reconcile_and_wrong_retry(self):
        with open_pair(self.p,self.d,self.n) as a:a.store.prepare(a.old,a.new)
        with self.assertRaises(ValueError):Active(self.p,self.d,pin(self.d))
        with open_pair(self.p,self.d,self.n) as a:
            before=self.p.read_bytes();self.assertEqual(a.status()['status'],'HOLD_PENDING_GENERATION')
            with self.assertRaises(ValueError):a.reconcile(self.old,self.d['initial_heads'])
            with self.assertRaises(ValueError):a.activate(self.old)
            self.assertEqual(before,self.p.read_bytes());a.activate(self.new)
    def test_exclusive_lock(self):
        with open_pair(self.p,self.d,self.n):
            with self.assertRaises(BlockingIOError):open_pair(self.p,self.d,self.n)
    def test_sync_fault_matrix(self):
        for n in range(1,5):
            for after in (False,True):
                for code in (errno.EIO,errno.ENOSPC):
                    with self.subTest(n=n,after=after,code=code),tempfile.TemporaryDirectory() as td:
                        p=Path(td)/'active';old,new,d,s=init(p)
                        with open_pair(p,d,s) as a:
                            real=os.fsync;calls=0
                            def sync(fd):
                                nonlocal calls;calls+=1
                                if calls==n and not after:raise OSError(code,'injected')
                                real(fd)
                                if calls==n and after:raise OSError(code,'injected')
                            with patch('os.fsync',side_effect=sync),self.assertRaises(OSError):a.activate(new)
                            with self.assertRaises(ValueError):a.status()
                        with open_pair(p,d,s) as a:a.activate(new);self.assertEqual(a.status()['active'],pin(s))
                        with Active(p,s,pin(s)) as a:self.assertEqual(a.reconcile(new,s['initial_heads'])['status'],'MATCH_DIAGNOSTIC_ONLY')
    def test_process_death_matrix(self):
        code="""from active_protection_generation_test import *
p,n,after=sys.argv[1:];n=int(n);after=bool(int(after));old,new,d,s=fixture()
with open_pair(p,d,s) as a:
    real=os.fsync;calls=0
    def sync(fd):
        global calls;calls+=1
        if calls==n and not after:os._exit(23)
        real(fd)
        if calls==n and after:os._exit(23)
    with patch('os.fsync',side_effect=sync):a.activate(new)
raise AssertionError('missing death')
"""
        for n in range(1,5):
            for after in (False,True):
                with self.subTest(n=n,after=after),tempfile.TemporaryDirectory() as td:
                    p=Path(td)/'active';old,new,d,s=init(p)
                    r=subprocess.run([sys.executable,'-c',code,str(p),str(n),str(int(after))],timeout=10)
                    self.assertEqual(r.returncode,23)
                    with open_pair(p,d,s) as a:a.activate(new);self.assertEqual(a.status()['active'],pin(s))
                    with Active(p,s,pin(s)) as a:self.assertIsNone(a.status()['pending'])
    def test_four_syncs_and_mutated_caller_descriptor(self):
        d=copy.deepcopy(self.d);n=copy.deepcopy(self.n)
        with open_pair(self.p,d,n) as a:
            n['watermark']=100
            with patch('os.fsync',wraps=os.fsync) as sync:a.activate(self.new);self.assertEqual(sync.call_count,4)
            self.assertEqual(a.status()['active'],pin(self.n))
if __name__=='__main__':unittest.main()
