"""Read-only demo OAuth and cTrader JSON session. No order messages."""
import getpass
import json
import os
import ssl
import threading
import time
import urllib.parse as u
import urllib.request as req
import uuid
from dataclasses import dataclass, field

GRANT = 'https://id.ctrader.com/my/settings/openapi/grantingaccess/'
TOKEN = 'https://openapi.ctrader.com/apps/token'
DEMO = 'wss://demo.ctraderapi.com:5036'
RESP = {2100:2101, 2149:2150, 2102:2103, 2112:2113, 2114:2115, 2116:2117, 2121:2122, 2145:2146}
FATAL = {50, 2142, 2147, 2148, 2164}

class AuthError(RuntimeError): pass

class NoRedirect(req.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise AuthError('token endpoint redirect rejected')

def grant_url(client, redirect):
    p = u.urlsplit(redirect)
    if not client or p.scheme != 'https' or not p.hostname or p.username or p.password or p.query or p.fragment:
        raise AuthError('registered HTTPS redirect required (no query or fragment)')
    return GRANT+'?'+u.urlencode(dict(client_id=client, redirect_uri=redirect, scope='accounts', product='web'))

def extract_code(returned, redirect):
    p, r = u.urlsplit(returned), u.urlsplit(redirect)
    if (p.scheme,p.netloc,p.path) != (r.scheme,r.netloc,r.path) or p.fragment:
        raise AuthError('redirect mismatch')
    q = u.parse_qs(p.query, keep_blank_values=True)
    if 'error' in q or len(q.get('code', [])) != 1 or not q['code'][0]:
        raise AuthError('authorization code missing or consent denied')
    return q['code'][0]

@dataclass(frozen=True)
class Tokens:
    access: str = field(repr=False)
    refresh: str = field(repr=False)
    expires: float

def exchange(client, secret, *, code=None, redirect=None, refresh=None, opener=None):
    if not client or not secret or bool(code)==bool(refresh): raise AuthError('invalid token grant')
    if code:
        grant_url(client,redirect)
        params = dict(grant_type='authorization_code',code=code,redirect_uri=redirect)
    else: params = dict(grant_type='refresh_token',refresh_token=refresh)
    params.update(client_id=client,client_secret=secret)
    try:
        opener = opener or req.build_opener(NoRedirect(),req.HTTPSHandler(context=ssl.create_default_context()))
        with opener.open(req.Request(TOKEN+'?'+u.urlencode(params),headers={'Accept':'application/json','Cache-Control':'no-store'}),timeout=15) as f:
            data=json.loads(f.read(65537))
        if data.get('errorCode') or data.get('error') or str(data.get('tokenType','')).lower()!='bearer': raise ValueError()
        a,r,n = data['accessToken'],data['refreshToken'],data['expiresIn']
        if not isinstance(a,str) or not a or not isinstance(r,str) or not r or type(n) is not int or n<=0: raise ValueError()
        return Tokens(a,r,time.monotonic()+n)
    except Exception:
        raise AuthError('token exchange failed; check application approval, consent or refresh validity') from None

def token_input(client,secret):
    # No disk persistence: a rotated refresh token is retained only in this process.
    refresh=os.getenv('CTRADER_REFRESH_TOKEN')
    if refresh: return exchange(client,secret,refresh=refresh)
    access=os.getenv('CTRADER_ACCESS_TOKEN')
    if access: return Tokens(access,'',float('inf'))
    redirect=os.getenv('CTRADER_REDIRECT_URI') or input('Registered HTTPS redirect URI: ').strip()
    print('Open this URL in your browser and grant accounts (view-only) access:\n'+grant_url(client,redirect),flush=True)
    returned=getpass.getpass('Paste full redirect URL (hidden): ')
    return exchange(client,secret,code=extract_code(returned,redirect),redirect=redirect)

def account_id(value):
    if type(value) is int and value>0: return value
    if isinstance(value,str) and value.isascii() and value.isdecimal() and int(value)>0: return int(value)
    raise AuthError('invalid account identity')

def select_demo(payload, expected=None):
    scope=payload.get('permissionScope')
    if type(scope) is bool or scope not in (0,'0','SCOPE_VIEW'): raise AuthError('explicit view-only scope required')
    rows=payload.get('ctidTraderAccount',[])
    choices=[account_id(x['ctidTraderAccountId']) for x in rows if x.get('isLive') is False and 'pepperstone' in str(x.get('brokerTitleShort','')).lower()]
    if expected is not None: choices=[x for x in choices if x==account_id(expected)]
    if len(choices)!=1: raise AuthError('exactly one explicitly identified Pepperstone demo account required')
    return choices[0]

class Session:
    def __init__(self, client, secret, tokens, expected=None, connector=None, heartbeat_seconds=8):
        if connector is None:
            import websocket
            connector=websocket.create_connection
        self.client,self.secret,self.tokens,self.expected=client,secret,tokens,expected
        self.connector=connector; self.interval=heartbeat_seconds
        self.ws=None; self.account=None; self.stop=threading.Event(); self.lock=threading.Lock(); self.thread=None
    def send(self,message):
        with self.lock: self.ws.send(json.dumps(message,separators=(',',':')))
    def beat(self):
        while not self.stop.wait(self.interval):
            try: self.send({'payloadType':51,'payload':{}})
            except Exception: self.stop.set(); return
    def wire(self,kind,payload):
        if kind not in RESP or self.stop.is_set(): raise AuthError('session unavailable or request prohibited')
        ident=uuid.uuid4().hex; end=time.monotonic()+15
        try:
            self.send(dict(clientMsgId=ident,payloadType=kind,payload=payload))
            while time.monotonic()<end and not self.stop.is_set():
                self.ws.settimeout(max(.01,end-time.monotonic()))
                msg=json.loads(self.ws.recv()); typ=int(msg['payloadType'])
                if typ in FATAL: raise AuthError('broker error or session revoked')
                if typ==RESP[kind] and msg.get('clientMsgId')==ident: return msg.get('payload',{})
        except Exception:
            self.stop.set(); raise AuthError('broker request failed; session must be reopened') from None
        self.stop.set(); raise AuthError('response timeout')
    def open(self):
        self.close(); self.stop=threading.Event()
        if time.monotonic()+60>=self.tokens.expires:
            if not self.tokens.refresh: raise AuthError('expired token; authorize again')
            self.tokens=exchange(self.client,self.secret,refresh=self.tokens.refresh)
        try:
            self.ws=self.connector(DEMO,timeout=8,enable_multithread=True,sslopt={'cert_reqs':ssl.CERT_REQUIRED,'check_hostname':True})
            self.thread=threading.Thread(target=self.beat,daemon=True); self.thread.start()
            self.wire(2100,dict(clientId=self.client,clientSecret=self.secret))
            self.account=select_demo(self.wire(2149,dict(accessToken=self.tokens.access)),self.expected)
            self.expected=self.account
            self.bound(self.wire(2102,dict(ctidTraderAccountId=self.account,accessToken=self.tokens.access)))
            return self
        except Exception:
            self.close(); raise AuthError('demo authorization failed') from None
    def bound(self,payload):
        if account_id(payload.get('ctidTraderAccountId'))!=self.account: raise AuthError('response account mismatch')
        return payload
    def call(self,kind,payload):
        if kind not in (2112,2114,2116,2121,2145) or self.account is None: raise AuthError('account request prohibited')
        if account_id(payload.get('ctidTraderAccountId'))!=self.account: raise AuthError('request account mismatch')
        if time.monotonic()+60>=self.tokens.expires: self.open()
        return self.bound(self.wire(kind,payload))
    def close(self):
        self.stop.set()
        if self.thread is not None: self.thread.join(timeout=20); self.thread=None
        if self.ws is not None:
            try: self.ws.close(timeout=1)
            except Exception: pass
        self.ws=None; self.account=None
    def __enter__(self): return self.open()
    def __exit__(self,*args): self.close()


def session_input():
    c=os.getenv('CTRADER_CLIENT_ID') or input('Approved client ID: ').strip()
    s=os.getenv('CTRADER_CLIENT_SECRET') or getpass.getpass('Client secret: ')
    return Session(c,s,token_input(c,s),os.getenv('CTRADER_ACCOUNT_ID'))

if __name__=='__main__':
    try:
        with session_input() as session:
            session.call(2121,{'ctidTraderAccountId':session.account})
            print('PEPPERSTONE_DEMO_READ_ONLY_AUTH_PASS')
    except Exception:
        print('PEPPERSTONE_DEMO_AUTH_BLOCKED'); raise SystemExit(2) from None
