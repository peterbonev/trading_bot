import io
import json
import time
import unittest
from urllib.parse import urlsplit, parse_qs
from r101.ctrader_auth import AuthError, Tokens, Session, grant_url, extract_code, exchange, select_demo, RESP

REDIRECT='https://example.test/return'
ACCOUNT={'permissionScope':0,'ctidTraderAccount':[{'ctidTraderAccountId':'123','isLive':False,'brokerTitleShort':'Pepperstone'}]}
class HTTP:
    def __init__(self,data): self.data=data
    def open(self,request,timeout): self.url=request.full_url; self.method=request.method; return io.BytesIO(json.dumps(self.data).encode())
class WS:
    def __init__(self): self.sent=[]; self.responses=[]; self.closed=False
    def send(self,s):
        x=json.loads(s); self.sent.append(x); k=x['payloadType']
        if k==51:return
        p=ACCOUNT if k==2149 else {} if k==2100 else {'ctidTraderAccountId':123}
        self.responses.extend([json.dumps({'payloadType':51}),json.dumps({'payloadType':RESP[k],'clientMsgId':x['clientMsgId'],'payload':p})])
    def settimeout(self,n): pass
    def recv(self): return self.responses.pop(0)
    def close(self,**kw):self.closed=True
class Tests(unittest.TestCase):
    def test_scope(self):self.assertEqual(parse_qs(urlsplit(grant_url('id',REDIRECT)).query)['scope'],['accounts'])
    def test_redirect(self):self.assertEqual(extract_code(REDIRECT+'?code=x%2By',REDIRECT),'x+y')
    def test_wrong_redirect(self):
        with self.assertRaises(AuthError):extract_code('https://evil.test/return?code=x',REDIRECT)
    def test_duplicate_code(self):
        with self.assertRaises(AuthError):extract_code(REDIRECT+'?code=a&code=b',REDIRECT)
    def test_denial(self):
        with self.assertRaises(AuthError):extract_code(REDIRECT+'?error=denied&code=x',REDIRECT)
    def test_https(self):
        with self.assertRaises(AuthError):grant_url('id','http://example.test/return')
    def test_exchange(self):
        h=HTTP(dict(accessToken='a',refreshToken='r',tokenType='bearer',expiresIn=100)); t=exchange('id','secret',code='c',redirect=REDIRECT,opener=h)
        self.assertEqual(t.access,'a'); self.assertEqual(h.method,'GET'); self.assertEqual(parse_qs(urlsplit(h.url).query)['grant_type'],['authorization_code']);self.assertNotIn("'a'",repr(t))
    def test_invalid_grant_credentials(self):
        for client,secret in (('', 'secret'),('id','')):
            with self.subTest(client=bool(client),secret=bool(secret)),self.assertRaises(AuthError):
                exchange(client,secret,refresh='r',opener=HTTP({}))
    def test_refresh(self):
        h=HTTP(dict(accessToken='new',refreshToken='rotated',tokenType='bearer',expiresIn=100));self.assertEqual(exchange('id','secret',refresh='old',opener=h).refresh,'rotated')
        self.assertEqual(h.method,'POST');self.assertEqual(parse_qs(urlsplit(h.url).query)['refresh_token'],['old'])
    def test_error_redaction(self):
        with self.assertRaisesRegex(AuthError,'token exchange failed'):exchange('id','secret',refresh='old',opener=HTTP({'errorCode':'secret'}))
    def test_demo(self): self.assertEqual(select_demo(ACCOUNT),123)
    def test_default_optional_fields(self):
        row={'ctidTraderAccountId':'123','brokerTitleShort':'Pepperstone'}
        self.assertEqual(select_demo({'ctidTraderAccount':[row]}),123)
        with self.assertRaises(AuthError):select_demo({'permissionScope':1,'ctidTraderAccount':[row]})
        with self.assertRaises(AuthError):select_demo({'ctidTraderAccount':[]})
    def test_trade_scope(self):
        with self.assertRaises(AuthError):select_demo(dict(ACCOUNT,permissionScope=1))
    def test_live(self):
        with self.assertRaises(AuthError):select_demo(dict(ACCOUNT,ctidTraderAccount=[dict(ACCOUNT['ctidTraderAccount'][0],isLive=True)]))
    def test_omitted_live_flag_uses_proto_default(self):
        self.assertEqual(select_demo(dict(ACCOUNT,ctidTraderAccount=[{'ctidTraderAccountId':123,'brokerTitleShort':'Pepperstone'}])),123)
    def test_mismatch(self):
        with self.assertRaises(AuthError):select_demo(ACCOUNT,456)
    def session(self,w,**kw):return Session('id','secret',Tokens('a','r',time.monotonic()+3600),connector=lambda url,**args:w,heartbeat_seconds=.01,**kw)
    def test_handshake(self):
        w=WS()
        with self.session(w) as s:
            self.assertEqual(s.account,123);s.call(2121,{'ctidTraderAccountId':123});self.assertEqual([x['payloadType'] for x in w.sent if x['payloadType']!=51],[2100,2149,2102,2121])
        self.assertTrue(w.closed)
    def test_order_denied(self):
        with self.session(WS()) as s:
            with self.assertRaises(AuthError):s.call(2106,{'ctidTraderAccountId':123})
    def test_direct_send_order_allowlist(self):
        with self.session(WS()) as s:
            for kind in (2106,2108,2109,2110,2111):
                with self.subTest(kind=kind),self.assertRaises(AuthError):
                    s.send({'clientMsgId':'x','payloadType':kind,'payload':{'ctidTraderAccountId':123}})
    def test_request_correlation_mismatch_fails_closed(self):
        w=WS()
        original=w.send
        def mismatched_send(raw):
            request=json.loads(raw)
            if request['payloadType']==2121:
                w.sent.append(request)
                w.responses.append(json.dumps({'payloadType':2122,'clientMsgId':'not-the-request','payload':{'ctidTraderAccountId':123}}))
            else: original(raw)
        w.send=mismatched_send
        with self.session(w,request_timeout_seconds=.03) as s:
            with self.assertRaises(AuthError):s.call(2121,{'ctidTraderAccountId':123})
            self.assertTrue(s.stop.is_set())
    def test_wrong_request_account(self):
        with self.session(WS()) as s:
            with self.assertRaises(AuthError):s.call(2145,{'ctidTraderAccountId':456})
    def test_heartbeat(self):
        w=WS()
        with self.session(w):time.sleep(.06)
        heartbeats=[x for x in w.sent if x['payloadType']==51]
        self.assertTrue(heartbeats)
        self.assertTrue(all(isinstance(x.get('clientMsgId'),str) and x['clientMsgId'] and isinstance(x.get('payload'),dict) for x in heartbeats))
    def test_revocation(self):
        w=WS()
        with self.session(w) as s:
            w.responses.append(json.dumps({'payloadType':2147}))
            with self.assertRaises(AuthError):s.call(2121,{'ctidTraderAccountId':123})
            self.assertTrue(s.stop.is_set())
if __name__=='__main__':unittest.main()
