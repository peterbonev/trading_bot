import json
import tempfile
import unittest
from pathlib import Path
from r108.coverage import M, plan, collect, calendar, audit, canonical, sha, page
from r110.bridge import freeze, replay


def row(t,b='100.01',a='100.02',f=6):return [t//1000,b,a,'0',0,t,f,'0']


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.src=self.root/'source';self.dst=self.root/'binary';self.audit_file=self.root/'audit.json'
        self.p=plan('dukascopy_mt5_demo','XAUUSD','fixture',0,3*M,M)
        def fetch(a,b):
            if a==2*M:raise RuntimeError('interrupted')
            return [row(0),row(0,'0','100.02',2),row(1,'101','100',6),row(2,f=128),row(3,f=4)] if not a else []
        with self.assertRaises(RuntimeError):collect(self.src,self.p,fetch)
        binding=canonical(dict(kind='R109_BINDING1',plan_sha256=sha(canonical(self.p)),instrument=dict(digits=2,currency_base='XAU',currency_profit='USD')))
        (self.src/'binding.json').write_bytes(binding);self.binding_sha=sha(binding)
        self.cal=calendar(self.p,[dict(start_ms=0,end_ms=3*M,state='UNKNOWN',source='fixture')]);self.pin_audit()
    def tearDown(self):self.tmp.cleanup()
    def pin_audit(self):
        raw=canonical(audit(self.src,self.p,self.cal,sha(canonical(self.cal))));self.audit_file.write_bytes(raw);self.audit_sha=sha(raw)
    def build(self):return freeze(self.src,self.dst,self.binding_sha,self.audit_file,self.audit_sha)
    def test_roundtrip(self):
        r=self.build();self.assertEqual(r,self.build());events=list(replay(self.dst,r['manifest_sha256']))
        self.assertEqual(events,[('PAGE',0,M,'RETURNED'),('QUOTE_SNAPSHOT',0,10001,10002,6),('UNAVAILABLE',0,0,10002,2),('CROSSED',1,10100,10000,6),('UNKNOWN_FLAGS',2,10001,10002,128),('QUOTE_SNAPSHOT',3,10001,10002,4),('PAGE',M,2*M,'EMPTY'),('PAGE',2*M,3*M,'MISSING')]);self.assertEqual(r['strategy_admission'],'HOLD')
    def test_native_semantic_mutation(self):
        path=self.src/'pages'/f'0-{M}.json';obj=json.loads(path.read_bytes());obj['rows'][0][1]='99';path.write_bytes(canonical(page(self.p,0,M,obj['rows'])))
        with self.assertRaises(ValueError):self.build()
    def test_inventory_changed(self):
        collect(self.src,self.p,lambda a,b:[])
        with self.assertRaises(ValueError):self.build()
    def test_binding_pin(self):
        self.binding_sha='0'*64
        with self.assertRaises(ValueError):self.build()
    def test_audit_pin(self):
        self.audit_sha='0'*64
        with self.assertRaises(ValueError):self.build()
    def test_binary_mutation(self):
        r=self.build();path=self.dst/'pages'/f'0-{M}.bin';path.write_bytes(path.read_bytes()+b'x')
        with self.assertRaises(ValueError):list(replay(self.dst,r['manifest_sha256']))
    def test_missing_binary(self):
        r=self.build();(self.dst/'pages'/f'{M}-{2*M}.bin').unlink()
        with self.assertRaises(FileNotFoundError):list(replay(self.dst,r['manifest_sha256']))
    def test_fractional_price(self):
        path=self.src/'pages'/f'0-{M}.json';path.write_bytes(canonical(page(self.p,0,M,[row(0,'100.001')])))
        self.pin_audit()
        with self.assertRaises(ValueError):self.build()
        self.assertFalse((self.dst/'manifest.json').exists())
    def test_manifest_pin(self):
        self.build()
        with self.assertRaises(ValueError):list(replay(self.dst,'0'*64))


if __name__=='__main__':unittest.main()
