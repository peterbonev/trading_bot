import datetime as dt
import hashlib
import io
import lzma
import struct
import unittest
from anonymous_ticks import UTC,ms
from anonymous_stream import Archive,assemble,records

def archive(hour,offsets=(5,5)):
    t=dt.datetime(2024,1,1,hour,tzinfo=UTC)
    raw=lzma.compress(b''.join(struct.pack('>IIIff',i,120000,110000,1.,1.) for i in offsets))
    return Archive(ms(t),ms(t)+3600000,hashlib.sha256(raw).hexdigest(),raw,dict(hour_start=t,divisor=100000))

class StreamTest(unittest.TestCase):
    def test_order(self):
        s=io.BytesIO();a,b=archive(0),archive(2)
        r=assemble('dukascopy','EURUSD',[a,b],s)
        self.assertEqual(r['missing_windows'],[(a.end_ms,b.start_ms)])
        self.assertEqual(r['stream_sha256'],hashlib.sha256(s.getvalue()).hexdigest())
        s.seek(0);v=list(records(s))
        self.assertEqual([x[0] for x in v],[1,2,3,4]);self.assertEqual(v[0][1],v[1][1])
        self.assertFalse(r['execution_qualified'])
    def test_overlap(self):
        with self.assertRaises(ValueError):assemble('dukascopy','EURUSD',[archive(0),archive(0)],io.BytesIO())
    def test_reverse(self):
        with self.assertRaises(ValueError):assemble('dukascopy','EURUSD',[archive(0,(6,5))],io.BytesIO())
    def test_truncate(self):
        s=io.BytesIO();assemble('dukascopy','EURUSD',[archive(0)],s)
        with self.assertRaises(ValueError):list(records(io.BytesIO(s.getvalue()[:-1])))
    def test_sampled(self):
        with self.assertRaises(ValueError):assemble('biquote','EURUSD',[],io.BytesIO())
if __name__=='__main__':unittest.main()
