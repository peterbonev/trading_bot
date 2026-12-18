"""Synthetic software-level faults at each of five real sync barriers."""
import errno, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from combined_execution_journal import create, proposed
from external_execution_head import HeadStore, Session

SCOPE=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic',account_alias='A',journal_id='fault')
EVENT=dict(seq=1,order_id=1,kind='INTENT',symbol='EURUSD',side='LONG',quantity='2')


def init(d):
    j,h=Path(d)/'journal',Path(d)/'head';old=create(j,SCOPE)
    with HeadStore(h,old[0],initialize=old):pass
    return j,h,old,proposed(old[0],old,EVENT,[])[0]


def inject(s,n,after,fail):
    """The file sync itself remains real except at the selected fault."""
    real=os.fsync;calls=0
    def sync(fd):
        nonlocal calls
        calls+=1
        if calls==n and not after:fail()
        real(fd)
        if calls==n and after:fail()
    return patch('os.fsync',side_effect=sync)


class StorageFault(unittest.TestCase):
    def check_recovered(self,j,h,old,nxt,n):
        # Before the journal sync, the write already occurred. A process death
        # or injected sync error does not discard visible dirty cache pages.
        expected=old if n<=2 else nxt
        for _ in range(2):
            with Session(j,h,SCOPE) as s:
                self.assertEqual(s.store.committed,expected);self.assertIsNone(s.store.pending)
                self.assertEqual(s.status()['sequence'],int(n>=3));self.assertFalse(s.status()['order_authorized'])
    def test_all_sync_faults(self):
        for n in range(1,6):
            for after in (False,True):
                for code in (errno.EIO,errno.ENOSPC):
                    with self.subTest(n=n,after=after,code=code),tempfile.TemporaryDirectory() as d:
                        j,h,old,nxt=init(d)
                        def fail():raise OSError(code,'injected storage error')
                        with Session(j,h,SCOPE) as s:
                            with inject(s,n,after,fail),self.assertRaises(OSError):s.append(EVENT,[],nxt)
                            with self.assertRaises(ValueError):s.status()
                        self.check_recovered(j,h,old,nxt,n)
    def test_all_sync_process_deaths(self):
        code="""from execution_storage_fault_test import *
j,h,n,after=sys.argv[1:];n=int(n);after=bool(int(after))
with Session(j,h,SCOPE) as s:
    old=s.store.committed;nxt=proposed(old[0],old,EVENT,[])[0]
    with inject(s,n,after,lambda:os._exit(23)):s.append(EVENT,[],nxt)
raise AssertionError('missing death')
"""
        for n in range(1,6):
            for after in (False,True):
                with self.subTest(n=n,after=after),tempfile.TemporaryDirectory() as d:
                    j,h,old,nxt=init(d)
                    r=subprocess.run([sys.executable,'-c',code,str(j),str(h),str(n),str(int(after))],timeout=15)
                    self.assertEqual(r.returncode,23);self.check_recovered(j,h,old,nxt,n)
    def test_actual_short_journal_write(self):
        with tempfile.TemporaryDirectory() as d:
            j,h,old,nxt=init(d)
            with Session(j,h,SCOPE) as s:
                f=s.journal._file
                class Short:
                    def __getattr__(self,k):return getattr(f,k)
                    def write(self,raw):return f.write(raw[:len(raw)//2])
                s.journal._file=Short()
                with self.assertRaises(ValueError):s.append(EVENT,[],nxt)
                with self.assertRaises(ValueError):s.status()
            before=j.read_bytes(),h.read_bytes()
            with self.assertRaises(ValueError):Session(j,h,SCOPE)
            self.assertEqual(before,(j.read_bytes(),h.read_bytes()))
    def test_successful_five_syncs(self):
        with tempfile.TemporaryDirectory() as d:
            j,h,old,nxt=init(d)
            with Session(j,h,SCOPE) as s:
                with patch('os.fsync',wraps=os.fsync) as sync:
                    s.append(EVENT,[],nxt);self.assertEqual(sync.call_count,5)
            self.check_recovered(j,h,old,nxt,5)

if __name__=='__main__':unittest.main()
