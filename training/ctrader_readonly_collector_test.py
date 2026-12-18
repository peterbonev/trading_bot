import json
import tempfile
import unittest
from pathlib import Path
from ctrader_historical_sides import scope,HOUR,MINUTE
from ctrader_readonly_collector import Client,collect

class Wire:
    def __init__(self):self.sent=[];self.closed=False;self.trade=False;self.bad=False;self.truncate=False
    def settimeout(self,t):pass
    def send(self,s):self.sent.append(json.loads(s))
    def close(self):self.closed=True
    def recv(self):
        m=self.sent[-1];k=m['payloadType'];p=m['payload'];a=1
        if k==2100:r={};typ=2101
        elif k==2149:r=dict(permissionScope=1 if self.trade else 0,ctidTraderAccount=[dict(ctidTraderAccountId=a,isLive=False,brokerTitleShort='fixture')]);typ=2150
        elif k==2102:r=dict(ctidTraderAccountId=a);typ=2103
        elif k==2114:r=dict(ctidTraderAccountId=a,symbol=[dict(symbolId=7,symbolName='XAUUSD',enabled=True)]);typ=2115
        elif k==2116:r=dict(ctidTraderAccountId=a,symbol=[dict(symbolId=7,digits=2)]);typ=2117
        elif k==2145:
            typ=2146;ts=list(range(p['fromTimestamp'],p['toTimestamp']+1,MINUTE));last=0;rows=[]
            for t in reversed(ts):rows.append(dict(timestamp=t if not last else t-last,tick=10000000+(1000 if p['type']==2 else 0)));last=t
            r=dict(ctidTraderAccountId=a,hasMore=self.truncate,tickData=rows)
            self.truncate=False
        else:raise AssertionError(k)
        return json.dumps(dict(clientMsgId='wrong' if self.bad else m['clientMsgId'],payloadType=typ,payload=r))

class Collector(unittest.TestCase):
    def setUp(self):
        self.w=Wire();self.c=Client(self.w);self.i=scope('fixture','demo','alias','XAUUSD',7,2)
        self.a=HOUR*400000;self.b=self.a+102*HOUR
        self.cal=dict(start=self.a//MINUTE,end=self.b//MINUTE,sessions=[[self.a//MINUTE,self.b//MINUTE]])
    def auth(self):self.c.authenticate(self.i,1,'id','secret','token','fixture','XAUUSD')
    def test_collection(self):
        self.auth()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'capture';r=collect(self.c,self.cal,self.a,self.b,2,root)
            self.assertEqual(r['paired_h1'],102);self.assertFalse(r['training_qualified'])
            self.assertTrue((root/'result.json').is_file());self.assertNotIn('secret', (root/'scope.json').read_text())
            self.assertTrue(self.w.closed)
    def test_scope(self):
        self.w.trade=True
        with self.assertRaises(RuntimeError):self.auth()
        self.assertTrue(self.w.closed);self.assertEqual(len(self.w.sent),2)
    def test_correlation(self):
        self.w.bad=True
        with self.assertRaises(RuntimeError):self.auth()
        self.assertTrue(self.w.closed)
    def test_order_gate(self):
        with self.assertRaises(ValueError):self.c._call(2106,{})
        self.assertEqual(self.w.sent,[])
    def test_budget_hold(self):
        self.auth();self.w.truncate=True
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'capture'
            with self.assertRaises(ValueError):collect(self.c,self.cal,self.a,self.b,2,root)
            self.assertFalse((root/'result.json').exists());self.assertTrue(self.w.closed)

if __name__=='__main__':unittest.main()
