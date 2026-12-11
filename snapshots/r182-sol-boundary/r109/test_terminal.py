import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from r105.mt5_capture import SPEC
from r108.coverage import plan, canonical, sha, M, read_page
from r109.terminal import capture, normalize


def tick(t, bid=100., ask=101., flags=6):
    return dict(time=t//1000,bid=bid,ask=ask,last=0.,volume=0,time_msc=t,flags=flags,volume_real=0.)


class Fake:
    ACCOUNT_TRADE_MODE_DEMO=0; COPY_TICKS_ALL=-1
    def __init__(self):
        self.a=NS(login=1,server='Demo',company='Dukascopy',trade_mode=0,trade_allowed=False,currency='USD',leverage=10,margin_so_mode=0,margin_so_call=100.,margin_so_so=50.)
        self.t=NS(connected=True);self.calls=0;self.closed=0;self.fail_at=None;self.change=False;self.empty=False;self.error=1;self.digits=2
    def initialize(self,*args,**kwargs):return True
    def shutdown(self):self.closed+=1
    def account_info(self):return self.a
    def terminal_info(self):return self.t
    def symbol_select(self,*args):return True
    def symbol_info(self,name):
        d=dict.fromkeys(SPEC,0);d.update(name=name,currency_base=name[:3],currency_profit='USD',custom=False,digits=self.digits);return NS(**d)
    def last_error(self):return self.error,'private error'
    def copy_ticks_range(self,name,a,b,flags):
        self.calls+=1
        if self.change:self.a.leverage=20
        if self.calls==self.fail_at:return None
        self.utc=(a.utcoffset().total_seconds(),b.utcoffset().total_seconds())
        return [] if self.empty else [tick(int(a.timestamp())*1000),tick(int(a.timestamp())*1000,flags=4),tick(int(b.timestamp())*1000)]


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)/'ledger';self.api=Fake();self.key=b'k'*32
        self.p=plan('dukascopy_mt5_demo','XAUUSD','fixture',0,2*M,M)
        self.review=canonical(dict(kind='R109_CLOCK_REVIEW1',plan_sha256=sha(canonical(self.p)),server='Demo',native_symbol='XAUUSD',time_basis='UTC_VERIFIED',evidence='synthetic fixture only'));self.pin=sha(self.review)
    def tearDown(self):self.tmp.cleanup()
    def run_capture(self,login=1):return capture(self.api,self.root,self.p,'dukascopy',login,'Demo','fixture-password','terminal','XAUUSD',self.key,self.review,self.pin)
    def test_roundtrip_resume(self):
        self.api.fail_at=2
        with self.assertRaises(RuntimeError):self.run_capture()
        self.assertEqual(self.api.closed,1);self.assertFalse((self.root/'pages'/f'{M}-{2*M}.json').exists())
        r=self.run_capture();self.assertEqual(r['stats'],dict(fetched=1,cached=1,empty=0));self.assertEqual(self.api.utc,(0,0));self.assertEqual(r['strategy_admission'],'HOLD')
        p,_=read_page(self.root/'pages'/f'0-{M}.json',self.p,0,M);self.assertEqual([x[6] for x in p['rows']],[6,4]);self.assertEqual(self.run_capture()['stats']['cached'],2)
        binding=json.loads((self.root/'binding.json').read_bytes());self.assertNotIn('login',binding);self.assertNotIn('fixture-password',str(binding))
    def test_account_changed(self):
        self.run_capture();self.api.a.login=2
        with self.assertRaises(ValueError):self.run_capture(2)
        self.assertEqual(self.api.calls,2)
    def test_key_changed(self):
        self.run_capture();self.key=b'z'*32
        with self.assertRaises(ValueError):self.run_capture()
    def test_spec_changed(self):
        self.run_capture();self.api.digits=3
        with self.assertRaises(ValueError):self.run_capture()
    def test_mid_request_change(self):
        self.api.change=True
        with self.assertRaises(ValueError):self.run_capture()
        self.assertFalse((self.root/'pages'/f'0-{M}.json').exists())
    def test_empty_success(self):
        self.api.empty=True;self.assertEqual(self.run_capture()['stats']['empty'],2)
    def test_empty_error(self):
        self.api.empty=True;self.api.error=-4
        with self.assertRaises(RuntimeError):self.run_capture()
        self.assertFalse((self.root/'pages'/f'0-{M}.json').exists())
    def test_clock_pin(self):
        self.pin='0'*64
        with self.assertRaises(ValueError):self.run_capture()
        self.assertFalse(self.root.exists())
    def test_orphan(self):
        self.root.mkdir();(self.root/'plan.json').write_bytes(canonical(self.p))
        with self.assertRaises(ValueError):self.run_capture()
    def test_live(self):
        self.api.a.trade_mode=2
        with self.assertRaises(ValueError):self.run_capture()
    def test_trade_enabled(self):
        self.api.a.trade_allowed=True
        with self.assertRaises(ValueError):self.run_capture()
    def test_bad_rows(self):
        for data in ([tick(M+1000)],[tick(1),tick(0)],[tick(0,bid=float('nan'))],[{**tick(0),'time_msc':0.5}]):
            with self.subTest(data=data),self.assertRaises((ValueError,TypeError)):normalize(data,0,M)
    def test_zero_and_crossed_preserved(self):
        self.assertEqual(len(normalize([tick(0,0,0),tick(1,102,101)],0,M)),2)


if __name__=='__main__':unittest.main()
