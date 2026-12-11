import tempfile,unittest,os,copy
from r152.audit import Observer,Ledger,review
def fixture():
    c=Observer()
    for line in (b'BEGIN F 1\n',b'BEGIN T 2\n',b'U2 2 3 USD 10000000000 8000000000 100 1000\n',b'U3 2 4 EUR/USD 0 0 1001\n',b'W 1 4 EUR/USD 20261130-12:00:00.000 110000000 110002000 1002\n'):c.push(line)
    q=c.quotes[-1]
    d=dict(epoch=1,symbol=q.symbol,sequence=q.sequence,signal_ms=q.at,quote_ms=q.at,bid=q.bid,ask=q.ask,receipt_ms=1002,decision_ms=1003,reason='SHADOW_PLAN',plan={'execution_enabled':False,'signal_ms':q.at,'quote_ms':q.at},execution_enabled=False)
    return c,d
class Tests(unittest.TestCase):
    def setUp(self):
        self.c,self.d=fixture();self.s=self.c.snapshot(1003)
    def test_snapshot(self):
        self.assertEqual(self.s['account']['equity'],10000000000)
        self.assertEqual(self.s['exposures']['EUR/USD']['amount'],0)
        self.assertFalse(self.s['inventory_complete'])
        r=review(self.s,self.d);self.assertTrue(r['observation_checks_pass']);self.assertEqual(r['risk_admission'],'HOLD')
    def test_changed_quote(self):
        self.c.push(b'W 1 5 EUR/USD 20261130-12:00:01.000 110001000 110003000 1004\n')
        self.assertIn('QUOTE_BINDING_MISMATCH',review(self.c.snapshot(1004),self.d)['blockers'])
        self.assertEqual(self.s['books']['EUR/USD']['sequence'],4)
    def test_stale(self):
        r=review(self.c.snapshot(8000),self.d)
        self.assertTrue({'QUOTE_STALE','ACCOUNT_STALE','EXPOSURE_STALE'}<=set(r['blockers']))
    def test_active(self):
        self.c.push(b'ER 2 5 6f 6531 EUR/USD 2 1 100000000000 50000000000 110000000 - 1004\n')
        self.assertIn('ACTIVE_OR_UNKNOWN_ORDER',review(self.c.snapshot(1004),self.d)['blockers'])
    def test_missing(self):
        self.c.portfolio.exposures.clear();self.c.portfolio.account=None
        r=review(self.c.snapshot(1003),self.d)
        self.assertIn('SYMBOL_EXPOSURE_UNKNOWN',r['blockers']);self.assertIn('ACCOUNT_UNKNOWN',r['blockers'])
    def test_end(self):
        self.c.push(b'END F 1 TRANSPORT_LOST\n')
        self.assertFalse(self.c.books)
        with self.assertRaises(ValueError):self.c.snapshot(1003)
    def test_clock(self):
        with self.assertRaises(ValueError):self.c.snapshot(999)
        d=dict(self.d,decision_ms=1004)
        self.assertIn('DECISION_CLOCK_MISMATCH',review(self.s,d)['blockers'])
    def test_disabled(self):
        with self.assertRaises(ValueError):review(self.s,dict(self.d,execution_enabled=True))
    def test_atomic_reopen(self):
        with tempfile.TemporaryDirectory() as t:
            l=Ledger(t);k,new=l.record(self.s,self.d);self.assertTrue(new);l.close()
            l=Ledger(t);self.assertEqual(l.record(self.s,self.d),(k,False))
            self.assertEqual(l.read(k)['snapshot'],self.s);l.close()
    def test_collision(self):
        with tempfile.TemporaryDirectory() as t:
            l=Ledger(t);k,_=l.record(self.s,self.d)
            with self.assertRaises(ValueError):l.record(self.s,dict(self.d,reason='CHANGED'))
            self.assertEqual(l.read(k)['decision'],self.d);l.close()
    def test_corruption(self):
        with tempfile.TemporaryDirectory() as t:
            l=Ledger(t);k,_=l.record(self.s,self.d)
            l.db.execute('UPDATE reviews SET payload=? WHERE id=?',(b'{}',k))
            with self.assertRaises(ValueError):l.read(k)
            l.close()
    def test_nested_plan(self):
        d=copy.deepcopy(self.d);d['plan']['execution_enabled']=True
        self.assertIn('PLAN_BINDING_MISMATCH',review(self.s,d)['blockers'])
    def test_crash_reopen(self):
        with tempfile.TemporaryDirectory() as t:
            pid=os.fork()
            if pid==0:
                try:
                    l=Ledger(t);l.record(self.s,self.d);os._exit(0)
                except BaseException:os._exit(2)
            _,status=os.waitpid(pid,0);self.assertEqual(status,0)
            l=Ledger(t);k,new=l.record(self.s,self.d)
            self.assertFalse(new);self.assertEqual(l.read(k)['decision'],self.d);l.close()
    def test_snapshot_native_valuation(self):
        import subprocess
        binary=os.environ.get('R152_VALUATION')
        if not binary:self.skipTest('native fixture unavailable')
        self.c.push(b'U3 2 5 EUR/USD 100000000000 110000000 1004\n')
        self.c.push(b'U3 2 6 GBP/USD -100000000000 125000000 1005\n')
        self.c.push(b'W 1 5 GBP/USD 20261130-12:00:00.001 125000000 125002000 1006\n')
        s=self.c.snapshot(1006)
        def run(snapshot):
            lines=[f"OBSERVED_ONLY {snapshot['captured_ms']} {len(snapshot['exposures'])}"]
            for symbol,e in snapshot['exposures'].items():
                b=snapshot['books'].get(symbol,{})
                lines.append(' '.join(map(str,(symbol,e['amount'],b.get('bid',0),b.get('ask',0),b.get('receipt',-1),e['receipt']))))
            return subprocess.run([binary],input='\n'.join(lines)+'\n',text=True,capture_output=True,timeout=5)
        r=run(s);self.assertEqual(r.returncode,0,r.stdout)
        self.assertIn('OBSERVED_GROSS_FIXED 235004000000',r.stdout)
        self.assertIn('INVENTORY_COMPLETE false',r.stdout)
        self.assertIn('EXECUTION_ENABLED false',r.stdout)
        del s['books']['GBP/USD'];self.assertEqual(run(s).returncode,2)
        print('OBSERVED_SNAPSHOT_TO_NATIVE_VALUATION_PASS',flush=True)
    def test_private(self):
        with tempfile.TemporaryDirectory() as t:
            os.chmod(t,0o755)
            with self.assertRaises(ValueError):Ledger(t)
if __name__=='__main__':unittest.main(verbosity=2)
