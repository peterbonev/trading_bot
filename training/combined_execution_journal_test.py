import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from combined_execution_journal import Combined, create, proposed, genesis

SCOPE = dict(schema='TBDEMOJOURNALSCOPE02', environment='demo', broker='synthetic',
             account_alias='A', journal_id='combined-test')
INTENT = dict(seq=1, order_id=1, kind='INTENT', symbol='EURUSD', side='LONG', quantity='2')
ACK = dict(seq=2, order_id=1, kind='ACK_ACCEPT')
FILL = dict(seq=3, order_id=1, kind='FILL', fill_id=1, quantity='2', price='10')
ROWS = [dict(fill_id=1, position_id=10, kind='OPEN', quantity='2')]


class Tests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name)/'combined'
        self.h = create(self.path, SCOPE)
    def proposal(self, heads, event, rows):
        return proposed(genesis(SCOPE)[0], heads, event, rows)[0]
    def add(self, j, event, rows):
        self.h = j.append(event, rows, self.h, self.proposal(self.h, event, rows))
    def test_fill_reopen(self):
        with Combined(self.path, SCOPE, self.h) as j:
            self.add(j, INTENT, []); self.add(j, ACK, []); self.add(j, FILL, ROWS)
            self.assertEqual(j.status(self.h)['positions'][10], ('EURUSD','LONG',2,20))
        with Combined(self.path, SCOPE, self.h) as j:
            self.assertEqual(j.status(self.h)['positions'][10], ('EURUSD','LONG',2,20))
            self.assertFalse(j.status(self.h)['order_authorized'])
    def test_unreviewed_or_mixed_heads(self):
        old = self.h
        with Combined(self.path, SCOPE, old) as j:
            with self.assertRaises(ValueError):
                j.append(INTENT, [], old, old)
            self.add(j, INTENT, [])
        for heads in (old, (self.h[0],old[1]), (old[0],self.h[1])):
            with self.assertRaises(ValueError): Combined(self.path,SCOPE,heads)
        with self.assertRaises(ValueError): Combined(self.path,SCOPE,old,reviewed_successor=(self.h[0],old[1]))
        with Combined(self.path,SCOPE,old,reviewed_successor=self.h) as j:
            self.assertTrue(j.recovered)
            self.assertEqual(j.status(self.h)['sequence'],1)
    def test_process_death_after_fsync(self):
        old = self.h
        nxt = self.proposal(old, INTENT, [])
        code = ('from combined_execution_journal_test import *\n'
                'j=Combined(sys.argv[1],SCOPE,genesis(SCOPE))\n'
                'h=genesis(SCOPE);n=proposed(h[0],h,INTENT,[])[0]\n'
                'j.append(INTENT,[],h,n);os._exit(23)\n')
        p = subprocess.run([sys.executable,'-c',code,str(self.path)],check=False)
        self.assertEqual(p.returncode,23)
        with self.assertRaises(ValueError): Combined(self.path,SCOPE,old)
        with Combined(self.path,SCOPE,old,reviewed_successor=nxt) as j:
            self.assertTrue(j.recovered)
    def test_torn_tail_preserved(self):
        nxt, raw, _ = proposed(self.h[0],self.h,INTENT,[])
        with self.path.open('ab') as f: f.write(raw[:-1])
        before = self.path.read_bytes()
        with self.assertRaises(ValueError): Combined(self.path,SCOPE,self.h,reviewed_successor=nxt)
        self.assertEqual(before,self.path.read_bytes())
    def test_extra_tail_refused(self):
        old = self.h
        with Combined(self.path,SCOPE,old) as j:
            self.add(j,INTENT,[]); first=self.h; self.add(j,ACK,[])
        with self.assertRaises(ValueError): Combined(self.path,SCOPE,old,reviewed_successor=first)
    def test_sync_failure_poison(self):
        old=self.h; nxt=self.proposal(old,INTENT,[])
        with Combined(self.path,SCOPE,old) as j:
            with patch('combined_execution_journal.os.fsync',side_effect=OSError('synthetic sync failure')):
                with self.assertRaises(OSError): j.append(INTENT,[],old,nxt)
            with self.assertRaises(ValueError): j.status(old)
        with Combined(self.path,SCOPE,old,reviewed_successor=nxt) as j:
            self.assertTrue(j.recovered)
    def test_invalid_fill_no_publication(self):
        with Combined(self.path,SCOPE,self.h) as j:
            self.add(j,INTENT,[]); self.add(j,ACK,[])
            before=self.path.read_bytes()
            with self.assertRaises(ValueError): j.append(FILL,[],self.h,self.proposal(self.h,FILL,[]))
            self.assertEqual(before,self.path.read_bytes())
            with self.assertRaises(ValueError): j.status(self.h)
        with Combined(self.path,SCOPE,self.h) as j:
            self.add(j,FILL,ROWS)
    def test_lock_scope_missing_successor(self):
        with Combined(self.path,SCOPE,self.h):
            with self.assertRaises(BlockingIOError): Combined(self.path,SCOPE,self.h)
        with self.assertRaises(ValueError): Combined(self.path,dict(SCOPE,account_alias='B'),self.h)
        with self.assertRaises(ValueError): Combined(self.path,SCOPE,self.h,reviewed_successor=self.proposal(self.h,INTENT,[]))

if __name__=='__main__': unittest.main()
