#!/usr/bin/env python3
"""Read-only cTrader MCP discovery. Run locally on the browser machine.
OAuth grants may include trading access; this script never invokes tools/call.
"""
import argparse, base64, hashlib, hmac, http.server, json, os, secrets, stat, time
import urllib.parse as u, urllib.request as r, urllib.error as err, webbrowser
from pathlib import Path

RESOURCE='https://mcp.ctrader.com/trading/mcp'
ISSUER='https://hydra-live.pl.spotwa.re'
REDIRECT='http://127.0.0.1:8765/callback'
SCOPES='openid offline_access trading'
STATE_DIR=Path.home()/'.ctrader-mcp-r181'
VERSIONS={'2025-03-26','2025-06-18','2025-11-25'}
MAX_BODY=2*1024*1024
class NoRedirect(r.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None
OPENER=r.build_opener(NoRedirect())
def request(url, data=None, headers=None, form=False, expected=None):
    if url not in {RESOURCE,ISSUER+'/.well-known/oauth-authorization-server',ISSUER+'/oauth2/register',ISSUER+'/oauth2/token','https://mcp.ctrader.com/.well-known/oauth-protected-resource/trading/mcp'}:raise ValueError('Unexpected endpoint')
    headers=dict(headers or {})
    if data is not None:
        data=(u.urlencode(data) if form else json.dumps(data)).encode()
        headers['Content-Type']='application/x-www-form-urlencoded' if form else 'application/json'
    with OPENER.open(r.Request(url,data=data,headers=headers),timeout=15) as res:
        if 'text/event-stream' in res.headers.get('Content-Type',''):
            return read_sse(res,expected),dict(res.headers.items())
        raw=res.read(2*1024*1024+1)
        if len(raw)>2*1024*1024: raise ValueError('Response too large')
        return json.loads(raw) if raw else {},dict(res.headers.items())
def read_sse(stream,expected):
    size=0;parts=[]
    for _ in range(512):
        line=stream.readline(MAX_BODY+1);size+=len(line)
        if size>MAX_BODY:raise ValueError('SSE limit')
        if not line:break
        if line in (b'\n',b'\r\n'):
            if parts:
                obj=json.loads(b'\n'.join(parts));parts=[]
                if obj.get('id')==expected and ('result' in obj or 'error' in obj):return obj
        elif line.startswith(b'data:'):parts.append(line[5:].strip())
    raise ValueError('SSE response missing')
def private_load(path):
    if STATE_DIR.is_symlink() or STATE_DIR.stat().st_mode & 0o077:raise RuntimeError('Private directory required')
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW)
    with os.fdopen(fd,'r') as f:
        s=os.fstat(f.fileno())
        if not stat.S_ISREG(s.st_mode) or s.st_mode&0o077 or s.st_uid!=os.getuid() or s.st_size>MAX_BODY:raise RuntimeError('Private file required')
        return json.load(f)
def b64(b):return base64.urlsafe_b64encode(b).rstrip(b'=').decode()
def pkce():
    verifier=b64(secrets.token_bytes(48));return verifier,b64(hashlib.sha256(verifier.encode()).digest())
def private_save(path,obj,replace=False):
    STATE_DIR.mkdir(mode=0o700,exist_ok=True)
    if STATE_DIR.is_symlink() or STATE_DIR.stat().st_mode & 0o077: raise RuntimeError('Private directory required')
    if replace:
        temp=path.with_name(path.name+'.'+secrets.token_hex(8));private_save(temp,obj);os.replace(temp,path)
    else:
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'w') as f:json.dump(obj,f);f.flush();os.fsync(f.fileno())
def metadata():
    p,_=request('https://mcp.ctrader.com/.well-known/oauth-protected-resource/trading/mcp')
    if p.get('resource')!=RESOURCE or ISSUER not in p.get('authorization_servers',[]):raise RuntimeError('Resource metadata mismatch')
    m,_=request(ISSUER+'/.well-known/oauth-authorization-server')
    for key,suffix in [('issuer',''),('registration_endpoint','/oauth2/register'),('authorization_endpoint','/oauth2/auth'),('token_endpoint','/oauth2/token')]:
        if m.get(key)!=ISSUER+suffix:raise RuntimeError('Unexpected OAuth endpoint')
    if 'S256' not in m.get('code_challenge_methods_supported',[]):raise RuntimeError('PKCE S256 missing')
    return m
