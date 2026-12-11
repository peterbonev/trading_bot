import json,unittest
from unittest.mock import patch
from pepperstone_probe import *
class Fake:
    def __init__(self):self.sent=[];self.last=None
    def send(self,s):self.last=json.loads(s);self.sent.append(self.last['payloadType'])
    def recv(self):
        k=self.last['payloadType'];p=self.last['payload'];a={'ctidTraderAccountId':42};start=1000
        data={2100:{},2149:{'permissionScope':0,'ctidTraderAccount':[{'ctidTraderAccountId':42,'isLive':False,'brokerTitleShort':'Pepperstone'}]},2102:a,2114:{**a,'symbol':[{'symbolName':'XAUUSD','symbolId':1},{'symbolName':'XAGUSD','symbolId':2}]},2116:{**a,'symbol':[{'symbolId':1},{'symbolId':2}]},2145:{**a,'hasMore':False,'tickData':[{'timestamp':start,'tick':200000}]}}
        return json.dumps({'clientMsgId':self.last['clientMsgId'],'payloadType':RESP[k],'payload':data[k]})
class T(unittest.TestCase):
    def row(self,**kw):return {'ctidTraderAccountId':42,'isLive':False,'brokerTitleShort':'Pepperstone',**kw}
    def test_pipeline(self):
        f=Fake()
        with patch('pepperstone_probe.time.sleep'):r=run(f,'fake','fake','fake',1000,2000)
        self.assertEqual(f.sent,[2100,2149,2102,2114,2116,2145,2145,2145,2145]);self.assertEqual(len(r['ticks']),2)
    def test_order(self):
        f=Fake()
        with self.assertRaises(ValueError):call(f,2106,{})
        self.assertEqual(f.sent,[])
    def test_live(self):
        with self.assertRaises(ValueError):select_demo({'permissionScope':0,'ctidTraderAccount':[self.row(isLive=True)]})
    def test_scope(self):
        with self.assertRaises(ValueError):select_demo({'permissionScope':1,'ctidTraderAccount':[self.row()]})
    def test_unknown_scope(self):
        with self.assertRaises(ValueError):select_demo({'ctidTraderAccount':[self.row()]})
    def test_unknown_environment(self):
        x=self.row();del x['isLive']
        with self.assertRaises(ValueError):select_demo({'permissionScope':0,'ctidTraderAccount':[x]})
    def test_other_broker(self):
        with self.assertRaises(ValueError):select_demo({'permissionScope':0,'ctidTraderAccount':[self.row(brokerTitleShort='Other')]})
    def test_multiple(self):
        with self.assertRaises(ValueError):select_demo({'permissionScope':0,'ctidTraderAccount':[self.row(),self.row(ctidTraderAccountId=43)]})
    def test_select(self):self.assertEqual(select_demo({'permissionScope':0,'ctidTraderAccount':[self.row(),self.row(ctidTraderAccountId=43)]},43),43)
    def test_mismatch(self):
        with self.assertRaises(ValueError):check_account({'ctidTraderAccountId':43},42)
    def test_window(self):
        f=Fake()
        with self.assertRaises(ValueError):run(f,'a','b','c',0,604800001)
        self.assertEqual(f.sent,[])
    def test_truncated(self):
        class Truncated(Fake):
            def recv(self):
                s=json.loads(super().recv());
                if self.last['payloadType']==2145:s['payload']['hasMore']=True
                return json.dumps(s)
        with self.assertRaisesRegex(ValueError,'incomplete'):run(Truncated(),'a','b','c',1000,2000)
    def test_empty(self):
        class Empty(Fake):
            def recv(self):
                s=json.loads(super().recv());
                if self.last['payloadType']==2145:s['payload']['tickData']=[]
                return json.dumps(s)
        with self.assertRaisesRegex(ValueError,'Empty'):run(Empty(),'a','b','c',1000,2000)
if __name__=='__main__':unittest.main()
