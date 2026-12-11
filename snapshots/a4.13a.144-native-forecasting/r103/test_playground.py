import json
import unittest
from r103.playground import credentials, verify

class Fake:
    account = 123
    def __init__(self, mode): self.mode=mode; self.calls=[]
    def __enter__(self):
        if self.mode=='connect': raise RuntimeError('private secret')
        return self
    def __exit__(self,*args):
        if self.mode=='close': raise RuntimeError('private secret')
    def call(self,kind,payload):
        self.calls.append((kind,payload))
        if self.mode=='read': raise RuntimeError('private secret')

class Tests(unittest.TestCase):
    def test_injected(self):
        env=dict(CTRADER_CLIENT_ID='c',CTRADER_CLIENT_SECRET='s',CTRADER_ACCESS_TOKEN='t',CTRADER_ACCOUNT_ID='1')
        def no(*a): raise AssertionError('unexpected prompt')
        self.assertEqual(credentials(env,no,no),('c','s','t','1'))
    def test_masked(self):
        plain=iter(['c','']); masked=iter(['s','t'])
        self.assertEqual(credentials({},lambda _:next(plain),lambda _:next(masked)),('c','s','t',None))
    def test_missing(self):
        with self.assertRaises(ValueError): credentials({},lambda _:'',lambda _:'')
    def check_mode(self,mode):
        fake=Fake(mode); result=verify('c','private secret','t','123',lambda *a:fake,lambda *a:a)
        self.assertNotIn('private secret',json.dumps(result));self.assertEqual(result['orders_sent'],0)
        return result,fake
    def test_pass(self):
        r,f=self.check_mode('ok'); self.assertEqual(r['decision'],'AUTHENTICATED_DEMO_PASS');self.assertEqual(f.calls,[(2121,{'ctidTraderAccountId':123})])
    def test_handshake_block(self):
        r,f=self.check_mode('connect'); self.assertFalse(r['authenticated_demo']);self.assertEqual(r['stage'],'DEMO_HANDSHAKE');self.assertEqual(f.calls,[])
    def test_read_block(self):
        r,_=self.check_mode('read');self.assertTrue(r['authenticated_demo']);self.assertFalse(r['read_only_request']);self.assertEqual(r['decision'],'HOLD')
    def test_close_block(self):
        r,_=self.check_mode('close');self.assertEqual(r['decision'],'HOLD')

if __name__=='__main__':unittest.main()
