import unittest,copy
from r153.status import StatusObserver,compare_fixture
from protection import Position

def sample():
    c=StatusObserver()
    for x in (b'BEGIN F 1\n',b'BEGIN T 2\n',b'U2 2 3 USD 10000000000 9500000000 100 1000\n',b'U3 2 4 EUR/USD -100000000000 110000000 1001\n',b'AI 1 3 EUR/USD 1 1002\n',b'W 1 4 EUR/USD 20261130-12:00:00.000 110000000 110002000 1003\n',b'ER 2 5 6f 6531 EUR/USD 2 1 100000000000 50000000000 110000000 - 1004\n'):c.push(x)
    return c
def expected():
    return dict(kind='R153_SYNTHETIC_EXPECTATION1',feed_epoch=1,trade_epoch=2,
        account=dict(currency='USD',equity=10000000000,margin=9500000000,leverage=100),
        exposures={'EUR/USD':dict(amount=-100000000000,price=110000000)},
        orders={'6f':dict(pair='EUR/USD',status='2',side='1',cumulative=100000000000,leaves=50000000000,average=110000000,retry='-',state='PARTIAL')},
        instrument_status={'EUR/USD':dict(status='1')},execution_enabled=False)
class Tests(unittest.TestCase):
    def test_exact(self):
        r=compare_fixture(sample().snapshot(1005),expected());self.assertTrue(r['fixture_match']);self.assertFalse(r['inventory_complete']);self.assertFalse(r['execution_enabled'])
    def test_missing(self):
        c=sample();c.portfolio.exposures.clear();r=compare_fixture(c.snapshot(1005),expected())
        self.assertIn('exposures:MISSING:EUR/USD',r['differences'])
    def test_unexpected(self):
        c=sample();c.push(b'U3 2 6 GBP/USD 0 0 1005\n')
        self.assertIn('exposures:UNEXPECTED:GBP/USD',compare_fixture(c.snapshot(1005),expected())['differences'])
    def test_partial(self):
        c=sample();e=expected();e['orders']['6f']['leaves']=0
        self.assertIn('orders:MISMATCH:6f',compare_fixture(c.snapshot(1005),e)['differences'])
    def test_account(self):
        e=expected();e['account']['margin']=1;self.assertIn('ACCOUNT_MISMATCH',compare_fixture(sample().snapshot(1005),e)['differences'])
    def test_wrong_epoch(self):
        with self.assertRaises(ValueError):compare_fixture(sample().snapshot(1005),dict(expected(),trade_epoch=3))
    def test_unknown_status(self):
        c=StatusObserver();c.push(b'BEGIN F 1\n')
        with self.assertRaises(ValueError):c.push(b'W 1 4 EUR/USD 20261130-12:00:00.000 110000000 110002000 1003\n')
        self.assertTrue(c.held)
    def test_restriction(self):
        c=sample();q=c.quotes[-1]
        c.o.register_fixture(Position(q.epoch,q.symbol,-100000000000,q.at,q.at+120000,110100000,109800000,109900000,110050000,'SHORT_B',2))
        c.push(b'AI 1 5 EUR/USD 2 1005\n')
        self.assertNotIn('EUR/USD',c.books);self.assertNotIn('EUR/USD',c.o.streams)
        self.assertEqual(c.alerts[-1]['reason'],'HOLD_UNKNOWN');self.assertIn('EUR/USD',c.portfolio.exposures)
        c.push(b'AI 1 6 EUR/USD 1 1006\n');self.assertNotIn('EUR/USD',c.books)
        c.push(b'W 1 7 EUR/USD 20261130-12:00:01.000 110000000 110002000 1007\n')
        self.assertEqual(c.books['EUR/USD']['sequence'],7);self.assertFalse(c.o.positions)
    def test_restricted_quote(self):
        c=sample();c.push(b'AI 1 5 EUR/USD 2 1005\n')
        with self.assertRaises(ValueError):c.push(b'W 1 6 EUR/USD 20261130-12:00:01.000 110000000 110002000 1006\n')
        self.assertTrue(c.held)
    def test_invalid(self):
        for x in (b'AI 2 5 EUR/USD 1 1005\n',b'AI 1 4 EUR/USD 1 1005\n',b'AI 1 5 EUR/USD 3 1005\n',b'AI 1 5 EUR/USD 1 999\n'):
            c=sample()
            with self.assertRaises(ValueError):c.push(x)
            self.assertFalse(c.status);self.assertFalse(c.books)
    def test_end(self):
        c=sample();c.push(b'END T 2 CONTROLLED\n')
        self.assertFalse(c.status);self.assertFalse(c.books)
        with self.assertRaises(ValueError):c.snapshot(1005)
    def test_empty_expected(self):
        e=expected();e['exposures']={};e['orders']={}
        r=compare_fixture(sample().snapshot(1005),e);self.assertFalse(r['fixture_match']);self.assertFalse(r['inventory_complete'])
if __name__=='__main__':unittest.main(verbosity=2)
