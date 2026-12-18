import datetime as dt
import gzip
import io
import lzma
import struct
import unittest
import zipfile
from anonymous_acquisition import plan, REGISTRY
from anonymous_ticks import UTC, EST, ms
from anonymous_stream import records
from calendar_corpus import Calendar
from provider_corpus import qualify, canonical, sha

class ProviderCorpusTest(unittest.TestCase):
    def fixture(self,provider):
        day='2024-01-01';symbol='EURUSD'
        p=dict(start=day,end=day,kind='tick',interval='M1',hour=0,week=1)
        profile=dict(provider=provider,symbol=symbol,evidence_sha256='1'*64)
        if provider=='dukascopy':
            start=dt.datetime(2024,1,1,tzinfo=UTC)
            profile['divisor']=100000
            raw=lzma.compress(struct.pack('>IIIff',10,100002,100000,1.,1.)+
                              struct.pack('>IIIff',10,100003,100001,1.,1.)+
                              struct.pack('>IIIff',60010,100004,100002,1.,1.))
        elif provider=='histdata':
            start=dt.datetime(2024,1,1,tzinfo=EST)
            profile['clock']='UTC-05:00-fixed'
            z=io.BytesIO()
            with zipfile.ZipFile(z,'w') as f:
                f.writestr('DAT_ASCII_EURUSD_T_202401.csv',
                  '20240101 000000010,1.00000,1.00002,0\n20240101 000000010,1.00001,1.00003,0\n20240101 000100010,1.00002,1.00004,0\n')
            raw=z.getvalue()
        else:
            start=dt.datetime(2024,1,1,tzinfo=UTC)
            profile.update(format='%Y-%m-%d %H:%M:%S.%f',offset_minutes=0,week_convention='ISO-MONDAY')
            raw=gzip.compress(b'Datetime,Bid,Ask\n2024-01-01 00:00:00.010,1.00000,1.00002\n2024-01-01 00:00:00.010,1.00001,1.00003\n2024-01-01 00:01:00.010,1.00002,1.00004\n')
        t=ms(start)//60000
        # Synthetic, not a claim about actual provider holiday calendars.
        cal=Calendar(7,t,t+1440,((t,t+2),))
        r=dict(provider=provider,symbol=symbol,lineage=REGISTRY[provider]['lineage'],
               bytes=len(raw),sha256=sha(raw),request=plan(provider,symbol,**p),
               retrieved_ns=1,parameters=p)
        args=dict(provider=provider,symbol=symbol,profile=profile,profile_sha256=sha(canonical(profile)),
                  calendar=cal,calendar_sha256=sha(canonical(dict(identity=7,start=t,end=t+1440,sessions=cal.sessions))),
                  calendar_evidence_sha256='2'*64,start=t,end=t+1440,max_gap_ms=60000,
                  basis='midpoint',min_calendar_days=1)
        return r,raw,args
    def run_fixture(self,provider,modify=None):
        r,raw,args=self.fixture(provider)
        if modify:r,raw,args=modify(r,raw,args)
        out=io.BytesIO()
        report=qualify([(r,raw,sha(canonical(r)))],out,**args)
        return report,out.getvalue()
    def test_three_providers(self):
        for p in ('dukascopy','histdata','fxcm'):
            with self.subTest(p=p):
                report,raw=self.run_fixture(p)
                self.assertEqual(report['status'],'STRUCTURAL_PASS')
                self.assertFalse(report['execution_qualified'])
                rows=list(records(io.BytesIO(raw)))
                self.assertEqual(len(rows),3)
                self.assertEqual(rows[0][1],rows[1][1])
                self.assertEqual(report['stream']['stream_sha256'],sha(raw))
    def test_duration_hold(self):
        def change(r,raw,a):a['min_calendar_days']=120;return r,raw,a
        report,raw=self.run_fixture('dukascopy',change)
        self.assertIn('DURATION_HOLD',report['blockers'])
        self.assertEqual(raw,b'')
    def test_gap_hold(self):
        def change(r,raw,a):a['max_gap_ms']=59999;return r,raw,a
        report,raw=self.run_fixture('fxcm',change)
        self.assertIn('OPEN_COVERAGE_HOLD',report['blockers'])
        self.assertEqual(raw,b'')
    def test_tampering(self):
        for field in ('request','sha256','lineage'):
            def change(r,raw,a):r[field]='wrong';return r,raw,a
            with self.assertRaises(ValueError):self.run_fixture('histdata',change)
    def test_profile_and_calendar_pins(self):
        for field in ('profile_sha256','calendar_sha256'):
            def change(r,raw,a):a[field]='0'*64;return r,raw,a
            with self.assertRaises(ValueError):self.run_fixture('dukascopy',change)

if __name__=='__main__':unittest.main()
