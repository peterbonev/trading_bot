import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from combined_execution_journal import Combined, create, genesis, proposed
from external_execution_head import HeadStore, Session

SCOPE = dict(schema='TBDEMOJOURNALSCOPE02', environment='demo', broker='synthetic',
             account_alias='A', journal_id='head-test')
INTENT = dict(seq=1, order_id=1, kind='INTENT', symbol='EURUSD', side='LONG', quantity='2')
ACK = dict(seq=2, order_id=1, kind='ACK_ACCEPT')
FILL = dict(seq=3, order_id=1, kind='FILL', fill_id=1, quantity='2', price='10')
ROWS = [dict(fill_id=1, position_id=10, kind='OPEN', quantity='2')]


def next_heads(old, event, rows):
    return proposed(genesis(SCOPE)[0], old, event, rows)[0]


class Tests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.j, self.h = Path(d.name)/'journal', Path(d.name)/'head'
        self.old = create(self.j, SCOPE)
        with HeadStore(self.h, self.old[0], initialize=self.old): pass
        self.nxt = next_heads(self.old, INTENT, [])

    def check_reopen(self, sequence):
        with Session(self.j, self.h, SCOPE) as s:
            self.assertEqual(s.status()['sequence'], sequence)
            self.assertIsNone(s.store.pending)
            self.assertFalse(s.status()['order_authorized'])

    def test_fill_reopen(self):
        with Session(self.j, self.h, SCOPE) as s:
            h = self.old
            for e, rows in [(INTENT, []), (ACK, []), (FILL, ROWS)]:
                h = s.append(e, rows, next_heads(h, e, rows))
            self.assertEqual(s.status()['positions'][10], ('EURUSD','LONG',2,20))
        self.check_reopen(3)

    def test_lock_scope_missing(self):
        with Session(self.j, self.h, SCOPE):
            with self.assertRaises(BlockingIOError): Session(self.j, self.h, SCOPE)
        with self.assertRaises(ValueError): HeadStore(self.h, 'f'*64)
        with self.assertRaises(FileNotFoundError): HeadStore(self.h.with_name('absent'), self.old[0])
        with self.assertRaises(ValueError): HeadStore(self.h, self.old[0], initialize=self.old)

    def test_stale_and_wrong_review(self):
        with Session(self.j, self.h, SCOPE) as s:
            with self.assertRaises(ValueError): s.append(INTENT, [], self.old)
            self.assertEqual(s.status()['sequence'], 0)
            s.append(INTENT, [], self.nxt)
            with self.assertRaises(ValueError): s.store.prepare(self.old, self.nxt)

    def test_prepare_without_journal(self):
        with HeadStore(self.h, self.old[0]) as store: store.prepare(self.old, self.nxt)
        self.check_reopen(0)

    def test_torn_tail_refused(self):
        with HeadStore(self.h, self.old[0]) as store: store.prepare(self.old, self.nxt)
        raw = proposed(self.old[0], self.old, INTENT, [])[1]
        with self.j.open('ab') as f: f.write(raw[:-1])
        before = self.j.read_bytes(), self.h.read_bytes()
        with self.assertRaises(ValueError): Session(self.j, self.h, SCOPE)
        self.assertEqual(before, (self.j.read_bytes(), self.h.read_bytes()))

    def test_unreviewed_tail_refused(self):
        with Combined(self.j, SCOPE, self.old) as j: j.append(INTENT, [], self.old, self.nxt)
        with self.assertRaises(ValueError): Session(self.j, self.h, SCOPE)

    def test_extra_tail_refused(self):
        with HeadStore(self.h, self.old[0]) as store: store.prepare(self.old, self.nxt)
        with Combined(self.j, SCOPE, self.old) as j:
            j.append(INTENT, [], self.old, self.nxt)
            j.append(ACK, [], self.nxt, next_heads(self.nxt, ACK, []))
        with self.assertRaises(ValueError): Session(self.j, self.h, SCOPE)

    def test_prepare_sync_failure(self):
        with Session(self.j, self.h, SCOPE) as s:
            with patch.object(s.store, '_sync_dir', side_effect=OSError('sync')):
                with self.assertRaises(OSError): s.append(INTENT, [], self.nxt)
            with self.assertRaises(ValueError): s.status()
        self.check_reopen(0)

    def test_commit_sync_failure(self):
        with Session(self.j, self.h, SCOPE) as s:
            sync = s.store._sync_dir
            count = 0
            def fail_second():
                nonlocal count
                count += 1
                if count == 2: raise OSError('sync')
                sync()
            with patch.object(s.store, '_sync_dir', side_effect=fail_second):
                with self.assertRaises(OSError): s.append(INTENT, [], self.nxt)
            with self.assertRaises(ValueError): s.status()
        self.check_reopen(1)

    def test_process_death_matrix(self):
        code = '''from external_execution_head_test import *
import external_execution_head as m
j,h,point=sys.argv[1:]
s=Session(j,h,SCOPE)
replace=m.os.replace
count=0
def crash_replace(a,b):
    global count
    count+=1
    if point==str(count)+'before': os._exit(23)
    replace(a,b)
    if point==str(count)+'after': os._exit(23)
m.os.replace=crash_replace
prepare=s.store.prepare
def crash_prepare(*args):
    result=prepare(*args)
    if point=='before_journal': os._exit(23)
    return result
s.store.prepare=crash_prepare
append=s.journal.append
def crash_append(*args):
    result=append(*args)
    if point=='after_journal': os._exit(23)
    return result
s.journal.append=crash_append
s.append(INTENT,[],next_heads(genesis(SCOPE),INTENT,[]))
raise AssertionError('missing crash')
'''
        for point, seq in [('1before',0),('1after',0),('before_journal',0),
                           ('after_journal',1),('2before',1),('2after',1)]:
            with self.subTest(point=point), tempfile.TemporaryDirectory() as d:
                j,h = Path(d)/'journal',Path(d)/'head'
                old=create(j,SCOPE)
                with HeadStore(h,old[0],initialize=old): pass
                p=subprocess.run([sys.executable,'-c',code,str(j),str(h),point])
                self.assertEqual(p.returncode,23)
                with Session(j,h,SCOPE) as s:
                    self.assertEqual(s.status()['sequence'],seq)
                    self.assertIsNone(s.store.pending)
                with Session(j,h,SCOPE) as s: self.assertEqual(s.status()['sequence'],seq)

    def test_head_corruption(self):
        self.h.write_bytes(self.h.read_bytes()+b' ')
        with self.assertRaises(ValueError): Session(self.j, self.h, SCOPE)

    def test_wrong_pending_refused(self):
        with HeadStore(self.h,self.old[0]) as store: store.prepare(self.old, ('f'*64,'e'*64))
        with Combined(self.j,SCOPE,self.old) as j: j.append(INTENT,[],self.old,self.nxt)
        with self.assertRaises(ValueError): Session(self.j,self.h,SCOPE)

if __name__ == '__main__': unittest.main()
