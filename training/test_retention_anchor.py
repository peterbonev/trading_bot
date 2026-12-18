import unittest
from hashlib import sha256
from types import SimpleNamespace
from retention_anchor import Entry, TPMTools, advance, verify

OLD = Entry(b's'*32, 1, b'a'*32, bytes(32))
NEW = Entry(OLD.scope, 2, b'b'*32, OLD.head())
OTHER = Entry(OLD.scope, 2, b'c'*32, OLD.head())

class Fake:
    def __init__(self):
        self.head = OLD.head()
        self.writes = 0
        self.local = OLD
    def read(self): return self.head
    def extend(self, payload):
        self.head = sha256(self.head + payload).digest()
        self.writes += 1
    def load(self): return self.local
    def publish(self, row): self.local = row
    def step(self, new=NEW, hook=lambda _: None):
        return advance(self, OLD, new, self.load, self.publish, hook)

class Tests(unittest.TestCase):
    def test_normal_idempotent(self):
        f=Fake(); self.assertEqual(f.step(), NEW); self.assertEqual(f.step(), NEW)
        self.assertEqual(f.writes, 1)
    def test_rollback(self):
        f=Fake(); f.step(); f.local=OLD
        with self.assertRaises(ValueError): verify(f, f.local)
        self.assertEqual(f.step(), NEW)
    def test_same_generation_different_record(self):
        f=Fake(); f.step()
        with self.assertRaises(ValueError): f.step(OTHER)
        self.assertEqual(f.writes, 1)
    def test_wrong_predecessor(self):
        f=Fake()
        with self.assertRaises(ValueError): f.step(Entry(OLD.scope,2,b'b'*32,bytes(32)))
        self.assertEqual(f.writes,0)
    def test_wrong_scope(self):
        f=Fake()
        with self.assertRaises(ValueError): f.step(Entry(b'x'*32,2,b'b'*32,OLD.head()))
    def test_missing_local(self):
        f=Fake(); f.local=None
        with self.assertRaises(ValueError): f.step()
        self.assertEqual(f.writes,0)
    def test_reset(self):
        f=Fake(); f.head=bytes(32)
        with self.assertRaises(ValueError): f.step()
    def test_interruptions(self):
        for point in ('before_extend','after_extend','before_publish','after_publish'):
            with self.subTest(point=point):
                f=Fake()
                def stop(label):
                    if label==point: raise InterruptedError(label)
                with self.assertRaises(InterruptedError): f.step(hook=stop)
                if point in ('after_extend','before_publish'):
                    with self.assertRaises(ValueError): verify(f,f.local)
                self.assertEqual(f.step(),NEW); self.assertEqual(f.writes,1)
    def test_ambiguous_write(self):
        f=Fake(); original=f.extend
        def fail(payload):
            original(payload); raise TimeoutError()
        f.extend=fail
        with self.assertRaises(TimeoutError): f.step()
        self.assertEqual(f.step(),NEW); self.assertEqual(f.writes,1)
    def test_bad_read(self):
        f=Fake(); f.head=b'x'
        with self.assertRaises(ValueError): f.step()
    def test_transport(self):
        calls=[]
        def run(args, **kw):
            calls.append((args,kw)); return SimpleNamespace(returncode=0,stdout=b'x'*32)
        t=TPMTools(0x1500001,'file:/read','session:/write',runner=run)
        self.assertEqual(t.read(),b'x'*32); t.extend(b'a'*32)
        self.assertEqual(calls[1][1]['input'],b'a'*32)
        self.assertEqual(calls[0][0][2],'device:/dev/tpmrm0')
        self.assertEqual(calls[1][0][-3:],['-i','-','0x1500001'])
    def test_transport_refusals(self):
        with self.assertRaises(ValueError): TPMTools(1,'file:/read')
        with self.assertRaises(ValueError): TPMTools(0x1500001,'password')
        t=TPMTools(0x1500001,'file:/read',runner=lambda *a,**k: SimpleNamespace(returncode=0,stdout=b''))
        with self.assertRaises(ValueError): t.extend(b'a'*32)
        with self.assertRaises(ValueError): t.read()
        t=TPMTools(0x1500001,'file:/read',runner=lambda *a,**k: SimpleNamespace(returncode=1,stdout=b'x'*32))
        with self.assertRaises(ValueError): t.read()

if __name__=='__main__': unittest.main(verbosity=2)
