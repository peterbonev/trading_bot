import json
import tempfile
import unittest
from pathlib import Path
from r105.test_mt5 import Fake, tick
from r105.mt5_capture import capture, START, END
from r105.import_mt5 import ingest
from r93.tick_store import Store, Stream, Page
from r106.audit import audit


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.api=Fake();self.api.data=[tick(flags=2),tick(a=2000.03,flags=4),tick(START+10,b=2000.02,a=2000.03,flags=2),tick(START+2000,b=2000.02,a=2000.03,flags=8),tick(START+2001,b=2000.03,a=2000.04,flags=6),tick(END,flags=6)]
    def tearDown(self): self.tmp.cleanup()
    def setup_data(self,broker='dukascopy'):
        self.api.a.company=broker
        r=capture(self.api,broker,1,'Demo','fixture','terminal',{'XAUUSD':'XAUUSD','XAGUSD':'XAGUSD'},self.root/'capture')
        self.pin=r['manifest_sha256'];self.m=json.loads((self.root/'capture/manifest.json').read_bytes())
        self.venue,self.dataset=self.m['venue'],self.m['dataset'];self.store=self.root/'store'
        self.receipts=ingest(self.root/'capture',self.store,self.pin)
        self.base=self.store/self.venue/'XAUUSD'/self.dataset
    def run_audit(self): return audit(self.store,self.venue,self.dataset,self.pin)
    def test_roundtrip(self):
        self.setup_data();r=self.run_audit();self.assertEqual(r['strategy_admission'],'HOLD')
        g=r['symbols']['XAUUSD'];self.assertEqual((g['snapshots'],g['bid_updates'],g['ask_updates'],g['same_ms'],g['trade_only'],g['unknown_age'],g['stale'],g['fresh_quote_events']),(5,3,2,1,1,1,1,3))
        self.assertEqual((g['min_spread_units'],g['max_spread_units']),(1,2))
        self.assertEqual(ingest(self.root/'capture',self.store,self.pin),self.receipts)
    def test_pepperstone(self):
        self.setup_data('pepperstone');self.assertEqual(self.run_audit()['venue'],'pepperstone_mt5_demo')
    def test_native_mutation(self):
        self.setup_data();p=self.base/'raw'/f'{START}-{END}.json';p.write_bytes(p.read_bytes()+b' ')
        with self.assertRaises(ValueError):self.run_audit()
    def test_receipt_mutation(self):
        self.setup_data();p=self.base/'receipts'/f'{START}-{END}.json';p.write_bytes(b'{}')
        with self.assertRaises(ValueError):self.run_audit()
    def test_manifest_pin(self):
        self.setup_data();self.pin='0'*64
        with self.assertRaises(ValueError):self.run_audit()
    def test_binary_corruption(self):
        self.setup_data();p=self.base/'bid'/f'{START}-{END}.bin';p.write_bytes(b'broken')
        with self.assertRaises(ValueError):self.run_audit()
    def test_semantic_binary_mutation(self):
        self.setup_data();s=Store(self.store,Stream(self.venue,'XAUUSD','bid',self.dataset,100,1));p=s.read(START,END)
        rows=list(p.rows);t,v,vol=rows[0];rows[0]=(t,v-1,vol)
        s.path(START,END).write_bytes(s.encode(START,END,Page(tuple(rows),False,p.source_sha256)))
        with self.assertRaises(ValueError):self.run_audit()
    def test_missing_page(self):
        self.setup_data();(self.base/'ask'/f'{START}-{END}.bin').unlink()
        with self.assertRaises(FileNotFoundError):self.run_audit()
    def test_unflagged_price_change(self):
        self.api.data=[tick(flags=6),tick(START+1,b=2000.00,flags=4)];self.setup_data()
        with self.assertRaises(ValueError):self.run_audit()
    def test_unknown_flag(self):
        self.api.data=[tick(flags=128)];self.setup_data()
        with self.assertRaises(ValueError):self.run_audit()
    def test_trade_does_not_refresh(self):
        self.api.data=[tick(flags=6),tick(START+1001,flags=8)];self.setup_data()
        r=self.run_audit()['symbols']['XAUUSD'];self.assertEqual((r['fresh_quote_events'],r['stale']),(1,1))
    def test_no_assumed_initial_freshness(self):
        self.api.data=[tick(flags=8),tick(START+1,flags=2)];self.setup_data()
        r=self.run_audit()['symbols']['XAUUSD'];self.assertEqual((r['fresh_quote_events'],r['unknown_age']),(0,2))


if __name__=='__main__':unittest.main()
