import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from r157.test_admission import fields, event
from r157.admission import BINDING
from r158.lifecycle import inspect

S=100000000

def account(n,equity='100',margin='80'):
    return n,'U2',event('U2',n,t7004='MOCK_TRADE',t15='USD',t7005='100',t7006=margin,t7007=equity)

def exposure(n,qty,price='1.1'):
    return n,'U3',event('U3',n,t7004='MOCK_TRADE',t55='EUR/USD',t7008=str(qty),t44=price)

def order(n,oid,eid,side,status,cum,leaves,qty=1000,avg='1.1',**extra):
    return n,'8',event('8',n,t37=oid,t17=eid,t55='EUR/USD',t54=side,t39=status,t150='I',t14=str(cum),t151=str(leaves),t38=str(qty),t6=avg,**extra)

def opening(side='1'):
    sign=1 if side=='1' else -1
    return [account(1),exposure(2,0,'0'),order(3,'a','e1',side,'A',0,1000,avg='0'),order(4,'a','e2',side,'2',400,600),exposure(5,400*sign),order(6,'a','e3',side,'2',1000,0),exposure(7,1000*sign),account(8,margin='69')]

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        (self.root/'writer.lock').touch(mode=0o600);self.file=self.root/'events.sqlite';self.file.touch(mode=0o600)
        with closing(sqlite3.connect(self.file)) as db:
            db.executescript('''CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
            CREATE TABLE epochs(id INTEGER PRIMARY KEY,channel TEXT NOT NULL);
            CREATE TABLE epoch_end(epoch INTEGER PRIMARY KEY REFERENCES epochs(id),reason TEXT NOT NULL);
            CREATE TABLE events(epoch INTEGER NOT NULL REFERENCES epochs(id),seq INTEGER NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(epoch,seq));
            CREATE TABLE intents(id TEXT PRIMARY KEY,epoch INTEGER NOT NULL REFERENCES epochs(id),kind TEXT NOT NULL,payload TEXT NOT NULL);
            CREATE TABLE receipts(id TEXT PRIMARY KEY REFERENCES intents(id),evidence TEXT NOT NULL);''')
            db.execute("INSERT INTO meta VALUES('binding',?)",(BINDING,));db.commit()
    def epoch(self,rows,ep=1,end='CONTROLLED'):
        with closing(sqlite3.connect(self.file)) as db:
            db.execute('INSERT INTO epochs VALUES(?,?)',(ep,'T'))
            if end:db.execute('INSERT INTO epoch_end VALUES(?,?)',(ep,end))
            db.executemany('INSERT INTO events VALUES(?,?,?,?)',[(ep,*r) for r in rows]);db.commit()
    def result(self):
        r=inspect(self.root);self.assertEqual(r['admission'],'HOLD');self.assertFalse(r['execution_enabled']);self.assertFalse(r['inventory_complete']);return r
    def reject(self,why):
        r=self.result();self.assertFalse(r['quantity_checks_pass']);self.assertEqual(r['reason'],why);self.assertIsNone(r['observed_positions'])
    def passed(self,q):
        r=self.result();self.assertTrue(r['quantity_checks_pass'],r);self.assertEqual(r['observed_positions']['EUR/USD']['amount'],q*S)
        for k in ('realized_pnl','commission','margin_released'):self.assertIsNone(r[k])
        return r
    def test_partial_full_long(self):
        self.epoch(opening());r=self.passed(1000);self.assertEqual(r['fill_deltas'],2);self.assertIn('NONZERO_EXPOSURE_UNQUALIFIED',r['blockers'])
    def test_partial_full_short(self):
        self.epoch(opening('2'));self.passed(-1000)
    def test_partial_close_then_full(self):
        rows=opening()+[order(9,'b','e4','2','A',0,1000,avg='0'),order(10,'b','e5','2','2',300,700),exposure(11,700),order(12,'b','e6','2','2',1000,0),exposure(13,0,'0'),account(14,'101','81')]
        self.epoch(rows);r=self.passed(0);self.assertEqual(r['fill_deltas'],4);self.assertEqual(r['observed_account']['usable_margin'],81*S)
    def test_partial_close_short(self):
        self.epoch(opening('2')+[order(9,'b','e4','1','A',0,500,500,avg='0'),order(10,'b','e5','1','2',500,0,500),exposure(11,-500),account(12)]);self.passed(-500)
    def test_cancel_remainder(self):
        self.epoch(opening()[:5]+[order(6,'a','e3','7','4',400,0),account(7)]);self.passed(400)
    def test_partial_active(self):
        self.epoch(opening()[:5]+[account(6)]);self.assertEqual(self.passed(400)['active_orders'],['a'])
    def test_missing_exposure(self):
        self.epoch([r for r in opening() if r[0]!=7]);self.reject('EXPOSURE_CONFIRMATION_MISSING')
    def test_missing_account(self):
        self.epoch(opening()[:-1]);self.reject('ACCOUNT_OR_EXPOSURE_CONFIRMATION_MISSING')
    def test_mismatch(self):
        rows=opening();rows[6]=exposure(7,999);self.epoch(rows);self.reject('EXPOSURE_MISMATCH')
    def test_fill_first_seen(self):
        self.epoch([account(1),exposure(2,0),order(3,'a','e','1','2',1000,0),exposure(4,1000),account(5)]);self.reject('ORDER_BASELINE_UNKNOWN')
    def test_reversal(self):
        self.epoch(opening()+[order(9,'b','e4','2','A',0,2000,2000,avg='0'),order(10,'b','e5','2','2',2000,0,2000)]);self.reject('REVERSAL_UNQUALIFIED')
    def test_uncertain_rejection(self):
        self.epoch(opening()[:3]+[order(4,'a','e2','1','8',0,0,avg='0',t912='N')]);self.reject('TERMINAL_UNCERTAIN')
    def test_reconnect_duplicate(self):
        self.epoch(opening(),end='TRANSPORT_LOST');self.epoch([account(1),exposure(2,1000),order(3,'a','e3','1','2',1000,0,t43='Y')],2)
        r=self.passed(1000);self.assertEqual((r['fill_deltas'],r['duplicate_reports'],r['trade_epochs']),(2,1,2))
    def test_reconnect_collision(self):
        self.epoch(opening(),end='TRANSPORT_LOST');self.epoch([account(1),exposure(2,1000),order(3,'a','e3','1','2',1000,0,avg='1.2',t43='Y')],2);self.reject('EXECUTION_COLLISION')
    def test_reconnect_changed(self):
        self.epoch(opening(),end='TRANSPORT_LOST');self.epoch([account(1),exposure(2,0)],2);self.reject('RECOVERY_BASELINE_CHANGED')
    def test_reconnect_active(self):
        self.epoch(opening()[:5]+[account(6)],end='TRANSPORT_LOST');self.epoch([account(1),exposure(2,400)],2);self.reject('ACTIVE_ORDER_ACROSS_EPOCH')
    def test_open_epoch(self):
        self.epoch(opening(),end=None);self.reject('EPOCH_UNQUALIFIED')
    def test_unresolved(self):
        self.epoch(opening());
        with closing(sqlite3.connect(self.file)) as db:db.execute("INSERT INTO intents VALUES('x',1,'D','fixture')");db.commit()
        self.assertIn('UNRESOLVED_COMMANDS',self.passed(1000)['blockers'])
    def test_source_unchanged(self):
        self.epoch(opening());before=self.file.read_bytes();self.passed(1000);self.assertEqual(self.file.read_bytes(),before)
    def test_cumulative_regression(self):
        self.epoch(opening()[:5]+[order(6,'a','e3','1','2',300,700)]);self.reject('CUMULATIVE_REGRESSION')
    def test_quantity_conservation(self):
        self.epoch(opening()[:3]+[order(4,'a','e2','1','2',400,500)]);self.reject('QUANTITY_CONSERVATION')

if __name__=='__main__':unittest.main(verbosity=2)
