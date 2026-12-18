import os, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch
from combined_execution_journal import Combined, create, proposed, genesis, MAX_RECORD
from external_execution_head import HeadStore, Session
SCOPE=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic',account_alias='A',journal_id='scale')
E=dict(seq=1,order_id=1,kind='INTENT',symbol='EURUSD',side='LONG',quantity='2')
class Recovery(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup)
        self.j,self.h=Path(d.name)/'journal',Path(d.name)/'head';self.old=create(self.j,SCOPE)
        with HeadStore(self.h,self.old[0],initialize=self.old):pass
        self.nxt,self.raw,_=proposed(self.old[0],self.old,E,[])
    def prepare(self):
        with HeadStore(self.h,self.old[0]) as h:h.prepare(self.old,self.nxt)
    def test_old_pending(self):
        self.prepare()
        with Session(self.j,self.h,SCOPE) as s:
            self.assertEqual(s.store.committed,self.old);self.assertIsNone(s.store.pending);self.assertFalse(s.journal.recovered)
            self.assertEqual(s.append(E,[],self.nxt),self.nxt)
    def test_new_pending(self):
        self.prepare()
        with Combined(self.j,SCOPE,self.old) as j:j.append(E,[],self.old,self.nxt)
        with Session(self.j,self.h,SCOPE) as s:
            self.assertEqual(s.store.committed,self.nxt);self.assertTrue(s.journal.recovered);self.assertIsNone(s.store.pending)
    def test_strict_missing(self):
        with self.assertRaises(ValueError):Combined(self.j,SCOPE,self.old,reviewed_successor=self.nxt)
    def test_wrong_torn_oversized(self):
        self.prepare();base=self.j.read_bytes()
        for tail in (self.raw[:-1],self.raw.replace(b'EURUSD',b'GBPUSD'),b'x'*(MAX_RECORD+1)+b'\n',self.raw+self.raw):
            with self.subTest(tail_length=len(tail)):
                self.j.write_bytes(base+tail);before=self.j.read_bytes();head=self.h.read_bytes()
                with self.assertRaises(ValueError):Session(self.j,self.h,SCOPE)
                self.assertEqual(self.j.read_bytes(),before);self.assertEqual(self.h.read_bytes(),head)
    def test_lock_retained(self):
        with Combined(self.j,SCOPE,self.old):
            with self.assertRaises(BlockingIOError):Combined(self.j,SCOPE,self.old)
    def test_sync_failure(self):
        self.prepare()
        with Combined(self.j,SCOPE,self.old) as j:j.append(E,[],self.old,self.nxt)
        before=self.h.read_bytes()
        # isolate journal fsync by using Combined directly, with pending already retained
        with patch('combined_execution_journal.os.fsync',side_effect=OSError('injected EIO')):
            with self.assertRaises(OSError):Combined(self.j,SCOPE,self.old,reviewed_successor=self.nxt,allow_missing_successor=True)
        self.assertEqual(self.h.read_bytes(),before)
        with Session(self.j,self.h,SCOPE) as s:self.assertEqual(s.store.committed,self.nxt)
    def test_offset_after_buffer_boundary(self):
        with Session(self.j,self.h,SCOPE) as s:
            old=self.old
            for i in range(1,201):
                e=dict(E,seq=i,order_id=i);n=proposed(self.old[0],old,e,[])[0];old=s.append(e,[],n)
        before=self.j.read_bytes();self.assertGreater(len(before),65536)
        with Session(self.j,self.h,SCOPE) as s:
            e=dict(E,seq=201,order_id=201);n,raw,_=proposed(self.old[0],old,e,[]);s.append(e,[],n)
        self.assertEqual(self.j.read_bytes(),before+raw)
if __name__=='__main__':unittest.main()
