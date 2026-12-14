import unittest
from ctrader_quote_state import reconstruct, tbq_bytes, ROW, MAGIC

S = [(60000, 120000)]
B = 100000
A = 100010

class StateTests(unittest.TestCase):
    def run_state(self, events, mode='observed_bbo', sessions=S, fresh=60000, gap=60000):
        return reconstruct(events, sessions, fresh, gap, 5, mode)
    def test_observed(self):
        q,r=self.run_state([(60000,B,A),(90000,B+1,A+1)])
        self.assertEqual(len(q),2)
        self.assertFalse(r['execution_qualified'])
        raw=tbq_bytes(q)
        self.assertEqual(raw[:8],MAGIC)
        self.assertEqual(ROW.unpack_from(raw,8),(1,60000,1.,1.0001))
    def test_reconstruct(self):
        q,r=self.run_state([(60000,B,None),(60001,None,A),(90000,B+1,None)],'independent_sides')
        self.assertEqual(q[0],(60001,B,A,60000,60001))
        self.assertFalse(r['admission_ready'])
    def test_tie(self):
        with self.assertRaises(ValueError):self.run_state([(60000,B,None),(60000,None,A)],'independent_sides')
    def test_stale(self):
        with self.assertRaises(ValueError):self.run_state([(60000,B,None),(60001,None,A),(90000,B,None)],'independent_sides',fresh=10000)
    def test_crossed(self):
        with self.assertRaises(ValueError):self.run_state([(60000,A,B)])
    def test_partial(self):
        with self.assertRaises(ValueError):self.run_state([(60000,B,None)])
    def test_closed(self):
        with self.assertRaises(ValueError):self.run_state([(59999,B,A)])
    def test_gap(self):
        with self.assertRaises(ValueError):self.run_state([(60000,B,A),(90000,B,A)],gap=20000)
    def test_no_session_carry(self):
        with self.assertRaises(ValueError):self.run_state([(60000,B,None),(60001,None,A),(180000,B,None)],'independent_sides',[(60000,120000),(180000,240000)])
    def test_101_hours(self):
        start=3600000;end=start+101*3600000
        q,r=self.run_state(((t,B,A) for t in range(start,end,60000)),sessions=[(start,end)])
        self.assertEqual(r['paired_h1'],101)
        self.assertEqual(len(q),6060)

if __name__=='__main__':unittest.main()
