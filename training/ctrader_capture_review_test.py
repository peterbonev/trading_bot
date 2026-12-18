import json
import tempfile
import unittest
from pathlib import Path
from ctrader_capture_review import verify
from ctrader_readonly_collector import Client,collect
from ctrader_readonly_collector_test import Wire
from ctrader_historical_sides import scope,HOUR,MINUTE

class Review(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name)/'capture'
        self.w=Wire();self.c=Client(self.w);i=scope('fixture','demo','alias','XAUUSD',7,2)
        self.c.authenticate(i,1,'id','secret','token','fixture','XAUUSD')
        a=HOUR*400000;b=a+102*HOUR
        cal=dict(start=a//MINUTE,end=b//MINUTE,sessions=[[a//MINUTE,b//MINUTE]])
        self.report=collect(self.c,cal,a,b,2,self.root)
    def test_reconstruct(self):
        x=verify(self.root,1);self.assertEqual(x['report'],self.report)
        self.assertEqual(len(x['artifacts']),4);self.assertFalse(x['execution_qualified'])
    def test_wrong_account(self):
        with self.assertRaises(ValueError):verify(self.root,2)
    def test_modified_page(self):
        p=self.root/'page-000001.json';x=json.loads(p.read_bytes());x['request']['type']='ASK';p.write_text(json.dumps(x))
        with self.assertRaises(ValueError):verify(self.root,1)
    def test_unexpected_file(self):
        (self.root/'extra').write_text('extra')
        with self.assertRaises(ValueError):verify(self.root,1)
    def test_report_mismatch(self):
        p=self.root/'result.json';x=json.loads(p.read_bytes());x['report']['paired_h1']=101;p.write_text(json.dumps(x))
        with self.assertRaises(ValueError):verify(self.root,1)

if __name__=='__main__':unittest.main()