def registration():
    p=STATE_DIR/'client.json'
    if p.exists():
        d=private_load(p)
    else:
        d,_=request(ISSUER+'/oauth2/register',{'client_name':'R181 IC Markets demo read-only research','redirect_uris':[REDIRECT],'grant_types':['authorization_code','refresh_token'],'response_types':['code'],'token_endpoint_auth_method':'none','scope':SCOPES})
        if not d.get('client_id') or d.get('token_endpoint_auth_method')!='none':raise RuntimeError('Unexpected registration response')
        private_save(p,{'client_id':d['client_id'],'redirect_uris':[REDIRECT],'token_endpoint_auth_method':'none'})
    if d.get('redirect_uris')!=[REDIRECT] or d.get('token_endpoint_auth_method')!='none' or not d.get('client_id'):raise RuntimeError('Invalid registration')
    return d['client_id']
def callback_values(path,state):
    p=u.urlsplit(path)
    if p.path!='/callback' or p.netloc:return None
    q=u.parse_qs(p.query,keep_blank_values=True)
    if len(q.get('state',[]))!=1 or not hmac.compare_digest(q['state'][0],state):return None
    if q.get('error'):return {'error':'Authorization denied or failed'}
    if len(q.get('code',[]))!=1 or not q['code'][0]:return None
    return {'code':q['code'][0]}
def authorize():
    metadata();client=registration();verifier,challenge=pkce();state=secrets.token_urlsafe(32);received={}
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self,*a):pass
        def do_GET(self):
            if self.headers.get('Host')!='127.0.0.1:8765':self.send_error(400);return
            v=callback_values(self.path,state)
            if v is None:self.send_error(400,'Invalid callback');return
            received.update(v);self.send_response(200);self.send_header('Content-Type','text/plain; charset=utf-8');self.send_header('Cache-Control','no-store');self.end_headers();self.wfile.write(b'Callback received. Return to your terminal. No trade has been submitted.')
    with http.server.HTTPServer(('127.0.0.1',8765),Handler) as server:
        server.timeout=1
        url=ISSUER+'/oauth2/auth?'+u.urlencode({'client_id':client,'redirect_uri':REDIRECT,'response_type':'code','scope':SCOPES,'state':state,'code_challenge':challenge,'code_challenge_method':'S256','resource':RESOURCE})
        print('Select ONLY the IC Markets demo account in the browser. Do not approve live-account access.')
        print('If the browser does not open, visit this one-time authorization URL locally:\n'+url,flush=True)
        webbrowser.open(url)
        deadline=time.monotonic()+240
        while not received and time.monotonic()<deadline:server.handle_request()
    if 'code' not in received:raise RuntimeError(received.get('error','Authorization timed out'))
    d,_=request(ISSUER+'/oauth2/token',{'grant_type':'authorization_code','client_id':client,'code':received['code'],'redirect_uri':REDIRECT,'code_verifier':verifier,'resource':RESOURCE},form=True)
    save_tokens(d,client=client);print('Token exchange successful; tokens stored locally. Account identity remains unverified.')
def save_tokens(d,previous=None,client=None):
    if not d.get('access_token') or str(d.get('token_type','')).lower()!='bearer':raise RuntimeError('Invalid token response')
    if previous and not d.get('refresh_token') and previous.get('refresh_token'):d['refresh_token']=previous['refresh_token']
    d['client_id']=client or (previous or {}).get('client_id')
    if isinstance(d.get('expires_in'),int) and d['expires_in']>0:d['expires_at']=int(time.time())+d['expires_in']
    private_save(STATE_DIR/'tokens.json',d,replace=True)
