"""Local demo/view-only JSON history collector. No execution commands."""
import json
import os
import ssl
import time
import uuid
from pathlib import Path
from ctrader_historical_sides import need, pos, pin, requests, subdivide, decode, audit

ENDPOINT='wss://demo.ctraderapi.com:5036'
TYPES={2100:2101,2149:2150,2102:2103,2114:2115,2116:2117,2145:2146}

class Client:
    def __init__(self,wire):
        self.wire=wire;self.ready=False;self.dead=False;self.account=None
        self.identity=None;self.metadata=None;self.last_history=None
    def close(self):
        self.dead=True;self.ready=False
        self.wire.close()
    def _call(self,kind,payload):
        need(not self.dead and kind in TYPES,'read-only command gate')
        mid=uuid.uuid4().hex
        try:
            self.wire.send(json.dumps(dict(clientMsgId=mid,payloadType=kind,payload=payload)))
            end=time.monotonic()+8
            while time.monotonic()<end:
                self.wire.settimeout(max(.001,end-time.monotonic()))
                raw=self.wire.recv()
                need(type(raw) is str and 0<len(raw)<=32*1024*1024,'response bounds')
                msg=json.loads(raw)
                if msg.get('payloadType')==51:continue
                need(msg.get('clientMsgId')==mid and msg.get('payloadType')==TYPES[kind] and
                     type(msg.get('payload',{})) is dict,'unexpected response; stop session')
                return msg
            raise ValueError('response timeout')
        except Exception:
            self.close()
            raise RuntimeError('cTrader request failed; session closed') from None
    def authenticate(self,identity,account,client_id,client_secret,token,broker_title,wire_symbol):
        need(not self.ready and not self.dead and identity['environment']=='demo' and pos(account) and
             all(type(x) is str and x.strip() for x in (client_id,client_secret,token,broker_title,wire_symbol)), 'demo credentials/scope')
        try:
            self._call(2100,dict(clientId=client_id,clientSecret=client_secret))
            a=self._call(2149,dict(accessToken=token))['payload']
            need(type(a.get('permissionScope')) is int and a['permissionScope']==0 or
                 a.get('permissionScope')=='SCOPE_VIEW','view-only token required')
            found=[x for x in a['ctidTraderAccount'] if x['ctidTraderAccountId']==account]
            need(len(found)==1 and found[0].get('isLive') is False and
                 found[0].get('brokerTitleShort')==broker_title,'account/broker/environment mismatch')
            b=self._call(2102,dict(ctidTraderAccountId=account,accessToken=token))['payload']
            need(b['ctidTraderAccountId']==account,'account auth mismatch')
            light=self._call(2114,dict(ctidTraderAccountId=account))['payload']
            full=self._call(2116,dict(ctidTraderAccountId=account,symbolId=[identity['symbol_id']]))['payload']
            need(light['ctidTraderAccountId']==full['ctidTraderAccountId']==account,'symbol account mismatch')
            ls=[x for x in light['symbol'] if x['symbolId']==identity['symbol_id']]
            fs=[x for x in full['symbol'] if x['symbolId']==identity['symbol_id']]
            need(len(ls)==len(fs)==1 and ls[0].get('symbolName')==wire_symbol and
                 ls[0].get('enabled') is True and fs[0]['digits']==identity['digits'],'symbol metadata mismatch')
            self.account=account;self.identity=dict(identity)
            self.metadata=dict(broker_title=broker_title,wire_symbol=wire_symbol,light=ls[0],full=fs[0])
            self.ready=True
        except Exception:
            self.close()
            raise RuntimeError('cTrader authorization or metadata HOLD') from None
    def page(self,req):
        need(self.ready and req['identity_sha256']==pin(self.identity) and req['symbolId']==self.identity['symbol_id'] and
             req['type'] in ('BID','ASK'),'historical scope')
        a,b=req['fromTimestamp'],req['toTimestamp']
        need(pos(a) and pos(b) and a<=b and b-a<604800000 and b<=2147483646000,'historical bounds')
        if self.last_history is not None:time.sleep(max(0,.25-(time.monotonic()-self.last_history)))
        self.last_history=time.monotonic()
        return self._call(2145,dict(ctidTraderAccountId=self.account,symbolId=req['symbolId'],
                     type={'BID':1,'ASK':2}[req['type']],fromTimestamp=a,toTimestamp=b))

def connect_demo():
    import websocket
    return Client(websocket.create_connection(ENDPOINT,timeout=8,sslopt={'cert_reqs':ssl.CERT_REQUIRED,'check_hostname':True}))

def save(root,name,obj):
    raw=json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    fd=os.open(root/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())

def collect(client,calendar,start,end,budget,root):
    """Explicit local acquisition call. No automatic retries or resume."""
    need(client.ready and type(budget) is int and 0<budget<=20000,'collector policy')
    identity=client.identity;pending=list(requests(identity,start,end))
    need(len(pending)<=budget and end<=time.time_ns()//1000000,'request budget or future window')
    root=Path(root);root.mkdir(mode=0o700,exist_ok=False)
    save(root,'scope.json',dict(identity=identity,metadata=client.metadata,calendar=calendar,start=start,end=end,budget=budget))
    accepted=[];attempts=0
    try:
        while pending:
            need(attempts<budget,'request budget exhausted')
            req=pending.pop(0);attempts+=1
            sent=time.time_ns();msg=client.page(req);received=time.time_ns();res=msg['payload']
            need(res['ctidTraderAccountId']==client.account and type(res['hasMore']) is bool,'response identity')
            save(root,f'page-{attempts:06d}.json',dict(request=req,response=msg,sent_ns=sent,received_ns=received))
            if res['hasMore']:pending[0:0]=subdivide(req)
            else:
                decode(identity,req,res,client.account);accepted.append((req,res))
        report=audit(identity,accepted,calendar,start,end,client.account)
        save(root,'result.json',dict(report=report,attempts=attempts,accepted=len(accepted),training_qualified=False))
        return report
    finally:client.close()
