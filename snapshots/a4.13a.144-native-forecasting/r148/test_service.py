import unittest
from r148.service import Consumer,run
import tempfile,os
from pathlib import Path
class Tests(unittest.TestCase):
    def begin(self):
        c=Consumer();c.push(b'BEGIN F 1\n');c.push(b'BEGIN T 2\n');return c
    def test_normal(self):
        c=self.begin();c.push(b'W 1 4 EUR/USD 20261130-12:00:00.000 110000000 110002000\n')
        c.push(b'W 1 6 EUR/USD 20261130-12:01:00.000 110001000 110003000\n')
        c.push(b'U2 2 3\n');c.push(b'U3 2 4 EUR/USD -100000000000\n')
        self.assertEqual(c.candles,1);self.assertEqual(c.exposures['EUR/USD'],-100000000000)
        c.push(b'END F 1 TRANSPORT_LOST\n');self.assertFalse(c.exposures);self.assertFalse(c.o.streams)
        c.push(b'END T 2 PEER_TEARDOWN\n');self.assertTrue(c.eof());self.assertFalse(c.o.streams)
    def test_bad(self):
        for frame in (b'BEGIN F 3\n',b'BEGIN T 1\n',b'END F 2 CONTROLLED\n',b'W 9 2 EUR/USD 20261130-12:00:00 1 2\n',b'W 1 2 EUR/USD 20261130-12:00:00 2 1\n',b'U3 2 3 EUR/USD broken\n',b'D 1 2\n',b'W',b'a'*482+b'\n'):
            c=self.begin()
            with self.assertRaises((ValueError,UnicodeError)):c.push(frame)
            self.assertTrue(c.held);self.assertFalse(c.eof())
    def test_duplicate(self):
        c=self.begin();c.push(b'U2 2 1\n')
        with self.assertRaises(ValueError):c.push(b'U2 2 1\n')
    def test_truncated_cycle(self):
        c=self.begin();c.push(b'U2 2 1\n');self.assertFalse(c.eof());self.assertFalse(c.account_seen)
    def test_after_end(self):
        c=self.begin();c.push(b'END F 1 CONTROLLED\n')
        with self.assertRaises(ValueError):c.push(b'U2 2 1\n')
    def test_process_eof(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'fixture';p.write_text('#!/usr/bin/env python3\nimport os,sys\nos.write(int(sys.argv[2]),b"BEGIN F 1\\n")\n')
            p.chmod(0o700)
            result,c,clean=run(p,'ignored',timeout=5)
            self.assertEqual(result.returncode,2);self.assertFalse(clean);self.assertFalse(c.o.streams)
    def test_session_order(self):
        c=Consumer();c.push(b'BEGIN T 1\n');c.push(b'BEGIN F 2\n')
        c.push(b'END T 1 CONTROLLED\n');c.push(b'END F 2 CONTROLLED\n');self.assertTrue(c.eof())
if __name__=='__main__':unittest.main(verbosity=2)
