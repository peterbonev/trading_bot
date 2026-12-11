import unittest,tempfile,datetime as dt,json
from pathlib import Path
from capital_demo import *
class Fake(CapitalDemo):
    def __init__(self):super().__init__('fake','fake','fake');self.calls=[]
    def get(self,path,query=None):
        self.calls.append((path,query));return {'prices':[bar(query['from']),bar(query['to'])]}
def bar(t):
    return dict(snapshotTimeUTC=t,openPrice={'bid':100,'ask':101},highPrice={'bid':102,'ask':103},lowPrice={'bid':99,'ask':100},closePrice={'bid':101,'ask':102},lastTradedVolume=5)
class Tests(unittest.TestCase):
    def setUp(self):self.a=utc('2026-07-01T00:00:00');self.b=self.a+dt.timedelta(minutes=1)
    def test_base(self):self.assertIn('demo-api-',BASE)
    def test_trade_block(self):
        with self.assertRaises(ValueError):Fake()._call('POST','/positions',body={})
    def test_topup_block(self):
        with self.assertRaises(ValueError):Fake()._call('POST','/accounts/topUp',body={})
    def test_path_escape(self):
        with self.assertRaises(ValueError):epic_safe('../GOLD')
    def test_wrong_method(self):
        with self.assertRaises(ValueError):Fake()._call('PUT','/session',body={})
    def test_halfopen(self):self.assertEqual(len(normalize({'prices':[bar(wire(self.a)),bar(wire(self.b))]},self.a,self.b,60)),1)
    def test_duplicate(self):self.assertEqual(len(normalize({'prices':[bar(wire(self.a))]*2},self.a,self.b,60)),1)
    def test_conflict(self):
        x=bar(wire(self.a));y=dict(x,lastTradedVolume=7)
        with self.assertRaises(ValueError):normalize({'prices':[x,y]},self.a,self.b,60)
    def test_bad_ohlc(self):
        x=bar(wire(self.a));x['lowPrice']['bid']=110
        with self.assertRaises(ValueError):normalize({'prices':[x]},self.a,self.b,60)
    def test_crossed(self):
        x=bar(wire(self.a));x['openPrice']['ask']=99
        with self.assertRaises(ValueError):normalize({'prices':[x]},self.a,self.b,60)
    def test_off_grid(self):
        with self.assertRaises(ValueError):normalize({'prices':[bar(wire(self.a+dt.timedelta(seconds=1)))]},self.a,self.b,60)
    def test_persistence(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a.json';self.assertEqual(persist(p,{'x':1}),persist(p,{'x':1}))
            with self.assertRaises(ValueError):persist(p,{'x':2})
    def test_paging_and_resume(self):
        c=Fake();end=self.a+dt.timedelta(minutes=2000)
        with tempfile.TemporaryDirectory() as d:
            r=c.download(d,'GOLD','MINUTE',self.a,end);self.assertEqual((r['pages'],r['bars'],len(c.calls)),(3,3,3));r2=c.download(d,'GOLD','MINUTE',self.a,end);self.assertEqual((r2['cached'],len(c.calls)),(3,3))
    def test_future(self):
        with self.assertRaises(ValueError):Fake().download('/tmp','GOLD','MINUTE',self.a,dt.datetime.now(UTC)+dt.timedelta(days=1))
    def test_empty_not_cached(self):
        c=Fake();c.get=lambda *a,**k:{'prices':[]}
        with tempfile.TemporaryDirectory() as d:
            r=c.download(d,'GOLD','MINUTE',self.a,self.b);self.assertEqual(r['empty_pages'],1);self.assertEqual(list(Path(d).rglob('*.json')),[])
if __name__=='__main__':unittest.main()
