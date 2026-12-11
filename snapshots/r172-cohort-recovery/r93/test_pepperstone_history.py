import unittest
from pepperstone_history import Provider, decode
from tick_store import Stream

class ProviderTests(unittest.TestCase):
    def test_wire(self):
        p=decode({'hasMore':False,'tickData':[{'timestamp':'19','tick':'101001'},{'timestamp':'-9','tick':'101000'}]},10,20)
        self.assertEqual(p.rows,((10,101000,-1),(19,101001,-1)))
        self.assertEqual(len(p.source_sha256),64);self.assertFalse(p.has_more)
    def test_flags(self):
        for x in ({'tickData':[]},{'hasMore':0,'tickData':[]},{'hasMore':True}):
            with self.assertRaises(ValueError):decode(x,10,20)
    def test_empty_and_truncated(self):
        self.assertEqual(decode({'hasMore':False,'tickData':[]},10,20).rows,())
        self.assertTrue(decode({'hasMore':True,'tickData':[]},10,20).has_more)
    def test_positive_delta(self):
        with self.assertRaises(ValueError):decode({'hasMore':False,'tickData':[{'timestamp':10,'tick':1},{'timestamp':1,'tick':1}]},10,20)
    def test_request(self):
        sent=[]
        def req(ws,k,p):sent.append((k,p));return {'ctidTraderAccountId':42,'hasMore':False,'tickData':[]}
        p=Provider(None,42,7,'spec1',req)
        p(Stream('pepperstone_demo','XAUUSD','ask','spec1',100000,1),10,20)
        self.assertEqual(sent,[(2145,dict(ctidTraderAccountId=42,symbolId=7,type=2,fromTimestamp=10,toTimestamp=19))])
    def test_identity(self):
        p=Provider(None,42,7,'spec1',lambda *a:self.fail('unexpected request'))
        for s in (Stream('live','XAUUSD','bid','spec1',100000,1),Stream('pepperstone_demo','XAUUSD','bid','spec2',100000,1),Stream('pepperstone_demo','XAUUSD','bid','spec1',100,1)):
            with self.assertRaises(ValueError):p(s,10,20)
    def test_account_mismatch(self):
        p=Provider(None,42,7,'spec1',lambda *a:{'ctidTraderAccountId':43,'hasMore':False,'tickData':[]})
        with self.assertRaises(ValueError):p(Stream('pepperstone_demo','XAUUSD','bid','spec1',100000,1),10,20)

if __name__=='__main__':unittest.main()
