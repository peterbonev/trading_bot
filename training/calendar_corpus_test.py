import struct
import unittest
from calendar_corpus import *


def fixture(closure=False):
    dep, t, cid = 24000, 38400, 17
    sessions = ((dep, t),)
    if closure:
        t = 41280
        sessions = ((dep, 31200), (34080, t))
    cal = Calendar(cid, dep, t, sessions)
    b = bytearray(WIRE_BYTES)
    struct.pack_into('<8s5Q', b, 0, b'TBRATIO2', t, 2, 6, 55, 1902)
    for i, step in enumerate(FRAMES):
        struct.pack_into('<Qd', b, 48+448*i, 1, (t % step)/step)
    counts = [14400//step for step in FRAMES]
    m = (cid, dep, 7200 if closure else 14400, int(closure), 0,
         34081 if closure else 0, 2880 if closure else 0, 12.5 if closure else 0.,
         *counts, *FRAMES)
    struct.pack_into('<7Qd12Q', b, BASE_BYTES, *m)
    return bytes(b), cal


P = Provenance('a'*64, 'b'*64, 'XAU/USD', 'fixture', 'midpoint')


class TestCalendarCorpus(unittest.TestCase):
    def test_schema(self):
        b, cal = fixture()
        p, _ = admit(b, cal, P)
        self.assertEqual((len(p.ratios), len(p.masks), len(p.trailing), len(p.calendar)), (330,6,1902,20))
        self.assertEqual(p.schema, SCHEMA)
        for n in range(len(b)):
            with self.assertRaises(ValueError): decode(b[:n])
        v1 = b'TBRATIO1'+b[8:BASE_BYTES]
        with self.assertRaises(ValueError): decode(v1)

    def test_bad_values(self):
        b, cal = fixture()
        for offset, fmt, value in [(16,'Q',1),(48,'Q',1<<55),(64,'d',1.),(64,'d',-0.),
                                    (64,'d',float('nan')),(2752,'d',-1.),
                                    (BASE_BYTES,'Q',0),(BASE_BYTES+16,'Q',240),
                                    (BASE_BYTES+56,'d',-0.),(BASE_BYTES+112,'Q',2)]:
            bad = bytearray(b); struct.pack_into('<'+fmt,bad,offset,value)
            with self.assertRaises(ValueError): decode(bytes(bad))
        with self.assertRaises(ValueError): admit(b, Calendar(18,cal.start,cal.end,cal.sessions), P)

    def test_closure(self):
        b, cal = fixture(True)
        p, _ = admit(b, cal, P)
        self.assertEqual(p.calendar[6:8], (2880,12.5))
        bars = [Bar(k+1, 1.,1.,1.,1.) for a,z in cal.sessions for k in range(a,z)]
        _, _, report = admit_observed(b,cal,P,bars)
        self.assertEqual(report,dict(expected=14400,observed=14400,missing_open=0,closed=2880,last_contiguous=7200,complete=True))
        with self.assertRaises(ValueError): admit_observed(b,cal,P,bars[1:])
        with self.assertRaises(ValueError): admit(b,Calendar(17,cal.start,cal.end,((cal.start,cal.end),)),P)

    def test_ticks(self):
        cal = Calendar(17,10,18,((10,13),(15,18)))
        ns = 60_000_000_000
        ticks = [(10*ns,2),(10*ns,3),(10*ns+1,1),(11*ns,4),(15*ns,8),(17*ns,7)]
        bars = list(tick_bars(ticks,cal,10,18))
        self.assertEqual(bars,[Bar(11,2,3,1,1),Bar(12,4,4,4,4),Bar(16,8,8,8,8),Bar(18,7,7,7,7)])
        self.assertEqual(coverage(bars,cal,10,18),dict(expected=6,observed=4,missing_open=2,closed=2,last_contiguous=1,complete=False))
        self.assertEqual(list(tick_bars([],cal,10,18)),[])
        for bad in [[(13*ns,1)],[(18*ns,1)],[(11*ns,1),(10*ns,1)],[(10*ns,float('inf'))],[(10*ns,0)]]:
            with self.assertRaises(ValueError): list(tick_bars(bad,cal,10,18))
        with self.assertRaises(ValueError): coverage([bars[0],bars[0]],cal,10,18)

    def test_provenance(self):
        with self.assertRaises(ValueError): Provenance('a','b'*64,'X','feed','bid')
        with self.assertRaises(ValueError): Provenance('a'*64,'b'*64,'X','feed','last')
        with self.assertRaises(ValueError): Calendar(1,10,20,((10,15),(14,20)))
        with self.assertRaises(ValueError): admit(*fixture(),None)

if __name__ == '__main__': unittest.main()
