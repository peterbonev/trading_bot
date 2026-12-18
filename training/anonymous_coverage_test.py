import io
import unittest
from types import SimpleNamespace
from anonymous_stream import MAGIC, RECORD
from anonymous_coverage import audit

def stream(times):
    return io.BytesIO(MAGIC+b''.join(RECORD.pack(i,t,1.1,1.2) for i,t in enumerate(times,1)))

CAL=SimpleNamespace(identity=7,start=100,end=105,sessions=((100,102),(103,105)))
class CoverageTest(unittest.TestCase):
    def test_closure(self):
        r=audit(stream([6000000,6060000,6180000,6240000]),CAL,100,105,60000)
        self.assertTrue(r['structural_ready']);self.assertEqual(r['scheduled_closed_minutes'],1)
        self.assertEqual(r['max_open_gap_ms'],60000);self.assertFalse(r['execution_qualified'])
    def test_missing(self):
        r=audit(stream([6000000,6180000,6240000]),CAL,100,105,60000)
        self.assertFalse(r['structural_ready']);self.assertEqual(r['missing_open_minutes'],1)
        self.assertEqual(r['max_open_gap_ms'],120000)
    def test_closed(self):
        with self.assertRaises(ValueError):audit(stream([6120000]),CAL,100,105,60000)
    def test_edges(self):
        r=audit(stream([6059999,6060000,6180000,6240000]),CAL,100,105,59999)
        self.assertFalse(r['structural_ready'])
if __name__=='__main__':unittest.main()
