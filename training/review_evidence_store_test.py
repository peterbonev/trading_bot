import errno,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from review_evidence_store import Store,pin

D=dict(schema='TBPROTECTIONGENERATION01',number=1,scope_sha256='1'*64)
P=pin(D);S=D['schema']
class Tests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
    def test_retention_and_duplicate(self):
        with Store(self.root) as s:
            self.assertEqual(s.retain(D,P,S),D);self.assertEqual(s.retain(D,P,S),D)
        with Store(self.root) as s:self.assertEqual(s.load(P,S),D)
        self.assertEqual([x.name for x in self.root.iterdir()],[P+'.json'])
    def test_pin_schema_and_missing(self):
        with Store(self.root) as s:
            with self.assertRaises(ValueError):s.retain(D,'0'*64,S)
            with self.assertRaises(ValueError):s.retain(D,P,'invalid')
            with self.assertRaises(FileNotFoundError):s.load(P,S)
            with self.assertRaises(ValueError):s.load('../escape',S)
    def test_torn_existing_not_overwritten(self):
        path=self.root/(P+'.json');path.write_bytes(b'{')
        with Store(self.root) as s:
            with self.assertRaises(ValueError):s.retain(D,P,S)
        self.assertEqual(path.read_bytes(),b'{')
    def test_symlink_refusal(self):
        target=self.root/'target';target.write_bytes(b'protected');(self.root/(P+'.json')).symlink_to(target)
        with Store(self.root) as s:
            with self.assertRaises(OSError):s.retain(D,P,S)
        self.assertEqual(target.read_bytes(),b'protected')
    def test_sync_faults(self):
        for n in (1,2):
            for after in (False,True):
                for code in (errno.EIO,errno.ENOSPC):
                    with self.subTest(n=n,after=after,code=code),tempfile.TemporaryDirectory() as td,Store(td) as s:
                        real=os.fsync;calls=0
                        def sync(fd):
                            nonlocal calls;calls+=1
                            if calls==n and not after:raise OSError(code,'injected')
                            real(fd)
                            if calls==n and after:raise OSError(code,'injected')
                        with patch('os.fsync',side_effect=sync),self.assertRaises(OSError):s.retain(D,P,S)
                        self.assertEqual(s.retain(D,P,S),D)
                        self.assertEqual(s.load(P,S),D)
    def test_process_death(self):
        code="""from review_evidence_store_test import *
root,n,after=sys.argv[1:];n=int(n);after=bool(int(after));real=os.fsync;calls=0
def sync(fd):
    global calls;calls+=1
    if calls==n and not after:os._exit(23)
    real(fd)
    if calls==n and after:os._exit(23)
with Store(root) as s,patch('os.fsync',side_effect=sync):s.retain(D,P,S)
raise AssertionError('missing death')
"""
        for n in (1,2):
            for after in (False,True):
                with self.subTest(n=n,after=after),tempfile.TemporaryDirectory() as td:
                    r=subprocess.run([sys.executable,'-B','-c',code,td,str(n),str(int(after))],timeout=10)
                    self.assertEqual(r.returncode,23)
                    with Store(td) as s:self.assertEqual(s.retain(D,P,S),D)
    def test_generation_descriptors_distinct(self):
        n=dict(D,number=2,predecessor=P);q=pin(n)
        with Store(self.root) as s:
            s.retain(D,P,S);s.retain(n,q,S)
            self.assertEqual(s.load(P,S),D);self.assertEqual(s.load(q,S),n)
if __name__=='__main__':unittest.main()
