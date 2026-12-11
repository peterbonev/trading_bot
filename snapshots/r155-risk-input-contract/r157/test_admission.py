import fcntl
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from r155.handoff import digest
from r155.test_handoff import fixture
from r157.admission import run,BINDING,BLOCKERS

BINARY=os.environ['R156_BINARY']

def fields(**kw):
    return ''.join(f'{k[1:]}={len(v.encode())}:{v};' for k,v in kw.items())

def event(kind,seq,**kw):return fields(t35=kind,t34=str(seq),**kw)

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.j,self.a,self.o=[Path(self.tmp.name)/n for n in ('journal','archive','out')]
        for p in (self.j,self.a,self.o):p.mkdir(mode=0o700)
        (self.j/'writer.lock').touch(mode=0o600)
        self.s,self.d=fixture()
        self.write_archive()
        with self.db() as db:
            db.executescript('''CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
            CREATE TABLE epochs(id INTEGER PRIMARY KEY AUTOINCREMENT,channel TEXT NOT NULL);
            CREATE TABLE events(epoch INTEGER NOT NULL REFERENCES epochs(id),seq INTEGER NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL,PRIMARY KEY(epoch,seq));
            CREATE TABLE intents(id TEXT PRIMARY KEY,epoch INTEGER NOT NULL REFERENCES epochs(id),kind TEXT NOT NULL,payload TEXT NOT NULL);
            CREATE TABLE receipts(id TEXT PRIMARY KEY REFERENCES intents(id),evidence TEXT NOT NULL);
            CREATE TABLE accepted_books(epoch INTEGER,seq INTEGER,PRIMARY KEY(epoch,seq),FOREIGN KEY(epoch,seq) REFERENCES events(epoch,seq));
            CREATE TABLE epoch_end(epoch INTEGER PRIMARY KEY REFERENCES epochs(id),reason TEXT NOT NULL);''')
            db.execute("INSERT INTO meta VALUES('binding',?)",(BINDING,));db.executemany('INSERT INTO epochs VALUES(?,?)',[(1,'F'),(2,'T')]);db.executemany('INSERT INTO epoch_end VALUES(?,?)',[(1,'CONTROLLED'),(2,'CONTROLLED')])
            rows=[(1,3,'AI',event('AI',3,t55='EUR/USD',t537='1')),
                  (1,4,'W',event('W',4,t52='19700101-00:01:00.000',t55='EUR/USD',t268='2')+'['+fields(t269='0',t270='1.10000')+']['+fields(t269='1',t270='1.10002')+']'),
                  (2,2,'U2',event('U2',2,t7004='MOCK_TRADE',t15='USD',t7005='100',t7006='80',t7007='100')),
                  (2,3,'U3',event('U3',3,t7004='MOCK_TRADE',t55='EUR/USD',t7008='0',t44='0'))]
            db.executemany('INSERT INTO events VALUES(?,?,?,?)',rows);db.execute('INSERT INTO accepted_books VALUES(1,4)')
    def db(self):
        p=self.j/'events.sqlite';p.touch(mode=0o600,exist_ok=True);return sqlite3.connect(p)
    def write_archive(self):
        p=self.a/'diagnostics.sqlite';p.touch(mode=0o600,exist_ok=True)
        s,d=self.s,self.d
        self.key=digest([s['feed_epoch'],s['trade_epoch'],d['symbol'],d['sequence'],d['signal_ms']])
        r=dict(kind='R152_REVIEW1',snapshot_sha256=digest(s),decision_sha256=digest(d),observation_checks_pass=True,blockers=BLOCKERS,risk_admission='HOLD',execution_enabled=False)
        x=dict(snapshot=s,decision=d,review=r);body=json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode('ascii')
        with closing(sqlite3.connect(p)) as db:
            db.execute('CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY,payload BLOB NOT NULL,sha TEXT NOT NULL)')
            db.execute('INSERT OR REPLACE INTO reviews VALUES(?,?,?)',(self.key,body,digest(x)));db.commit()
    def go(self,**kw):
        r=run(self.j,self.a,self.o,self.key,**(dict(binary=BINARY,cap=100000000000)|kw));self.assertFalse(r['execution_enabled']);self.assertEqual(r['admission'],'HOLD');return r
    def reject(self,why):
        r=self.go();self.assertFalse(r['persisted']);self.assertEqual(r['reason'],why);self.assertFalse((self.o/'risk-diagnostics.sqlite').exists())
    def mutate(self,sql,args=()):
        with closing(self.db()) as db:db.execute(sql,args);db.commit()
    def test_persist_replay_and_conflict(self):
        r=self.go();self.assertTrue(r['persisted'],r);self.assertTrue(r['new']);self.assertEqual(r['risk']['planned_loss'],122000000);self.assertEqual(r['unresolved'],0)
        self.assertFalse(self.go()['new']);self.assertEqual(self.go(cap=200000000000)['reason'],'DIAGNOSTIC_CONFLICT')
        with closing(sqlite3.connect(self.o/'risk-diagnostics.sqlite')) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM diagnostics').fetchone()[0],1)
        with closing(self.db()) as db:self.assertEqual(db.execute('SELECT COUNT(*) FROM intents').fetchone()[0],0)
    def test_unresolved(self):
        self.mutate("INSERT INTO intents VALUES('old',2,'D','fixture')");self.reject('UNRESOLVED_COMMANDS')
    def test_busy(self):
        with (self.j/'writer.lock').open('rb') as fd:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB);self.reject('BlockingIOError')
    def test_account_mutation(self):
        self.s['account']['equity']+=1;self.write_archive();self.reject('ACCOUNT_MISMATCH')
    def test_exposure_mutation(self):
        self.s['exposures']['EUR/USD']['amount']=1;self.write_archive();self.reject('EXPOSURE_MISMATCH')
    def test_quote_mutation(self):
        self.s['books']['EUR/USD']['bid']+=1;self.d['bid']+=1;self.write_archive();self.reject('BOOK_MISMATCH')
    def test_book_marker(self):
        self.mutate('DELETE FROM accepted_books');self.reject('BOOK_NOT_ACCEPTED')
    def test_unclean(self):
        self.mutate("UPDATE epoch_end SET reason='TRANSPORT_LOST' WHERE epoch=1");self.reject('UNCLEAN_EPOCH')
    def test_open_epoch(self):
        self.mutate('DELETE FROM epoch_end WHERE epoch=2');self.reject('UNFINISHED_EPOCH')
    def test_newer_epoch(self):
        self.mutate("INSERT INTO epochs VALUES(3,'F')");self.reject('EPOCH_MISMATCH')
    def test_wrong_binding(self):
        self.mutate("UPDATE meta SET v='OTHER'");self.reject('MOCK_BINDING')
    def test_corrupt_archive(self):
        with closing(sqlite3.connect(self.a/'diagnostics.sqlite')) as db:db.execute("UPDATE reviews SET sha='bad'");db.commit()
        self.reject('REVIEW_DIGEST')
    def test_binary_failure(self):
        r=self.go(binary='/bin/true');self.assertFalse(r['persisted']);self.assertFalse((self.o/'risk-diagnostics.sqlite').exists());self.assertTrue(self.go()['persisted'])
    def test_risk_veto_persisted(self):
        self.d['plan']['factor_bp']=5000;self.write_archive();r=self.go();self.assertTrue(r['persisted'],r);self.assertFalse(r['risk']['math_pass']);self.assertEqual(r['risk']['quantity'],0)
    def test_no_source_changes(self):
        paths=[self.j/'events.sqlite',self.a/'diagnostics.sqlite'];before=[p.read_bytes() for p in paths];self.assertTrue(self.go()['persisted']);self.assertEqual([p.read_bytes() for p in paths],before)

if __name__=='__main__':unittest.main(verbosity=2)
