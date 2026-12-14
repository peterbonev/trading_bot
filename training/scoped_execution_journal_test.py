import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from scoped_execution_journal import Journal, create, record
from demo_position_reconciliation import pin


class Scoped(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.p=Path(tmp.name)/'journal'
        self.scope=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='fixture',account_alias='a',journal_id='unique-1')
        self.h=create(self.p,self.scope)
        self.e=dict(seq=1,order_id=1,kind='INTENT',quantity='2',symbol='XAUUSD',side='LONG')
    def append(self,j,e,h):return j.append(e,h)['head']
    def test_incremental_reopen(self):
        with Journal(self.p,self.scope,self.h) as j:
            h=self.append(j,self.e,self.h)
            h=self.append(j,dict(seq=2,order_id=1,kind='ACK_ACCEPT'),h)
            h=self.append(j,dict(seq=3,order_id=1,kind='FILL',fill_id=1,quantity='1',price='100.01'),h)
            r=j.status();self.assertEqual(r['orders'][0]['status'],'PARTIAL')
        with Journal(self.p,self.scope,h) as j:self.assertEqual(j.status(),r)
    def test_scope(self):
        s=dict(self.scope,account_alias='other')
        with self.assertRaises(ValueError):Journal(self.p,s,self.h)
    def test_live(self):
        with self.assertRaises(ValueError):create(self.p.with_name('live'),dict(self.scope,environment='live'))
    def test_lock(self):
        with Journal(self.p,self.scope,self.h):
            with self.assertRaises(BlockingIOError):Journal(self.p,self.scope,self.h)
    def test_stale(self):
        with Journal(self.p,self.scope,self.h) as j:
            self.append(j,self.e,self.h)
            with self.assertRaises(ValueError):j.append(self.e,self.h)
    def test_duplicate(self):
        with Journal(self.p,self.scope,self.h) as j:
            h=self.append(j,self.e,self.h);n=self.p.stat().st_size
            self.assertFalse(j.append(self.e,h)['appended']);self.assertEqual(self.p.stat().st_size,n)
    def test_recover_complete(self):
        with Journal(self.p,self.scope,self.h) as j:h=self.append(j,self.e,self.h)
        with self.assertRaises(ValueError):Journal(self.p,self.scope,self.h)
        with Journal(self.p,self.scope,self.h,reviewed_successor=h) as j:
            self.assertTrue(j.recovered);self.assertEqual(j.status()['head'],h)
    def test_torn(self):
        raw=record(self.h,self.e)
        with self.p.open('ab') as f:f.write(raw[:-1])
        before=self.p.read_bytes()
        with self.assertRaises(ValueError):Journal(self.p,self.scope,self.h,reviewed_successor=pin(dict(prev=self.h,event=self.e)))
        self.assertEqual(self.p.read_bytes(),before)
    def test_extra_tail(self):
        with Journal(self.p,self.scope,self.h) as j:
            h=self.append(j,self.e,self.h);self.append(j,dict(seq=2,order_id=1,kind='ACK_ACCEPT'),h)
        with self.assertRaises(ValueError):Journal(self.p,self.scope,self.h,reviewed_successor=h)
    def test_wrong_successor(self):
        with Journal(self.p,self.scope,self.h) as j:self.append(self.e,self.h)
        with self.assertRaises(ValueError):Journal(self.p,self.scope,self.h,reviewed_successor='f'*64)
    def test_missing_successor(self):
        with self.assertRaises(ValueError):Journal(self.p,self.scope,self.h,reviewed_successor='f'*64)
    def test_poison_sync(self):
        with Journal(self.p,self.scope,self.h) as j:
            with patch('scoped_execution_journal.os.fsync',side_effect=OSError('injected')):
                with self.assertRaises(OSError):j.append(self.e,self.h)
            with self.assertRaises(ValueError):j.status()
        h=pin(dict(prev=self.h,event=self.e))
        with Journal(self.p,self.scope,self.h,reviewed_successor=h) as j:self.assertTrue(j.recovered)
    def test_process_exit(self):
        code='import os,json,sys;from scoped_execution_journal import Journal;j=Journal(sys.argv[1],json.loads(sys.argv[2]),sys.argv[3]);j.append(json.loads(sys.argv[4]),sys.argv[3]);os._exit(23)'
        r=subprocess.run([sys.executable,'-c',code,str(self.p),json.dumps(self.scope),self.h,json.dumps(self.e)])
        self.assertEqual(r.returncode,23)
        with Journal(self.p,self.scope,self.h,reviewed_successor=pin(dict(prev=self.h,event=self.e))) as j:self.assertTrue(j.recovered)
    def test_changed_size(self):
        with Journal(self.p,self.scope,self.h) as j:
            with self.p.open('ab') as f:f.write(b'x')
            with self.assertRaises(ValueError):j.append(self.e,self.h)

if __name__=='__main__':unittest.main()
