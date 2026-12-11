import unittest
from handoff import prepare,digest
from copy import deepcopy


def fixture():
    s=dict(kind='R152_OBSERVED_SNAPSHOT1',execution_enabled=False,inventory_complete=False,instrument_status_verified=False,
           feed_epoch=1,trade_epoch=2,feed_sequence=4,trade_sequence=3,observed_ms=1000,captured_ms=1001,
           books={'EUR/USD':dict(epoch=1,sequence=4,receipt=1000,at=60000,bid=110000000,ask=110002000)},
           instrument_status={'EUR/USD':dict(epoch=1,sequence=3,status='1',receipt=999)},
           account=dict(currency='USD',equity=10000000000,margin=8000000000,leverage=100,receipt=999),
           exposures={'EUR/USD':dict(amount=0,price=0,receipt=999)},orders={})
    d=dict(execution_enabled=False,symbol='EUR/USD',epoch=1,sequence=4,receipt_ms=1000,quote_ms=60000,
           bid=110000000,ask=110002000,signal_ms=60000,decision_ms=1001,reason='SHADOW_PLAN',
           plan=dict(execution_enabled=False,signal_ms=60000,quote_ms=60000,sleeve='LONG_A',stop=109900000,target=110200000,factor_bp=10000))
    return s,d


class Tests(unittest.TestCase):
    def run_input(self,s,d,**kw):
        return prepare(s,d,**(dict(now=1100,cap=100000000000,unresolved=0)|kw))
    def test_pass_is_hold(self):
        s,d=fixture();r=self.run_input(s,d);self.assertTrue(r['input_ready']);self.assertEqual(r['admission'],'HOLD');self.assertFalse(r['execution_enabled']);self.assertFalse(r['inventory_complete']);self.assertEqual(r['input_sha256'],digest(r['risk_input']))
        self.assertEqual(r['risk_input']['snapshot_sha256'],digest(s));self.assertEqual(r['risk_input']['decision_sha256'],digest(d))
    def test_vetoes(self):
        mutations=[(0,('inventory_complete',),True),(1,('execution_enabled',),True),(0,('feed_epoch',),2),(1,('bid',),1),(1,('sequence',),3),(0,('books','EUR/USD','receipt'),1),(0,('account','receipt'),1101),(0,('account','currency'),'EUR'),(0,('account','equity'),True),(0,('instrument_status','EUR/USD','status'),'2'),(0,('exposures','EUR/USD','amount'),-1),(0,('exposures',),{}),(1,('plan','factor_bp'),15000),(1,('plan','stop'),110001000),(1,('plan','quote_ms'),0),(1,('decision_ms',),1002),(0,('orders',),{'a':dict(state='PENDING',leaves=1,receipt=999)}),(1,('plan',),None),(0,('captured_ms',),1200)]
        for side,path,value in mutations:
            with self.subTest(path=path,value=value):
                s,d=fixture();t=(s,d)[side]
                for k in path[:-1]:t=t[k]
                t[path[-1]]=value;r=self.run_input(s,d);self.assertFalse(r['input_ready']);self.assertIsNone(r['risk_input']);self.assertFalse(r['execution_enabled'])
    def test_limits(self):
        for kw in (dict(now=3001),dict(cap=0),dict(unresolved=1),dict(now=True),dict(quote_age=10001)):
            with self.subTest(kw=kw):self.assertFalse(self.run_input(*fixture(),**kw)['input_ready'])
    def test_short_half(self):
        s,d=fixture();d['plan'].update(sleeve='SHORT_B',stop=110100000,target=109800000,factor_bp=5000);r=self.run_input(s,d);self.assertTrue(r['input_ready']);self.assertEqual(r['risk_input']['factor_bp'],5000)
    def test_digest_changes(self):
        s,d=fixture();a=self.run_input(s,d);s['account']['margin']-=1;b=self.run_input(s,d);self.assertNotEqual(a['input_sha256'],b['input_sha256'])

if __name__=='__main__':unittest.main()
