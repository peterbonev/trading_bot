import tempfile
import unittest
from pathlib import Path
import sqlite3
import os
import json
from bridge import export,exact,timestamp

def pack(fields,groups=()):
    def enc(rows):return ''.join(f'{k}={len(str(v).encode())}:{v};' for k,v in rows)
    return enc(fields)+''.join('['+enc(g)+']' for g in groups)
def book(seq,t,bid='1.1',ask='1.10002'):
    return pack([(35,'W'),(34,seq),(52,t),(55,'EUR/USD'),(268,2)], [[(269,0),(270,bid),(271,'1000')],[(269,1),(270,ask),(271,'1000')]])
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.root=Path(self.temp.name);self.db=sqlite3.connect(self.root/'events.sqlite')
        os.chmod(self.root/'events.sqlite',0o600)
        self.db.executescript('CREATE TABLE epochs(id INTEGER,channel TEXT); CREATE TABLE events(epoch INTEGER,seq INTEGER,kind TEXT,payload TEXT); CREATE TABLE accepted_books(epoch INTEGER,seq INTEGER); INSERT INTO epochs VALUES(1,"F"),(2,"F");')
    def tearDown(self):
        self.db.close();self.temp.cleanup()
    def put(self,ep,seq,t,accepted=True,bid='1.1',ask='1.10002'):
        self.db.execute('INSERT INTO events VALUES(?,?,?,?)',(ep,seq,'W',book(seq,t,bid,ask)))
        if accepted:self.db.execute('INSERT INTO accepted_books VALUES(?,?)',(ep,seq))
        self.db.commit()
    def test_exact(self):
        self.assertEqual(exact('1.00000001'),100000001)
        for s in ('1e0','0','1.000000001','-1','99999999999999'):
            with self.assertRaises(ValueError):exact(s)
    def test_timestamp(self):
        self.assertEqual(timestamp('19700101-00:00:00.001'),1)
        with self.assertRaises(ValueError):timestamp('20261130-12:00:00.0001')
    def test_unaccepted_and_epochs(self):
        self.put(1,1,'20261130-12:00:00.000')
        self.put(1,2,'20261130-12:00:00.001',False,bid='9',ask='10')
        self.put(2,1,'20261130-12:00:01.000',bid='1.2',ask='1.20002')
        r=export(self.root,self.root/'out')
        self.assertEqual(r['observations'],2);self.assertEqual(r['epochs'],2)
        self.assertFalse(r['market_coverage_verified'])
        for ep in (1,2):
            rows=[json.loads(x) for x in (self.root/'out'/f'{ep}-EURUSD.jsonl').read_text().splitlines()]
            self.assertTrue(all(x['diagnostic_only'] and not x['coverage_claim'] for x in rows[1:]))
        self.assertNotIn('"bid":900000000',(self.root/'out'/'quotes.jsonl').read_text())
    def test_crossed(self):
        self.put(1,1,'20261130-12:00:00.000',bid='2',ask='1')
        with self.assertRaises(ValueError):export(self.root,self.root/'out')
        self.assertFalse((self.root/'out'/'receipt.json').exists())
    def test_regression(self):
        self.put(1,1,'20261130-12:00:01.000');self.put(1,2,'20261130-12:00:00.000')
        with self.assertRaises(ValueError):export(self.root,self.root/'out')
    def test_no_accepted(self):
        self.put(1,1,'20261130-12:00:00.000',False)
        with self.assertRaises(ValueError):export(self.root,self.root/'out')
if __name__=='__main__':unittest.main(verbosity=2)