def refresh():
    metadata();client=registration();old=private_load(STATE_DIR/'tokens.json')
    if old.get('client_id')!=client:raise RuntimeError('Client binding mismatch; authorize again')
    if not old.get('refresh_token'):raise RuntimeError('No refresh token issued')
    d,_=request(ISSUER+'/oauth2/token',{'grant_type':'refresh_token','client_id':client,'refresh_token':old['refresh_token'],'resource':RESOURCE},form=True)
    save_tokens(d,old);print('Refresh successful; no broker operation invoked.')
def discover_manifest(token,transport=None):
    transport=transport or request
    h={'Authorization':'Bearer '+token,'Accept':'application/json, text/event-stream'}
    seq=0
    def rpc(method,params=None):
        nonlocal seq
        if method not in {'initialize','notifications/initialized','tools/list'}:raise RuntimeError('Method denied')
        q={'jsonrpc':'2.0','method':method}
        if method!='notifications/initialized':seq+=1;q['id']=seq
        if params is not None:q['params']=params
        obj,headers=transport(RESOURCE,q,h,expected=q.get('id'))
        if 'error' in obj:raise RuntimeError('MCP request rejected')
        if 'id' in q and (obj.get('jsonrpc')!='2.0' or obj.get('id')!=q['id'] or not isinstance(obj.get('result'),dict)):raise RuntimeError('MCP response mismatch')
        return obj.get('result',{}),{k.lower():v for k,v in headers.items()}
    result,headers=rpc('initialize',{'protocolVersion':'2025-06-18','capabilities':{},'clientInfo':{'name':'R181-readonly','version':'2.0'}})
    version=result.get('protocolVersion')
    if version not in VERSIONS or not isinstance(result.get('capabilities',{}).get('tools'),dict):raise RuntimeError('MCP negotiation failed')
    h['MCP-Protocol-Version']=version
    if headers.get('mcp-session-id'):h['Mcp-Session-Id']=headers['mcp-session-id']
    rpc('notifications/initialized');seen=set();cursors=set();tools=[];params={}
    for _ in range(20):
        page,_=rpc('tools/list',params)
        if not isinstance(page.get('tools'),list):raise RuntimeError('Invalid tools list')
        for tool in page['tools']:
            name=tool.get('name')
            if not isinstance(name,str) or not name or name in seen or not isinstance(tool.get('inputSchema'),dict):raise RuntimeError('Invalid tool schema')
            seen.add(name);tools.append(tool)
            if len(tools)>500:raise RuntimeError('Tool limit')
        cur=page.get('nextCursor')
        if cur is None:return {'protocol':version,'tools':tools,'account_verified':False,'tools_called':0}
        if not isinstance(cur,str) or not cur or cur in cursors:raise RuntimeError('Invalid cursor')
        cursors.add(cur);params={'cursor':cur}
    raise RuntimeError('Page limit')
def discover():
    d=private_load(STATE_DIR/'tokens.json')
    if d.get('client_id')!=private_load(STATE_DIR/'client.json').get('client_id'):raise RuntimeError('Client binding mismatch; authorize again')
    if d.get('expires_at',float('inf'))<=time.time():raise RuntimeError('Token expired')
    result=discover_manifest(d['access_token'])
    private_save(STATE_DIR/'tool_manifest.json',result,replace=True)
    print('MCP discovery PASS:',len(result['tools']),'tools; zero tool calls; manifest stored privately.')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['authorize','discover','refresh']);a=p.parse_args()
    try:globals()[a.action]()
    except err.HTTPError as e: print('HOLD HTTP',e.code);raise SystemExit(2)
    except (OSError,ValueError,RuntimeError,KeyError) as e:print('HOLD',type(e).__name__);raise SystemExit(2)
