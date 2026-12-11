import unittest
from r149.service import Consumer
from r149.portfolio import Portfolio
from protection import Position
class Tests(unittest.TestCase):
    def begin(self):
        c=Consumer();c.push(b'BEGIN F 1\n');c.push(b'BEGIN T 2\n')
        c.push(b'U2 2 3 USD 10000000000 9500000000 100 1000\n')
        c.push(b'U3 2 4 EUR/USD -100000000000 110000000 1001\n')
        c.push(b'W 1 4 EUR/USD 20261130-12:00:00.000 110000000 110002000 1002\n')
        return c
    def test_account(self):
        c=self.begin();a=c.portfolio.account
        self.assertEqual((a.currency,a.equity,a.margin,a.leverage),('USD',10000000000,9500000000,100))
        self.assertEqual(c.portfolio.exposures['EUR/USD'].amount,-100000000000)
    def test_partial_and_full(self):
        c=self.begin()
        c.push(b'ER 2 5 6f 6531 EUR/USD 2 1 100000000000 50000000000 110000000 - 1003\n')
        self.assertEqual(c.portfolio.orders['6f'].state,'PARTIAL')
        c.push(b'ER 2 6 6f 6532 EUR/USD 2 1 150000000000 0 110000000 - 1004\n')
        self.assertEqual(c.portfolio.orders['6f'].state,'FILLED')
        self.assertEqual(c.exposures['EUR/USD'],-100000000000) # no inferred exposure from fill
    def test_retry(self):
        c=self.begin()
        c.push(b'ER 2 5 6f 6531 EUR/USD 8 7 0 0 0 N 1003\n')
        self.assertEqual(c.portfolio.orders['6f'].state,'RETRY_UNKNOWN')
    def test_conflict(self):
        c=self.begin();c.push(b'ER 2 5 6f 6531 EUR/USD 2 1 100000000000 50000000000 110000000 - 1003\n')
        with self.assertRaises(ValueError):c.push(b'ER 2 6 6f 6531 EUR/USD 2 1 100000000000 50000000000 110000000 - 1004\n')
        self.assertFalse(c.portfolio.orders);self.assertIsNone(c.portfolio.account)
    def test_regression(self):
        c=self.begin();c.push(b'ER 2 5 6f 6531 EUR/USD 2 1 100000000000 50000000000 110000000 - 1003\n')
        with self.assertRaises(ValueError):c.push(b'ER 2 6 6f 6532 EUR/USD 2 1 90000000000 60000000000 110000000 - 1004\n')
    def test_bad(self):
        for f in (b'U2 2 5 usd 100 100 100 1003\n',b'U3 2 5 EUR/USD -100 0 1003\n',b'ER 2 5 z 6531 EUR/USD 2 1 1 0 1 - 1003\n',b'U2 2 5 USD 100 100 100 999\n'):
            c=self.begin()
            with self.assertRaises(ValueError):c.push(f)
            self.assertTrue(c.held)
    def plan(self,c):
        q=c.quotes[-1]
        c.o.register_fixture(Position(q.epoch,q.symbol,-100000000000,q.at,q.at+120000,110100000,109800000,109900000,110050000,'SHORT_B',2))
    def test_protective_event(self):
        c=self.begin();self.plan(c)
        c.push(b'W 1 5 EUR/USD 20261130-12:00:01.000 110100000 110102000 1003\n')
        self.assertEqual(c.alerts[-1]['reason'],'STOP_BREACHED')
        self.assertFalse(c.alerts[-1]['execution_enabled'])
    def test_stale_evidence(self):
        c=self.begin();self.plan(c)
        c.push(b'W 1 5 EUR/USD 20261130-12:00:01.000 110100000 110102000 7000\n')
        self.assertEqual(c.alerts[-1]['reason'],'HOLD_UNKNOWN')
    def test_flat(self):
        c=self.begin();self.plan(c)
        c.push(b'U3 2 5 EUR/USD 0 0 1003\n')
        self.assertEqual(c.alerts[-1]['reason'],'FLAT_OBSERVED')
        c.push(b'W 1 5 EUR/USD 20261130-12:00:01.000 110000000 110002000 1004\n')
        self.assertFalse(c.o.positions)
    def test_changed_exposure(self):
        c=self.begin();self.plan(c)
        c.push(b'U3 2 5 EUR/USD -200000000000 110000000 1003\n')
        self.assertEqual(c.alerts[-1]['reason'],'HOLD_UNKNOWN')
        c.push(b'W 1 5 EUR/USD 20261130-12:00:01.000 110100000 110102000 1004\n')
        self.assertEqual(c.alerts[-1]['reason'],'HOLD_UNKNOWN')
    def test_teardown(self):
        c=self.begin();self.plan(c);c.push(b'END F 1 TRANSPORT_LOST\n')
        self.assertFalse(c.o.positions);self.assertIsNone(c.portfolio.account);self.assertFalse(c.exposures);self.assertEqual(c.alerts[-1]["reason"],"HOLD_UNKNOWN")
        c.push(b'END T 2 PEER_TEARDOWN\n');self.assertTrue(c.eof())
if __name__=='__main__':unittest.main(verbosity=2)
