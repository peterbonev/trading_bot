"""Separate-process synthetic signer tests; not a deployed trust principal."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PrivateFormat, PublicFormat, NoEncryption
from retention_pin_authority import Authority, Floor, canonical, digest, record
from retention_pin_authority_test import Session, S,H,A,R,P
from retention_authority_ipc import SocketProvider

class Tests(unittest.TestCase):
    def test_external_process_and_revocation(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);key=Ed25519PrivateKey.generate()
            pub=key.public_key().public_bytes(Encoding.Raw,PublicFormat.Raw)
            keyfile=root/'key';rowfile=root/'row';sock=root/'sock'
            keyfile.write_bytes(key.private_bytes(Encoding.Raw,PrivateFormat.Raw,NoEncryption()));keyfile.chmod(0o600)
            row=record(S,(H,A),1,R,P);rowfile.write_bytes(canonical(row));rowfile.chmod(0o600)
            floor=Floor(1,digest(canonical(row)))
            proc=subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('retention_authority_ipc.py')),'--socket',str(sock),'--key',str(keyfile),'--record',str(rowfile),'--client-uid',str(os.getuid())])
            try:
                deadline=time.monotonic()+5
                while not sock.exists() and proc.poll() is None and time.monotonic()<deadline: time.sleep(.01)
                self.assertTrue(sock.exists())
                auth=Authority(pub,digest(pub),floor,SocketProvider(sock,os.getuid()))
                self.assertEqual(auth.authorize(Session(),R,P,'verify'),floor)
                with self.assertRaises(ValueError): auth.authorize(Session(),'9'*64,P,'verify')
                with self.assertRaises(ValueError): SocketProvider(sock,os.getuid()+1)(S,'8'*64,'verify')
                row['generation']=2;rowfile.write_bytes(canonical(row))
                with self.assertRaises(ValueError): auth.authorize(Session(),R,P,'verify')
                rowfile.chmod(0o644)
                with self.assertRaises((ValueError,OSError)): auth.authorize(Session(),R,P,'verify')
            finally:
                proc.terminate();proc.wait(timeout=5)
            with self.assertRaises(OSError): auth.authorize(Session(),R,P,'verify')

if __name__=='__main__': unittest.main(verbosity=2)
