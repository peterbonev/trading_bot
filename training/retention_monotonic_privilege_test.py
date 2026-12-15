"""Explicit privileged synthetic test. Run only in a disposable Linux environment."""
import concurrent.futures
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat, NoEncryption
from retention_pin_authority import canonical, digest, record
from retention_monotonic_state import floor, publish, read_current

SIGNER, CLIENT, OTHER, GROUP = 65531, 65532, 65533, 65530
S,H,A,R,P = [str(i)*64 for i in range(1,6)]


def run_as(uid, command, **kwargs):
    return subprocess.Popen(['setpriv','--reuid',str(uid),'--regid',str(GROUP),'--clear-groups','--no-new-privs','--inh-caps=-all','--ambient-caps=-all','--bounding-set=-all',*command], **kwargs)


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='tb7d-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.root.chmod(0o755)
        self.state = self.root/'state'; self.state.mkdir(mode=0o755)
        self.code = self.root/'code'; self.code.mkdir(mode=0o755)
        for name in ('retention_pin_authority.py','retention_monotonic_state.py','retention_authority_ipc.py'):
            shutil.copyfile(Path(__file__).with_name(name), self.code/name)
            (self.code/name).chmod(0o644)
        self.row = record(S,(H,A),1,R,P)
        self.first = publish(self.state,self.row)

    def child(self, uid, source, *args):
        p = run_as(uid,[sys.executable,'-B','-c',source,*map(str,args)],cwd=self.code,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        out,err = p.communicate(timeout=10)
        self.assertEqual(p.returncode,0,(out,err))
        return out.decode().strip()

    def test_exact_cas(self):
        for generation in (1,3):
            with self.assertRaises(ValueError): publish(self.state,dict(self.row,generation=generation),self.first)
        with self.assertRaises(ValueError): publish(self.state,dict(self.row,generation=2,scope='9'*64),self.first)
        with self.assertRaises(ValueError): publish(self.state,self.row)
        def writer(review):
            try: return publish(self.state,dict(self.row,generation=2,review_sha256=review),self.first)
            except ValueError: return None
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            results=list(pool.map(writer,['7'*64,'8'*64]))
        self.assertEqual(sum(r is not None for r in results),1)
        self.assertEqual(floor(read_current(self.state)),next(r for r in results if r is not None))

    def test_sync_failure(self):
        next_row=dict(self.row,generation=2)
        with patch('retention_monotonic_state.os.fsync',side_effect=OSError('synthetic file sync failure')):
            with self.assertRaises(OSError): publish(self.state,next_row,self.first)
        self.assertEqual(read_current(self.state),self.row)
        with patch('retention_monotonic_state.os.fsync',side_effect=[None,OSError('synthetic directory sync failure')]):
            with self.assertRaises(OSError): publish(self.state,next_row,self.first)
        self.assertEqual(read_current(self.state),next_row)
        with self.assertRaises(ValueError): publish(self.state,next_row,self.first)

    def test_process_death(self):
        for phase, generation in (('before-file-sync',1),('before-directory-sync',2),('after-directory-sync',2)):
            with self.subTest(phase=phase):
                state=self.root/phase; state.mkdir(mode=0o755)
                first=publish(state,self.row)
                child='''import os,sys
from retention_monotonic_state import floor,publish,read_current
state,phase=sys.argv[1:]
row=read_current(state); real_sync=os.fsync; calls=0
def crash(fd):
    global calls
    calls+=1
    if (phase=='before-file-sync' and calls==1) or (phase=='before-directory-sync' and calls==2): os._exit(73)
    real_sync(fd)
    if phase=='after-directory-sync' and calls==2: os._exit(73)
os.fsync=crash
publish(state,dict(row,generation=2),floor(row))
os._exit(74)'''
                proc=subprocess.run([sys.executable,'-B','-c',child,str(state),phase],cwd=self.code,timeout=10)
                self.assertEqual(proc.returncode,73)
                current=read_current(state)
                self.assertEqual(current,dict(self.row,generation=generation))
                self.assertEqual(publish(state,dict(self.row,generation=generation+1),floor(current)).generation,generation+1)

    def test_state_and_signer_isolation(self):
        for uid in (SIGNER,CLIENT,OTHER):
            out=self.child(uid,'''import os,sys
from pathlib import Path
from retention_monotonic_state import publish,read_current
p=Path(sys.argv[1]); row=read_current(p)
assert os.geteuid()==int(sys.argv[2]) and os.geteuid()!=0
assert int(next(x.split()[1] for x in open('/proc/self/status') if x.startswith('CapEff:')),16)==0
for action in (lambda:(p/'current').write_bytes(b'bad'),lambda:(p/'current').unlink(),lambda:(p/'current').chmod(0o666),lambda:(p/'current').rename(p/'old'),lambda:publish(p,row),lambda:(p/'writer.lock').read_bytes()):
    try: action()
    except (OSError,ValueError): continue
    raise AssertionError('unauthorized operation succeeded')
print('six operations refused')''',self.state,uid)
            self.assertEqual(out,'six operations refused')
        key=Ed25519PrivateKey.generate()
        pub=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
        service=self.root/'signer';service.mkdir(mode=0o755);os.chown(service,SIGNER,GROUP)
        keyfile=service/'key';keyfile.write_bytes(key.private_bytes(Encoding.Raw,PrivateFormat.Raw,NoEncryption()));os.chown(keyfile,SIGNER,GROUP);keyfile.chmod(0o600)
        sock=service/'sock'
        self.child(CLIENT,'''import sys
from pathlib import Path
for action in (lambda:Path(sys.argv[1]).read_bytes(),lambda:Path(sys.argv[1]).unlink()):
    try: action()
    except PermissionError: continue
    raise AssertionError('key access')''',keyfile)
        proc=run_as(SIGNER,[sys.executable,'-B',str(self.code/'retention_authority_ipc.py'),'--socket',str(sock),'--key',str(keyfile),'--protected-state',str(self.state),'--client-uid',str(CLIENT)],cwd=self.code)
        try:
            deadline=time.monotonic()+5
            while not sock.exists() and proc.poll() is None and time.monotonic()<deadline: time.sleep(.01)
            self.assertTrue(sock.exists())
            self.child(CLIENT,'''import sys
from pathlib import Path
try: Path(sys.argv[1]).unlink()
except PermissionError: pass
else: raise AssertionError('socket replacement')''',sock)
            client='''import sys
from types import SimpleNamespace
from retention_authority_ipc import SocketProvider
from retention_pin_authority import Authority,Floor,digest
from retention_monotonic_state import read_current,floor
p,uid,state,pub,g,sha,expected=sys.argv[1:]; pub=bytes.fromhex(pub)
row=read_current(state)
class Session:
    store=SimpleNamespace(scope=row['scope'],committed=tuple(row['heads']))
    def status(self): return dict(head=row['heads'][0],allocation_head=row['heads'][1],unresolved=False)
a=Authority(pub,digest(pub),Floor(int(g),sha),SocketProvider(p,int(uid)))
try: a.authorize(Session(),row['review_sha256'],row['roster_sha256'],'verify')
except (ValueError,OSError): assert expected=='deny'
else: assert expected=='allow' '''
            def check(uid, f, expected): self.child(uid,client,sock,SIGNER,self.state,pub.hex(),f.generation,f.record_sha256,expected)
            check(CLIENT,self.first,'allow');check(OTHER,self.first,'deny')
            second=publish(self.state,dict(self.row,generation=2),self.first)
            check(CLIENT,self.first,'deny');check(CLIENT,second,'allow')
            (self.state/'current').chmod(0o666)
            self.child(CLIENT,'''import sys
from retention_authority_ipc import SocketProvider
try: SocketProvider(sys.argv[1],int(sys.argv[2]))(sys.argv[3],'8'*64,'verify')
except (ValueError,OSError): pass
else: raise AssertionError('unsafe state signed')''',sock,SIGNER,S)
        finally:
            proc.terminate();proc.wait(timeout=5)

    def test_path_refusal(self):
        alias=self.root/'alias'; alias.symlink_to(self.state,target_is_directory=True)
        with self.assertRaises(OSError): read_current(alias)
        self.state.chmod(0o777)
        with self.assertRaises(ValueError): read_current(self.state)


if __name__=='__main__':
    if os.geteuid()!=0 or not shutil.which('setpriv'):
        raise SystemExit('HOLD: requires root and setpriv in a disposable Linux environment')
    unittest.main(verbosity=2)
