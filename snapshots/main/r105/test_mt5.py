import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from r105.mt5_capture import capture, START, END, SPEC, sha, rows
from r105.import_mt5 import decode, ingest


def tick(t=START, b=2000.01, a=2000.02, flags=2):
    return dict(time=t//1000,bid=b,ask=a,last=0.,volume=0,time_msc=t,flags=flags,volume_real=0.)


class Fake:
    ACCOUNT_TRADE_MODE_DEMO=0; COPY_TICKS_ALL=-1
    def __init__(self):
        self.a=NS(login=1,server='Demo',company='Dukascopy',trade_mode=0,trade_allowed=False,currency='USD',leverage=10,margin_so_mode=0,margin_so_call=100.,margin_so_so=50.)
        self.t=NS(connected=True); self.closed=False; self.calls=[]
        self.data=[tick(),tick(flags=4),tick(END)]
    def initialize(self,*args,**kwargs): return True
    def shutdown(self): self.closed=True
    def account_info(self): return self.a
    def terminal_info(self): return self.t
    def symbol_select(self,*args): return True
    def symbol_info(self,name):
        d=dict.fromkeys(SPEC,0);d.update(name=name,currency_base=name[:3],currency_profit='USD',custom=False,digits=2)
        return NS(**d)
    def copy_ticks_range(self,*args): self.calls.append(args);return self.data


class Tests(unittest.TestCase):
    def setUp(self): self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.api=Fake()
    def tearDown(self): self.tmp.cleanup()
    def run_capture(self):
        return capture(self.api,'dukascopy',1,'Demo','private-secret','terminal',{'XAUUSD':'XAUUSD','XAGUSD':'XAGUSD'},self.root/'capture')
    def test_capture(self):
        result=self.run_capture();self.assertTrue(self.api.closed);self.assertEqual(result['decision'],'MT5_TERMINAL_SAMPLE_PASS')
        self.assertEqual(len(self.api.calls),2);self.assertEqual(self.api.calls[0][1].utcoffset().total_seconds(),0)
        raw=(self.root/'capture/manifest.json').read_bytes();self.assertEqual(sha(raw),result['manifest_sha256']);self.assertNotIn(b'private-secret',raw)
        m=json.loads(raw);p=json.loads((self.root/'capture/XAUUSD.json').read_bytes());scale,b,a=decode(p,m,'XAUUSD')
        self.assertEqual((scale,b,a),(100,((START,200001,-1),)*2,((START,200002,-1),)*2));self.assertEqual(p['rows'][1][6],4)
    def test_live(self):
        self.api.a.trade_mode=2
        with self.assertRaises(ValueError):self.run_capture()
        self.assertTrue(self.api.closed);self.assertEqual(self.api.calls,[])
    def test_trade_permission(self):
        self.api.a.trade_allowed=True
        with self.assertRaises(ValueError):self.run_capture()
    def test_wrong_broker(self):
        self.api.a.company='Pepperstone'
        with self.assertRaises(ValueError):self.run_capture()
    def test_wrong_account(self):
        self.api.a.login=2
        with self.assertRaises(ValueError):self.run_capture()
    def test_wrong_server(self):
        self.api.a.server='Other'
        with self.assertRaises(ValueError):self.run_capture()
    def test_disconnected(self):
        self.api.t.connected=False
        with self.assertRaises(ValueError):self.run_capture()
    def test_empty(self):
        self.api.data=[]
        with self.assertRaises(ValueError):self.run_capture()
        self.assertFalse((self.root/'capture/manifest.json').exists())
    def test_order(self):
        with self.assertRaises(ValueError):rows([tick(START+1),tick()])
    def test_boundary(self):
        with self.assertRaises(ValueError):rows([tick(END+1000)])
    def test_crossed(self):
        self.api.data=[tick(b=3.,a=2.)];self.run_capture()
        m=json.loads((self.root/'capture/manifest.json').read_bytes());p=json.loads((self.root/'capture/XAUUSD.json').read_bytes())
        with self.assertRaises(ValueError):decode(p,m,'XAUUSD')
    def test_fraction(self):
        self.api.data=[tick(b=2000.011)];self.run_capture()
        m=json.loads((self.root/'capture/manifest.json').read_bytes());p=json.loads((self.root/'capture/XAUUSD.json').read_bytes())
        with self.assertRaises(ValueError):decode(p,m,'XAUUSD')
    def test_overwrite(self):
        self.run_capture()
        with self.assertRaises(FileExistsError):self.run_capture()


if __name__=='__main__':unittest.main()
