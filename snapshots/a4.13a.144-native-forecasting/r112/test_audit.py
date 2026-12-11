import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from r108.coverage import M, plan, collect, calendar, audit as coverage_audit, canonical, sha
from r110.bridge import freeze
from r111.candles import build
from r112.audit import audit


def row(t,b='100.01',a='100.02',f=6):return [t//1000,b,a,'0',0,t,f,'0']


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.src=self.root/'source';self.binary=self.root/'binary';self.candles=self.root/'candles.jsonl';self.calendar=self.root/'calendar.json';self.coverage=self.root/'coverage.json'
        self.p=plan('dukascopy_mt5_demo','XAUUSD','fixture',0,10*M,2*M)
        def fetch(a,b):
            if a==8*M:raise RuntimeError('interrupted')
            if a==0:return [row(0),row(0,'100.02','100.03'),row(M),row(M+1,'0','100.02',2),row(M+2,f=2),row(M+3,f=4)]
            if a==2*M:return [row(2*M),row(3*M)]
            if a==4*M:return []
            return [row(6*M,f=2)]
        with self.assertRaises(RuntimeError):collect(self.src,self.p,fetch)
        binding=canonical(dict(kind='R109_BINDING1',plan_sha256=sha(canonical(self.p)),instrument=dict(digits=2,currency_base='XAU',currency_profit='USD')))
        (self.src/'binding.json').write_bytes(binding)
        cal=calendar(self.p,[dict(start_ms=0,end_ms=4*M,state='OPEN',source='synthetic'),dict(start_ms=4*M,end_ms=6*M,state='CLOSED',source='synthetic'),dict(start_ms=6*M,end_ms=7*M,state='OPEN',source='synthetic'),dict(start_ms=7*M,end_ms=8*M,state='UNKNOWN',source='synthetic'),dict(start_ms=8*M,end_ms=10*M,state='CLOSED',source='synthetic')])
        self.calendar.write_bytes(canonical(cal));self.cal_sha=sha(canonical(cal))
        cov=canonical(coverage_audit(self.src,self.p,cal,self.cal_sha));self.coverage.write_bytes(cov)
        self.binary_sha=freeze(self.src,self.binary,sha(binding),self.coverage,sha(cov))['manifest_sha256']
        self.candle_sha=build(self.binary,self.binary_sha,self.candles)['sha256']
    def tearDown(self):self.tmp.cleanup()
    def check(self,age=1000):return audit(self.binary,self.binary_sha,self.candles,self.candle_sha,self.calendar,self.cal_sha,self.coverage,age)
    def mutate(self,change):
        records=[json.loads(line) for line in self.candles.read_bytes().splitlines()];change(records)
        body=b''.join(canonical(r)+b'\n' for r in records[:-1]);records[-1]['content_sha256']=sha(body)
        raw=body+canonical(records[-1])+b'\n';self.candles.write_bytes(raw);self.candle_sha=sha(raw)
    def test_roundtrip(self):
        r=self.check();self.assertEqual(r['quality_minutes'],dict(open_good=3,open_degraded=1,closed_empty=2,open_no_fresh_mid=1,unknown=1,closed_missing_page=2));self.assertEqual(r['counts'],{'M1':10,'M5':2});self.assertEqual(r['strategy_admission'],'HOLD');self.assertEqual(r['longest_bad_open_run_minutes'],1)
    def test_mutated_m1(self):
        self.mutate(lambda r:r[1]['mid2'].__setitem__(1,99999))
        with self.assertRaises(ValueError):self.check()
    def test_mutated_higher(self):
        self.mutate(lambda r:next(x for x in r if x.get('frame')=='M5')['bid'].__setitem__(0,42))
        with self.assertRaises(ValueError):self.check()
    def test_mutated_counter(self):
        self.mutate(lambda r:r[1].__setitem__('mid_samples',1))
        with self.assertRaises(ValueError):self.check()
    def test_mutated_footer(self):
        self.mutate(lambda r:r[-1]['counts'].__setitem__('M1',9))
        with self.assertRaises(ValueError):self.check()
    def test_candle_pin(self):
        self.candle_sha='0'*64
        with self.assertRaises(ValueError):self.check()
    def test_wrong_age(self):
        with self.assertRaises(ValueError):self.check(999)
    def test_calendar_repin(self):
        c=json.loads(self.calendar.read_bytes());c['intervals'][0]['state']='CLOSED';raw=canonical(c);self.calendar.write_bytes(raw);self.cal_sha=sha(raw)
        with self.assertRaises(ValueError):self.check()
    def test_coverage_mutation(self):
        self.coverage.write_bytes(self.coverage.read_bytes()+b' ')
        with self.assertRaises(ValueError):self.check()
    def test_binary_mutation(self):
        (self.binary/'pages'/f'{8*M}-{10*M}.bin').write_bytes(b'bad')
        with self.assertRaises(ValueError):self.check()
    def test_trailing(self):
        raw=self.candles.read_bytes()+b'{}\n';self.candles.write_bytes(raw);self.candle_sha=sha(raw)
        with self.assertRaises(ValueError):self.check()
    def test_remove_row(self):
        self.mutate(lambda r:r.pop(2))
        with self.assertRaises(ValueError):self.check()


if __name__=='__main__':unittest.main()
