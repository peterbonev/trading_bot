import datetime as dt
import gzip
import io
import json
import lzma
import struct
import unittest
import zipfile
from anonymous_ticks import decode, ms, UTC

class TestTicks(unittest.TestCase):
    def test_bi5(self):
        t=dt.datetime(2024,1,1,tzinfo=UTC)
        raw=lzma.compress(struct.pack('>IIIff',15,2000123,2000100,1.,2.)*2,format=lzma.FORMAT_ALONE)
        rows=list(decode('dukascopy',raw,symbol='XAUUSD',hour_start=t,divisor=1000))
        self.assertEqual([(x.timestamp_ms,x.sequence,x.bid,x.ask) for x in rows],[(ms(t)+15,0,2000.1,2000.123),(ms(t)+15,1,2000.1,2000.123)])
        with self.assertRaises(ValueError):list(decode('dukascopy',raw,symbol='XAUUSD',hour_start=t))
    def test_histdata(self):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as z:z.writestr('DAT_ASCII_EURUSD_T_202407.csv','20240701 000003660,1.1,1.2,0\n')
        row=list(decode('histdata',buf.getvalue(),symbol='EURUSD'))[0]
        self.assertEqual(row.timestamp_ms,ms(dt.datetime(2024,7,1,5,0,3,660000,tzinfo=UTC)))
        with self.assertRaises(ValueError):list(decode('histdata',buf.getvalue(),symbol='GBPUSD'))
    def test_fxcm(self):
        raw=gzip.compress(b'DateTime,Bid,Ask\n2024-01-01 10:00:00.123,1.1,1.2\n')
        row=list(decode('fxcm',raw,symbol='EURUSD',fxcm_format='%Y-%m-%d %H:%M:%S.%f',fxcm_offset_minutes=0))[0]
        self.assertEqual(row.timestamp_ms,ms(dt.datetime(2024,1,1,10,0,0,123000,tzinfo=UTC)))
        with self.assertRaises(ValueError):list(decode('fxcm',raw,symbol='EURUSD'))
    def test_biquote(self):
        r={'symbol':'EURUSD','timestamp':'2024-01-01T10:00:00Z','bid':1.1,'ask':1.2,'source':'fixture'}
        rows=list(decode('biquote',json.dumps([r,r]).encode(),symbol='EURUSD'))
        self.assertTrue(all(x.sampled for x in rows));self.assertEqual(rows[1].sequence,1)
        r['ask']=1.0
        with self.assertRaises(ValueError):list(decode('biquote',json.dumps([r]).encode(),symbol='EURUSD'))
    def test_reverse(self):
        t=dt.datetime(2024,1,1,tzinfo=UTC)
        raw=lzma.compress(b''.join(struct.pack('>IIIff',m,120000,110000,1.,1.) for m in (2,1)))
        with self.assertRaises(ValueError):list(decode('dukascopy',raw,symbol='EURUSD',hour_start=t,divisor=100000))
if __name__=='__main__':unittest.main()
