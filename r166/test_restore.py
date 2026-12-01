import datetime as dt
import hashlib
from pathlib import Path
import tempfile
import unittest
import zipfile
from r166.histdata import audit, paired, side, row
from r166.model_probe import probe

NAME='DAT_ASCII_EURUSD_T_202607.csv'
GOOD=b'20260731 195959999,1.10000,1.10002,0\n20260731 200000000,1.10001,1.10003,0\n20260731 200000000,1.10002,1.10004,0\n'

class Tests(unittest.TestCase):
    def setUp(self):
        d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.p=Path(d.name)/'ticks.zip'
    def make(self,data=GOOD,name=NAME,extra=None):
        with zipfile.ZipFile(self.p,'w',compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr(name,data)
            if extra:z.writestr(*extra)
        return hashlib.sha256(self.p.read_bytes()).hexdigest()
    def scan(self,h):return audit(self.p,'EURUSD','202607',h)
    def test_fixed_est(self):
        # July still UTC-5, not America/New_York summer UTC-4.
        t,b,a=row(GOOD.splitlines(keepends=True)[1],'202607');self.assertEqual(dt.datetime.fromtimestamp(t/1000,dt.timezone.utc).isoformat(),'2026-08-01T01:00:00+00:00');self.assertEqual((b,a),(110001000,110003000))
    def test_audit_and_replay(self):
        h=self.make();r=self.scan(h);self.assertEqual(r['rows'],3);self.assertEqual(r['duplicate_timestamps'],1);self.assertEqual(len(r['observed_hour_counts']),2);self.assertFalse(r['market_coverage_verified']);self.assertFalse(r['source_authenticated']);self.assertEqual(r['admission'],'HOLD');self.assertEqual(len(list(paired(self.p,r))),3)
        self.assertEqual(list(side(self.p,r,0))[-1][1:],(110002000,-1));self.assertEqual(list(side(self.p,r,1))[-1][1:],(110004000,-1))
    def test_wrong_hash(self):
        self.make();self.assertRaisesRegex(ValueError,'ARCHIVE_SHA256',self.scan,'0'*64)
    def test_wrong_symbol_name(self):
        self.assertRaisesRegex(ValueError,'CSV_IDENTITY',self.scan,self.make(name='DAT_ASCII_GBPUSD_T_202607.csv'))
    def test_extra_csv(self):
        self.assertRaisesRegex(ValueError,'CSV_IDENTITY',self.scan,self.make(extra=('other.csv',GOOD)))
    def test_bad_path(self):
        self.assertRaisesRegex(ValueError,'ZIP_MEMBER',self.scan,self.make(extra=('../note.txt',b'x')))
    def test_bad_price_and_cross(self):
        for b in (b'NaN',b'0',b'1e0',b'1.100000001',b'1.2'):
            with self.subTest(b=b):self.assertRaises(ValueError,self.scan,self.make(GOOD.replace(b'1.10000',b,1)))
    def test_wrong_month(self):self.assertRaises(ValueError,self.scan,self.make(GOOD.replace(b'20260731',b'20260801',1)))
    def test_regression(self):self.assertRaisesRegex(ValueError,'TIME_REGRESSION',self.scan,self.make(b''.join(reversed(GOOD.splitlines(keepends=True)))))
    def test_truncation(self):self.assertRaisesRegex(ValueError,'LINE_BOUNDARY',self.scan,self.make(GOOD[:-1]))
    def test_empty(self):self.assertRaises(ValueError,self.scan,self.make(b''))
    def test_changed_receipt(self):
        r=self.scan(self.make());r['rows']=999;self.assertRaisesRegex(ValueError,'RECEIPT_OR_SOURCE',lambda:list(paired(self.p,r)))
    def test_changed_archive(self):
        r=self.scan(self.make());self.make(GOOD.replace(b'1.10000',b'1.09999',1));self.assertRaisesRegex(ValueError,'ARCHIVE_SHA256',lambda:list(paired(self.p,r)))
    def test_model_missing_or_mismatch(self):
        model=self.p.with_suffix('.onnx');self.assertEqual(probe(model)['reason'],'MODEL_MISSING');model.write_bytes(b'wrong');r=probe(model);self.assertEqual(r['reason'],'MODEL_HASH_MISMATCH');self.assertFalse(r['inference_run']);self.assertFalse(r['execution_enabled'])


class WindowTests(unittest.TestCase):
    def test_months(self):
        from r166.window import months
        self.assertEqual(months(),('202607','202608','202609','202610','202611'))
    def test_cross_month_and_clipping(self):
        from r166.window import verify,inventory
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);pins={};start=int(dt.datetime(2026,8,1,4,tzinfo=dt.timezone.utc).timestamp()*1000);end=start+2*3600000
            for month,data in [('202607',b'20260731 225959000,1.1,1.10002,0\n20260731 235959999,1.1,1.10002,0\n'),('202608',b'20260801 000000000,1.1,1.10002,0\n20260801 010000000,1.1,1.10002,0\n')]:
                p=root/f'DAT_ASCII_EURUSD_T_{month}.zip'
                with zipfile.ZipFile(p,'w') as z:z.writestr(f'DAT_ASCII_EURUSD_T_{month}.csv',data)
                pins[month]=hashlib.sha256(p.read_bytes()).hexdigest()
            self.assertEqual(inventory(root,'EURUSD',start,end)['missing'],[])
            r=verify(root,'EURUSD',pins,start,end);self.assertEqual(r['ticks'],2);self.assertEqual(r['observed_minutes'],2);self.assertEqual(r['unobserved_minutes'],118);self.assertFalse(r['coverage_verified'])
    def test_missing_month_pin(self):
        from r166.window import verify
        self.assertRaisesRegex(ValueError,'MONTH_SET',verify,'/tmp','EURUSD',{'202607':'0'*64})

if __name__=='__main__':unittest.main(verbosity=2)
