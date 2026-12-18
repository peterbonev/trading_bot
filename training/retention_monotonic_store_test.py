"""Synthetic monotonic and separate-principal tests; no broker access."""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat, NoEncryption
from retention_pin_authority import record, canonical
from retention_monotonic_store import Reviewer, current_record
from retention_pin_authority_test import S,H,A,R,P

OLD=record(S,(H,A),1,R,P)
NEW=record(S,('6'*64,A),2,'7'*64,P)
STAGES=[f'{p}:{s}' for p in ('floor','current') for s in ('file_sync','rename','dir_sync')]

@unittest.skipUnless(os.geteuid()==0,'requires disposable root test environment')
class Tests(unittest.TestCase):
    def setup_paths(self, root):
        a=root/'current'; b=root/'floor'; a.mkdir(); b.mkdir()
        return a/'record',b/'record'
    def test_monotonic(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=self.setup_paths(Path(d)); r=Reviewer(a,b)
            self.assertEqual(r.enroll(OLD),OLD)
            self.assertEqual(r.advance(OLD,NEW),NEW)
            self.assertEqual(r.advance(OLD,NEW),NEW)
            with self.assertRaises(ValueError): r.advance(NEW,OLD)
            with self.assertRaises(ValueError): r.advance(OLD,dict(NEW,review_sha256='8'*64))
            with self.assertRaises(ValueError): r.enroll(OLD)
            a.write_bytes(canonical(OLD))
            with self.assertRaises(ValueError): current_record(a,b,os.geteuid())
            self.assertEqual(r.advance(OLD,NEW),NEW)
            b.unlink()
            with self.assertRaises(FileNotFoundError): current_record(a,b,os.geteuid())
            with self.assertRaises(ValueError): r.enroll(OLD)
    def test_process_death_matrix(self):
        for stage in STAGES:
            with self.subTest(stage=stage), tempfile.TemporaryDirectory() as d:
                a,b=self.setup_paths(Path(d)); Reviewer(a,b).enroll(OLD)
                pid=os.fork()
                if pid==0:
                    Reviewer(a,b,hook=lambda label: os._exit(77) if label==stage else None).advance(OLD,NEW)
                    os._exit(0)
                _,status=os.waitpid(pid,0)
                self.assertEqual(os.waitstatus_to_exitcode(status),77)
                if stage=='floor:file_sync': self.assertEqual(current_record(a,b,os.geteuid()),OLD)
                elif stage in ('current:rename','current:dir_sync'): self.assertEqual(current_record(a,b,os.geteuid()),NEW)
                else:
                    with self.assertRaises(ValueError): current_record(a,b,os.geteuid())
                self.assertEqual(Reviewer(a,b).advance(OLD,NEW),NEW)
    def test_untrusted_files(self):
        with tempfile.TemporaryDirectory() as d:
            a,b=self.setup_paths(Path(d)); Reviewer(a,b).enroll(OLD)
            a.chmod(0o666)
            with self.assertRaises(ValueError): current_record(a,b,os.geteuid())
            a.unlink(); a.symlink_to(b)
            with self.assertRaises(OSError): current_record(a,b,os.geteuid())
    def test_three_principals(self):
        # No account creation: numeric UIDs used only in disposable subprocesses.
        signer,client=1,65534
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); root.chmod(0o755)
            code=root/'code'; code.mkdir()
            for f in Path(__file__).parent.glob('retention*.py'): shutil.copyfile(f,code/f.name)
            a,b=self.setup_paths(root); Reviewer(a,b).enroll(OLD)
            private=root/'private'; private.mkdir(); private.chmod(0o700); os.chown(private,signer,signer)
            k=Ed25519PrivateKey.generate(); key=private/'key'; key.write_bytes(k.private_bytes(Encoding.Raw,PrivateFormat.Raw,NoEncryption())); key.chmod(0o600); os.chown(key,signer,signer)
            public=root/'public'; public.write_bytes(k.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)); public.chmod(0o644)
            sockdir=root/'socket'; sockdir.mkdir(); os.chown(sockdir,signer,client); sockdir.chmod(0o2750); sock=sockdir/'authority'
            args=[sys.executable,'-B',str(code/'retention_authority_deployment.py'),'--socket',str(sock),'--key',str(key),'--current',str(a),'--floor',str(b),'--reviewer-uid','0','--client-uid',str(client)]
            proc=subprocess.Popen(args,user=signer,group=signer,extra_groups=[client])
            try:
                deadline=time.monotonic()+5
                while not sock.exists() and proc.poll() is None and time.monotonic()<deadline: time.sleep(.01)
                self.assertTrue(sock.exists())
                script='''import sys,os
from pathlib import Path
from retention_pin_authority import Authority,digest
from retention_monotonic_store import client_floor
from retention_authority_ipc import SocketProvider
from retention_pin_authority_test import Session,S,R,P
key,a,b,sock,pub=map(Path,sys.argv[1:]); public=pub.read_bytes()
assert os.geteuid()==65534
for path in (a,b,pub):
    try: fd=os.open(path,os.O_WRONLY)
    except PermissionError: pass
    else: os.close(fd); raise AssertionError('write permitted')
try: key.read_bytes()
except PermissionError: pass
else: raise AssertionError('private key read permitted')
floor=client_floor(b,0,S)
auth=Authority(public,digest(public),floor,SocketProvider(sock,1))
assert auth.authorize(Session(),R,P,'verify')==floor
'''
                subprocess.run([sys.executable,'-B','-c',script,str(key),str(a),str(b),str(sock),str(public)],cwd=code,user=client,group=client,extra_groups=[],check=True,timeout=10)
                # Signer can read, but cannot rewrite reviewer state.
                subprocess.run([sys.executable,'-c','import os,sys\nfor p in sys.argv[1:]:\n try: fd=os.open(p,os.O_WRONLY)\n except PermissionError: continue\n else: os.close(fd); raise SystemExit(1)',str(a),str(b),str(public)],user=signer,group=signer,extra_groups=[client],check=True)
            finally: proc.terminate(); proc.wait(timeout=5)

if __name__=='__main__':
    if os.geteuid()!=0: raise SystemExit('HOLD: privileged isolation tests require root')
    unittest.main(verbosity=2)
