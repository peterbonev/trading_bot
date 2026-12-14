import copy
import unittest
from demo_position_reconciliation import compare,pin

class Inventory(unittest.TestCase):
    def setUp(self):
        self.a=dict(schema='TBDEMOINVENTORY01',environment='demo',broker='fixture',account_alias='a',complete=True,watermark=10,observed_ms=1000,positions=[dict(position_id=1,symbol='XAUUSD',side='LONG',quantity='2',entry='100',sl='95',tp='110')]);self.b=copy.deepcopy(self.a)
    def run_review(self):return compare(self.a,self.b,dict(expected=pin(self.a),observed=pin(self.b)),1100,500)
    def test_match(self):
        self.b['positions'][0]['quantity']='2.00';r=self.run_review();self.assertTrue(r['inventory_matches']);self.assertFalse(r['order_authorized'])
    def test_missing(self):
        self.b['positions']=[];self.assertEqual(self.run_review()['missing'],[1])
    def test_unexpected(self):
        self.b['positions'][0]['position_id']=2;self.assertEqual(self.run_review()['unexpected'],[2])
    def test_quantity(self):
        self.b['positions'][0]['quantity']='1.9999999999999999999';self.assertEqual(self.run_review()['mismatched'],[1])
    def test_protection(self):
        self.b['positions'][0]['sl']=None;self.assertEqual(self.run_review()['unprotected'],[1])
    def test_duplicate(self):
        self.b['positions']*=2
        with self.assertRaises(ValueError):self.run_review()
    def test_watermark(self):
        self.b['watermark']=11
        with self.assertRaises(ValueError):self.run_review()
    def test_scope(self):
        self.b['environment']='live'
        with self.assertRaises(ValueError):self.run_review()
    def test_stale(self):
        self.b['observed_ms']=1
        with self.assertRaises(ValueError):self.run_review()
    def test_partial(self):
        self.b['complete']=False
        with self.assertRaises(ValueError):self.run_review()
    def test_pin(self):
        with self.assertRaises(ValueError):compare(self.a,self.b,{},1100,500)

if __name__=='__main__':unittest.main()
