import unittest
from external_research_feeds import catalogue,archive_plan,observed_book,macro_snapshot,asof_macro,utc_ms

class ExternalFeeds(unittest.TestCase):
    def contract(self):
        return dict(symbol='XAUUSDT',baseAsset='XAU',quoteAsset='USDT',
                    underlyingType='COMMODITY',contractType='TRADIFI_PERPETUAL',
                    status='TRADING',onboardDate=1)
    def event(self):
        return dict(date='2026-01-02T13:30:00Z',country='US',impact='HIGH',
                    name='Payrolls',potency='K',actual=200,consensus=180,
                    surprise=11.1,surprise_unit='%')
    def test_contract(self):
        x=catalogue({'symbols':[self.contract()]})[0]
        self.assertEqual(x['instrument'],'XAUUSDT')
        self.assertFalse(x['execution_qualified'])
        self.assertFalse(archive_plan('XAUUSDT',2,3,1)['actual_coverage_verified'])
    def test_wrong_contract(self):
        x=self.contract();x['quoteAsset']='USD'
        with self.assertRaises(ValueError):catalogue({'symbols':[x]})
    def test_bbo(self):
        h=3600000
        rows=[dict(symbol='XAUUSDT',update_id=i,event_ms=i*h,bid=100.,ask=101.,
                   bid_qty=1.,ask_qty=2.) for i in range(1,102)]
        x=observed_book(rows,'XAUUSDT',h,102*h,h)
        self.assertTrue(x['diagnostic_sample_pass'])
        self.assertFalse(x['execution_qualified'])
        rows[0]['ask']=99.
        with self.assertRaises(ValueError):observed_book(rows,'XAUUSDT',h,102*h,h)
    def test_macro(self):
        e=self.event()
        x=macro_snapshot(e,'2026-01-02T13:31:00Z','bigdata')
        self.assertEqual(x['actual'],200000)
        self.assertEqual(x['surprise'],11.1)
        self.assertEqual(asof_macro([x],x['known_ms']),[])
        self.assertEqual(asof_macro([x],x['known_ms']+1),[x])
        e['actual']=210
        y=macro_snapshot(e,'2026-01-03T13:31:00Z','bigdata')
        self.assertEqual(asof_macro([y,x],y['known_ms']),[x])
        self.assertEqual(asof_macro([x,y],y['known_ms']+1),[y])
    def test_future_actual(self):
        with self.assertRaises(ValueError):macro_snapshot(self.event(),'2026-01-01T13:30:00Z','bigdata')
    def test_duplicate_snapshot(self):
        x=macro_snapshot(self.event(),'2026-01-02T13:31:00Z','bigdata')
        with self.assertRaises(ValueError):asof_macro([x,x],x['known_ms']+1)

if __name__=='__main__':unittest.main()
