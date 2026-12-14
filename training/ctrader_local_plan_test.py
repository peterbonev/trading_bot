import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from ctrader_local_plan import preflight
from ctrader_historical_sides import HOUR,MINUTE

class Plan(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)
        a=400000*HOUR;b=a+102*HOUR
        self.p=dict(schema='TBCTRADERLOCALPLAN01',environment='demo',terms_reviewed=True,broker='fixture',
                    account_alias='alias',symbol='XAUUSD',symbol_id=7,digits=2,broker_title='fixture',wire_symbol='XAUUSD',
                    start_ms=a,end_ms=b,budget=2)
        self.p['calendar']=self.save('calendar.json',json.dumps(dict(identity=1,start=a//MINUTE,end=b//MINUTE,sessions=[[a//MINUTE,b//MINUTE]])))
        for k in ('calendar_evidence','identity_evidence'):self.p[k]=self.save(k+'.txt','synthetic')
    def save(self,name,raw):
        p=self.root/name;p.write_text(raw);return dict(path=name,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
    def run_plan(self):
        ref=self.save('plan.json',json.dumps(self.p));return preflight(self.root/ref['path'],ref['sha256'])
    def test_preflight(self):
        r=self.run_plan()[3];self.assertEqual(r['expected_full_h1'],102);self.assertEqual(r['minimum_requests'],2)
    def test_live_rejected(self):
        self.p['environment']='live'
        with self.assertRaises(ValueError):self.run_plan()
    def test_evidence_tamper(self):
        (self.root/'identity_evidence.txt').write_text('altered')
        with self.assertRaises(ValueError):self.run_plan()
    def test_budget(self):
        self.p['budget']=1
        with self.assertRaises(ValueError):self.run_plan()

if __name__=='__main__':unittest.main()
