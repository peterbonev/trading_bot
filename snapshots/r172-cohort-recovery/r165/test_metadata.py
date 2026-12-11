import copy
import tempfile
import unittest
from pathlib import Path
from r165.metadata import inspect, profile, digest
from r165.preflight import inspect as inventory,HOUR
from r163.progressive import replay
from r163.test_progressive import phases
from r161.hedge import S


def record(broker='OANDA_V20'):
    r=dict(kind='R165_METADATA1',broker=broker,environment='DEMO',account='123',symbol='EUR/USD',epoch=1,receipt_ms=1000)
    if broker=='OANDA_V20':
        r['payload']=dict(account=dict(id='123',currency='USD',hedgingEnabled=False),instruments=[dict(name='EUR_USD',type='CURRENCY',tradeUnitsPrecision=0,displayPrecision=5,pipLocation=-4,minimumTradeSize='1',maximumOrderUnits='100000',maximumPositionSize='100000',marginRate='0.03333334',guaranteedStopLossOrderMode='DISABLED',commission=dict(commission='0.05',unitsTraded='1000',minimumCommission='0.01'))])
    else:
        r['payload']=dict(ctidTraderAccountId=123,light=dict(symbolId=7,symbolName='EURUSD'),full=dict(symbolId=7,digits=5,pipPosition=4,enableShortSelling=True,minVolume=100000,stepVolume=100,maxVolume=1000000))
    return r


def expected(r,**kw):
    return dict(expected_broker=r['broker'],expected_environment='DEMO',expected_account='123',expected_symbol='EUR/USD',expected_epoch=1,expected_sha256=digest(r),now=1001)|kw

class Tests(unittest.TestCase):
    def go(self,r,**kw):
        out=inspect(r,**expected(r,**kw));self.assertFalse(out['execution_enabled']);self.assertFalse(out['account_authenticated']);self.assertEqual(out['admission'],'HOLD');return out
    def test_oanda_profile(self):
        r=record();o=self.go(r);self.assertTrue(o['simulation_profile_ready']);self.assertEqual((o['minimum'],o['step'],o['cap'],o['leverage']),(1,1,5000,29));rules,p,cap=profile(r,**expected(r));self.assertEqual((p.initial,p.risk),(100*S,2*S));self.assertEqual([rules.fee(x) for x in (0,1,1000,2000)],[0,1000000,5000000,10000000])
        run=replay(phases(),policy=p,rules=rules,max_units=cap);self.assertEqual([v['net'] for v in run['rows']],[409,819,1639,0]);self.assertFalse(run['execution_enabled'])
    def test_ctrader_grid_only(self):
        o=self.go(record('CTRADER'));self.assertTrue(o['grid_ready']);self.assertFalse(o['simulation_profile_ready']);self.assertEqual((o['minimum'],o['step'],o['max_order']),(1000,1,10000))
    def test_hash_mutation(self):
        r=record();h=digest(r);r['payload']['instruments'][0]['minimumTradeSize']='100';self.assertFalse(self.go(r,expected_sha256=h)['grid_ready'])
    def test_identity(self):
        for k,v in [('expected_environment','LIVE'),('expected_account','124'),('expected_symbol','GBP/USD'),('expected_epoch',2),('expected_broker','CTRADER')]:
            self.assertFalse(self.go(record(),**{k:v})['grid_ready'])
    def test_receipt(self):
        for now in (999,301001):self.assertFalse(self.go(record(),now=now)['grid_ready'])
        self.assertTrue(self.go(record(),now=301000)['grid_ready'])
    def test_account_binding(self):
        for k,v in [('id','124'),('currency','EUR'),('hedgingEnabled',True)]:
            r=record();r['payload']['account'][k]=v;self.assertFalse(self.go(r)['grid_ready'])
    def test_instrument_binding(self):
        for k,v in [('name','GBP_USD'),('type','CFD'),('displayPrecision',4),('tradeUnitsPrecision',1),('pipLocation',-3),('guaranteedStopLossOrderMode','REQUIRED'),('maximumPositionSize','0'),('minimumTradeSize','0.1')]:
            r=record();r['payload']['instruments'][0][k]=v;self.assertFalse(self.go(r)['simulation_profile_ready'])
    def test_commission_missing(self):
        r=record();del r['payload']['instruments'][0]['commission'];self.assertFalse(self.go(r)['simulation_profile_ready']);self.assertRaises(ValueError,profile,r,**expected(r))
    def test_commission_basis(self):
        for k,v in [('unitsTraded','0'),('commission','-0.1'),('commission',0.1),('minimumCommission','1.1')]:
            r=record();r['payload']['instruments'][0]['commission'][k]=v;self.assertFalse(self.go(r)['simulation_profile_ready'])
    def test_margin_cap(self):
        r=record();r['payload']['account']['marginRate']='0.05';self.assertEqual(self.go(r)['leverage'],20)
        r['payload']['account']['marginRate']='0.001';self.assertEqual(self.go(r)['leverage'],29)
    def test_ctrader_invalid(self):
        for k,v in [('symbolId',8),('minVolume',150),('stepVolume',0),('maxVolume',100),('enableShortSelling',False)]:
            r=record('CTRADER');r['payload']['full'][k]=v;self.assertFalse(self.go(r)['grid_ready'])
    def test_ctrader_account(self):
        r=record('CTRADER');r['payload']['ctidTraderAccountId']=124;self.assertFalse(self.go(r)['grid_ready'])
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);model=p/'model.onnx';model.write_bytes(b'wrong');base=p/'dukascopy_public_bi5'/'EURUSD'/'test';(base/'raw').mkdir(parents=True);(base/'receipts').mkdir();(base/'raw'/f'0-{HOUR}.bi5').touch();(base/'receipts'/f'0-{HOUR}.json').touch();(base/'raw'/f'{HOUR}-{2*HOUR}.bi5').touch()
            o=inventory(p,model,'test',start=0,end=2*HOUR);self.assertTrue(o['model_present']);self.assertFalse(o['model_hash_matches']);self.assertEqual(o['windows']['EURUSD']['present_pairs'],1);self.assertEqual(o['windows']['EURUSD']['raw_only'],1);self.assertFalse(o['coverage_verified'])
    def test_inventory_window(self):
        with self.assertRaises(ValueError):inventory('/tmp','/tmp/missing','../bad',start=0,end=HOUR)
        with self.assertRaises(ValueError):inventory('/tmp','/tmp/missing','test',start=1,end=HOUR)

if __name__=='__main__':unittest.main(verbosity=2)
