"""Real pointer and retention stores; synthetic journal/checkpoint owners."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from active_protection_generation import Active, descriptor, pin
from active_generation_authority import activate, bootstrap, open_verified, roster_for
from retained_artifact_roster import Authority, Store
from review_evidence_store import Store as Reviews

H = lambda c: c*64


def fixture():
    def make(b):
        e = dict(scope_sha256=b['scope_sha256'], sequence=b['sequence'],
                 head=b['execution_heads'][0], allocation_head=b['execution_heads'][1], unresolved=[])
        s = dict(sequence=0, unresolved=[], watermark=b['initial_watermark'],
                 heads=[pin(b), pin({'evidence':b})])
        return SimpleNamespace(b=b, status=lambda:s, store=SimpleNamespace(pending=None,committed=tuple(s['heads'])),
             session=SimpleNamespace(status=lambda:e,store=SimpleNamespace(pending=None,committed=tuple(b['execution_heads']))))
    b = dict(schema='TBPROTECTIONBIND01',scope_sha256=H('a'),account_pin=H('b'),capture_epoch='epoch',
             execution_heads=[H('1'),H('2')],sequence=3,initial_watermark=4)
    old = make(b); d = descriptor(old,1)
    base = dict(b,execution_heads=[H('3'),H('4')],sequence=6,initial_watermark=9,mapping_sha256=H('c'),roster_sha256=H('d'))
    review = dict(schema='TBPROTECTIONMIGRATIONREVIEW01',old_protection_heads=d['initial_heads'],new_mapping=H('c'),new_roster=H('d'))
    migration = dict(schema='TBPROTECTIONMIGRATION01',base=base,predecessor_binding_sha256=pin(b),
                     predecessor_heads=d['initial_heads'],review_sha256=pin(review))
    new = make(dict(base,schema='TBPROTECTIONBIND02',migration_sha256=pin(migration)))
    return old,new,d,descriptor(new,2,d,migration),migration,review


def setup(root):
    old,new,d,n,m,r = fixture()
    for name in ('json','evidence','authority'): (root/name).mkdir()
    with Reviews(root/'json') as s, Store(root/'evidence') as e, Authority(root/'authority') as a:
        for item in (d,n,m,r): s.retain(item,pin(item),item['schema'])
        for item in (d,n):
            roster,rp,objects=roster_for(s,pin(item)); e.retain(roster,rp,objects)
        with Active(root/'active',d,pin(d),initialize=True,journal=old): pass
        return bootstrap(s,e,a,root/'active',pin(d),roster_for(s,pin(d))[1],old)


def advance(root,floor):
    old,new,d,n,_,_=fixture()
    with Reviews(root/'json') as s, Store(root/'evidence') as e, Authority(root/'authority') as a:
        return activate(s,e,a,root/'active',pin(d),pin(n),roster_for(s,pin(d))[1],roster_for(s,pin(n))[1],floor,new)


def verify(root,floor,successor=True):
    old,new,d,n,_,_=fixture(); journal,desc=(new,n) if successor else (old,d)
    with Reviews(root/'json') as s, Store(root/'evidence') as e, Authority(root/'authority') as a:
        with open_verified(s,e,a,root/'active',pin(desc),roster_for(s,pin(desc))[1],floor) as (active,anchor):
            result=active.reconcile(journal,desc['initial_heads'])
            assert result['generation_sha256']==pin(desc) and result['order_authorized'] is False
            return anchor


WORKER = '''
import os,sys
from pathlib import Path
from active_generation_authority_test import advance
root,seq,pin,ordinal,phase=sys.argv[1:]; real=os.fsync;n=0
def crash(fd):
    global n
    n+=1
    if n==int(ordinal) and phase=='before': os._exit(23)
    real(fd)
    if n==int(ordinal) and phase=='after': os._exit(23)
os.fsync=crash
advance(Path(root),(int(seq),pin))
'''
RECOVER = '''
import sys
from pathlib import Path
from active_generation_authority_test import advance,verify
root,seq,pin=sys.argv[1:]; root=Path(root); floor=(int(seq),pin)
anchor=advance(root,floor)
assert verify(root,anchor)==anchor
print(anchor[0])
'''


class Tests(unittest.TestCase):
    def test_activation_and_pointer_rollback(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);floor=setup(root);before=(root/'active').read_bytes()
            self.assertEqual(verify(root,floor,False),floor)
            nxt=advance(root,floor);self.assertEqual(nxt[0],2);self.assertEqual(verify(root,nxt),nxt)
            self.assertEqual(advance(root,nxt),nxt)
            (root/'active').write_bytes(before)
            with self.assertRaises(ValueError): verify(root,floor,False)
            self.assertEqual(advance(root,nxt),nxt)
    def test_authority_first_interruption_holds_old(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);floor=setup(root)
            with patch.object(Active,'activate',side_effect=OSError('injected')):
                with self.assertRaises(OSError):advance(root,floor)
            with self.assertRaises(ValueError):verify(root,floor,False)
            with self.assertRaises(ValueError):verify(root,floor,True)
            nxt=advance(root,floor);self.assertEqual(verify(root,nxt),nxt)
    def test_wrong_journal_and_missing_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);floor=setup(root);old,new,d,n,_,_=fixture()
            with Reviews(root/'json') as s, Store(root/'evidence') as e, Authority(root/'authority') as a:
                oldrp=roster_for(s,pin(d))[1];newrp=roster_for(s,pin(n))[1]
                with self.assertRaises(ValueError):activate(s,e,a,root/'active',pin(d),pin(n),oldrp,newrp,floor,old)
                self.assertEqual(a.current(d['scope_sha256'],floor),floor)
                (root/'evidence'/(pin(n)+'.bin')).unlink()
                with self.assertRaises(FileNotFoundError):activate(s,e,a,root/'active',pin(d),pin(n),oldrp,newrp,floor,new)
                self.assertEqual(a.current(d['scope_sha256'],floor),floor)
    def test_independent_cross_store_process_death(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);floor=setup(root)
            with patch('os.fsync',wraps=os.fsync) as sync:advance(root,floor)
            count=sync.call_count
        # All syncs in the optimized activation path, not only publication.
        self.assertEqual(count,31)
        boundaries=range(1,count+1)
        for ordinal in boundaries:
            for phase in ('before','after'):
                with self.subTest(ordinal=ordinal,phase=phase),tempfile.TemporaryDirectory() as td:
                    root=Path(td);floor=setup(root);args=[str(root),str(floor[0]),floor[1]]
                    death=subprocess.run([sys.executable,'-B','-c',WORKER,*args,str(ordinal),phase],timeout=10)
                    self.assertEqual(death.returncode,23)
                    fresh=subprocess.run([sys.executable,'-B','-c',RECOVER,*args],capture_output=True,text=True,timeout=10)
                    self.assertEqual(fresh.returncode,0,fresh.stderr);self.assertEqual(fresh.stdout.strip(),'2')
        print('activation fsync boundaries:',len(boundaries), 'death cases:',len(boundaries)*2,flush=True)

if __name__=='__main__':unittest.main()
