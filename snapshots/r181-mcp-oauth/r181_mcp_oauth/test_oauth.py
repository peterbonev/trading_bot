import unittest, tempfile, pathlib, os, io, json, hashlib, base64, time
from unittest.mock import patch
import ctrader_mcp_oauth as m

class Transport:
    def __init__(self,pages,version='2025-06-18',badid=False):self.pages=iter(pages);self.calls=[];self.version=version;self.badid=badid
    def __call__(self,url,q,h,expected=None):
        self.calls.append((q.copy(),h.copy()));method=q['method']
        if method=='initialize':return {'jsonrpc':'2.0','id':99 if self.badid else q['id'],'result':{'protocolVersion':self.version,'capabilities':{'tools':{}}}},{'Mcp-Session-Id':'fixture'}
        assert h['Mcp-Session-Id']=='fixture' and h['MCP-Protocol-Version']==self.version
        if method=='notifications/initialized':return {},{}
        assert method=='tools/list'
        return {'jsonrpc':'2.0','id':q['id'],'result':next(self.pages)},{}
def tool(name):return {'name':name,'inputSchema':{'type':'object'}}
class Tests(unittest.TestCase):
    def test_pkce(self):
        v,c=m.pkce();self.assertTrue(43<=len(v)<=128);self.assertEqual(c,m.b64(hashlib.sha256(v.encode()).digest()));self.assertNotEqual(v,m.pkce()[0])
    def test_callback(self):
        self.assertEqual(m.callback_values('/callback?state=x&code=c','x'),{'code':'c'})
        for p in ['/callback?state=y&code=c','/callback?state=x&state=x&code=c','/callback?state=x&code=c&code=d','/other?state=x&code=c','https://other.invalid/callback?state=x&code=c']:self.assertIsNone(m.callback_values(p,'x'))
    def test_denial(self):self.assertIn('error',m.callback_values('/callback?state=x&error=access_denied','x'))
    def test_sse(self):
        s=io.BytesIO(b'data: {"jsonrpc":"2.0","id":1,"result":{}}\n\ndata: {"jsonrpc":"2.0",\ndata: "id":2,"result":{"a":1}}\n\n');self.assertEqual(m.read_sse(s,2)['result'],{'a':1})
    def test_sse_wrong_id(self):
        with self.assertRaises(ValueError):m.read_sse(io.BytesIO(b'data: {"id":99,"result":{}}\n\n'),1)
    def test_endpoint_denial(self):
        with self.assertRaises(ValueError):m.request('https://example.invalid/')
    def test_discovery(self):
        t=Transport([{'tools':[tool('fixture_a')],'nextCursor':'next'},{'tools':[tool('fixture_b')]}]);r=m.discover_manifest('synthetic',t);self.assertEqual(len(r['tools']),2);self.assertFalse(r['account_verified']);self.assertEqual(r['tools_called'],0);self.assertEqual([q['method'] for q,h in t.calls],['initialize','notifications/initialized','tools/list','tools/list']);self.assertEqual(t.calls[-1][0]['params'],{'cursor':'next'})
    def test_duplicate(self):
        with self.assertRaises(RuntimeError):m.discover_manifest('synthetic',Transport([{'tools':[tool('x'),tool('x')]}]))
    def test_cursor_loop(self):
        with self.assertRaises(RuntimeError):m.discover_manifest('synthetic',Transport([{'tools':[],'nextCursor':'x'},{'tools':[],'nextCursor':'x'}]))
    def test_bad_negotiation(self):
        for t in [Transport([],version='future'),Transport([],badid=True)]:
            with self.assertRaises(RuntimeError):m.discover_manifest('synthetic',t)
    def test_malformed_schema(self):
        with self.assertRaises(RuntimeError):m.discover_manifest('synthetic',Transport([{'tools':[{'name':'x'}]}]))
    def test_private_files(self):
        with tempfile.TemporaryDirectory() as d,patch.object(m,'STATE_DIR',pathlib.Path(d)/'state'):
            p=m.STATE_DIR/'client.json';m.private_save(p,{'client_id':'fake'});self.assertEqual(p.stat().st_mode&0o777,0o600);self.assertEqual(m.private_load(p)['client_id'],'fake');p.chmod(0o644)
            with self.assertRaises(RuntimeError):m.private_load(p)
            p.unlink();p.symlink_to('/etc/passwd')
            with self.assertRaises(OSError):m.private_load(p)
    def test_token_binding_refresh_rotation(self):
        with tempfile.TemporaryDirectory() as d,patch.object(m,'STATE_DIR',pathlib.Path(d)/'state'):
            m.save_tokens({'access_token':'fake','token_type':'Bearer','refresh_token':'fake_refresh','expires_in':60},client='fixture_client');p=m.STATE_DIR/'tokens.json';a=m.private_load(p);self.assertEqual(a['client_id'],'fixture_client');self.assertGreater(a['expires_at'],time.time());m.save_tokens({'access_token':'new','token_type':'Bearer'},a);b=m.private_load(p);self.assertEqual(b['refresh_token'],'fake_refresh');self.assertEqual(b['client_id'],'fixture_client')
    def test_expired_no_transport(self):
        with tempfile.TemporaryDirectory() as d,patch.object(m,'STATE_DIR',pathlib.Path(d)/'state'):
            m.private_save(m.STATE_DIR/'client.json',{'client_id':'fixture'});m.private_save(m.STATE_DIR/'tokens.json',{'client_id':'fixture','access_token':'fake','expires_at':0});
            with patch.object(m,'request',side_effect=AssertionError('network')):
                with self.assertRaisesRegex(RuntimeError,'expired'):m.discover()
if __name__=='__main__':unittest.main(verbosity=2)
