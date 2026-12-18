"""Offline synthetic authority contract; no real keys or market data."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from retention_pin_authority import Authority, Floor, canonical, digest, record, signing_bytes, protected_verify

S, H, A, R, P = [str(i)*64 for i in range(1,6)]

class Session:
    def __init__(self):
        self.store = SimpleNamespace(scope=S, committed=(H,A))
        self.unresolved = False
    def status(self):
        return dict(head=self.store.committed[0],allocation_head=self.store.committed[1],unresolved=self.unresolved)

class Tests(unittest.TestCase):
    def setUp(self):
        self.session = Session()
        self.key = Ed25519PrivateKey.generate()
        self.public = self.key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
        self.row = record(S,(H,A),2,R,P)
        self.floor = Floor(2,digest(canonical(self.row)))
    def fetch(self,scope,challenge,purpose):
        return self.row.copy(),self.key.sign(signing_bytes(self.row,challenge,purpose))
    def auth(self,fetch=None,floor=None):
        return Authority(self.public,digest(self.public),floor or self.floor,fetch or self.fetch)
    def check(self,auth=None,review=R,roster=P,purpose='verify'):
        return (auth or self.auth()).authorize(self.session,review,roster,purpose)
    def test_exact(self):
        self.assertEqual(self.check(),self.floor)
    def test_successor(self):
        self.row['generation']=3
        with self.assertRaises(ValueError): self.check()
        floor=Floor(3,digest(canonical(self.row)))
        self.assertEqual(self.check(self.auth(floor=floor)),floor)
    def test_rollback(self):
        self.row['generation']=1
        with self.assertRaises(ValueError): self.check()
    def test_fork(self):
        with self.assertRaises(ValueError): self.check(self.auth(floor=Floor(2,'9'*64)))
    def test_wrong_roster(self):
        with self.assertRaises(ValueError): self.check(roster='9'*64)
    def test_wrong_review(self):
        with self.assertRaises(ValueError): self.check(review='9'*64)
    def test_wrong_scope(self):
        self.row['scope']='9'*64
        with self.assertRaises(ValueError): self.check()
    def test_wrong_head(self):
        self.session.store.committed=('9'*64,A)
        with self.assertRaises(ValueError): self.check()
    def test_pending(self):
        self.session.unresolved=True
        with self.assertRaises(ValueError): self.check()
    def test_key_substitution(self):
        with self.assertRaises(ValueError): Authority(self.public,'9'*64,self.floor,self.fetch)
    def test_wrong_signer(self):
        bad=Ed25519PrivateKey.generate()
        with self.assertRaises(ValueError): self.check(self.auth(lambda s,c,p:(self.row,bad.sign(signing_bytes(self.row,c,p)))))
    def test_replay(self):
        cached=self.fetch(S,'9'*64,'verify')
        with self.assertRaises(ValueError): self.check(self.auth(lambda *a:cached))
    def test_purpose_substitution(self):
        with self.assertRaises(ValueError): self.check(self.auth(lambda s,c,p:self.fetch(s,c,'retain')))
    def test_unavailable(self):
        def unavailable(*a): raise OSError('offline')
        with self.assertRaises(OSError): self.check(self.auth(unavailable))
    def test_changed_checkpoint(self):
        def change(*a):
            value=self.fetch(*a); self.session.store.committed=('9'*64,A); return value
        with self.assertRaises(ValueError): self.check(self.auth(change))
    def test_extra_field(self):
        self.row['extra']=True
        with self.assertRaises(ValueError): self.check()
    def test_bool_generation(self):
        self.row['generation']=True
        with self.assertRaises(ValueError): self.check()
    def test_expired(self):
        with patch('retention_pin_authority.time.monotonic',side_effect=[0,11]):
            with self.assertRaises(ValueError): self.check()
    def test_wrapper_missing_authority(self):
        # A fake lower-level module makes this test independent of source recovery.
        import sys
        fake=SimpleNamespace(_verify_diagnostic=lambda *a: {'diagnostic':True})
        with patch.dict(sys.modules,{'retained_multifill_replay':fake}):
            with self.assertRaises(ValueError): protected_verify(self.session,None,P,R,None)
            self.assertEqual(protected_verify(self.session,None,P,R,self.auth()),{'diagnostic':True})
    def test_wrapper_revocation(self):
        import sys
        def revoke(*a): self.row['generation']=3; return {'diagnostic':True}
        with patch.dict(sys.modules,{'retained_multifill_replay':SimpleNamespace(_verify_diagnostic=revoke)}):
            with self.assertRaises(ValueError): protected_verify(self.session,None,P,R,self.auth())

if __name__=='__main__': unittest.main(verbosity=2)
