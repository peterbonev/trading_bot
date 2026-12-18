"""Local demo/view-only JSON history collector. No execution commands."""
import json
import os
import ssl
import time
import uuid
from pathlib import Path
from ctrader_historical_sides import need, pos, pin, requests, subdivide, decode, audit

ENDPOINT='wss://demo.ctraderapi.com:5036'
MODE_DATA_ONLY='CTRADER_DATA_ONLY'
MODE_SHADOW='CTRADER_SHADOW'
MODE_DEMO='CTRADER_DEMO'
MODE_LIVE='CTRADER_LIVE'
READ_ONLY_MODES={MODE_DATA_ONLY,MODE_SHADOW}
TYPES={2100:2101,2149:2150,2102:2103,2114:2115,2116:2117,
       2127:2128,2135:2136,2137:2138,2145:2146}
TRENDBAR_PERIODS={'M1':1,'M5':5,'M15':7,'M30':8,'H1':9,'H4':10}
SPOT_EVENT=2131
HEARTBEAT=51

def price_string(relative,digits):
    need(type(relative) is int and relative>0 and type(digits) is int and 0<=digits<=5,'price conversion')
    whole,frac=divmod(relative,100000)
    if digits==0:return str(whole)
    return f'{whole}.{frac//(10**(5-digits)):0{digits}d}'

class Client:
    def __init__(self,wire,factory=None,mode=MODE_DATA_ONLY):
        if mode in (MODE_DEMO,MODE_LIVE):
            raise ValueError('order-capable cTrader modes are disabled in data-only module')
        need(mode in READ_ONLY_MODES,'read-only authority mode required')
        self.wire=wire;self.factory=factory;self.mode=mode
        self.ready=False;self.dead=False;self.account=None
        self.identity=None;self.metadata=None;self.last_history=None
        self.spot_subscribed=False;self.live_periods=set()
        self.last_activity=time.monotonic()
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
                self.last_activity=time.monotonic()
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

    def get_trendbars(self,req):
        need(self.ready and not self.dead and req['identity_sha256']==pin(self.identity) and
             req['symbolId']==self.identity['symbol_id'] and req['period'] in TRENDBAR_PERIODS,
             'trendbar scope')
        a,b=req['fromTimestamp'],req['toTimestamp']
        need(type(a) is int and type(b) is int and 0<=a<=b<=2147483646000,
             'trendbar bounds')
        count=req.get('count')
        need(count is None or type(count) is int and 0<count<=10000,'trendbar count')
        if self.last_history is not None:time.sleep(max(0,.25-(time.monotonic()-self.last_history)))
        self.last_history=time.monotonic()
        payload=dict(ctidTraderAccountId=self.account,symbolId=req['symbolId'],
                     period=TRENDBAR_PERIODS[req['period']],fromTimestamp=a,toTimestamp=b)
        if count is not None:payload['count']=count
        return self._call(2137,payload)

    def subscribe_spots(self,symbol_ids):
        need(self.ready and not self.dead and not self.spot_subscribed,'spot subscription state')
        need(type(symbol_ids) is list and symbol_ids and
             all(type(x) is int and x>0 for x in symbol_ids) and
             self.identity['symbol_id'] in symbol_ids,'spot symbol scope')
        msg=self._call(2127,dict(ctidTraderAccountId=self.account,
                                 symbolId=list(symbol_ids),subscribeToSpotTimestamp=True))
        self.spot_subscribed=True
        return msg

    def subscribe_live_trendbar(self,period):
        need(self.ready and self.spot_subscribed and period in TRENDBAR_PERIODS,
             'spot subscription must precede live trendbars')
        msg=self._call(2135,dict(ctidTraderAccountId=self.account,
                                 symbolId=self.identity['symbol_id'],
                                 period=TRENDBAR_PERIODS[period]))
        self.live_periods.add(period)
        return msg

    def subscribe_live(self,periods):
        need(self.ready and periods and all(p in TRENDBAR_PERIODS for p in periods),
             'live period scope')
        if not self.spot_subscribed:self.subscribe_spots([self.identity['symbol_id']])
        for period in periods:
            if period not in self.live_periods:self.subscribe_live_trendbar(period)
        return dict(spots=True,periods=sorted(self.live_periods))

    def heartbeat(self,now=None):
        need(self.ready and not self.dead,'active session required')
        current=time.monotonic() if now is None else now
        if current-self.last_activity>=10:
            self.wire.send(json.dumps(dict(payloadType=HEARTBEAT)))
            self.last_activity=current
            return True
        return False

    def decode_spot_event(self,msg):
        need(self.ready and type(msg) is dict and msg.get('payloadType')==SPOT_EVENT,
             'spot event required')
        p=msg.get('payload');need(type(p) is dict and p.get('ctidTraderAccountId')==self.account and
             p.get('symbolId')==self.identity['symbol_id'],
             'spot identity')
        step=10**(5-self.identity['digits'])
        def side(name):
            if name not in p or p[name] is None:return None
            v=p[name]
            need(type(v) is int and 0<v<2**64 and v%step==0,'spot price precision')
            return v
        bid,ask=side('bid'),side('ask')
        need(bid is not None or ask is not None,'empty spot event')
        need(bid is None or ask is None or bid<=ask,'crossed spot event')
        timestamp=p.get('timestamp')
        need(timestamp is None or type(timestamp) is int and 0<timestamp<2**63,'spot timestamp')
        kind='BBO_BOTH' if bid is not None and ask is not None else 'BID_ONLY' if bid is not None else 'ASK_ONLY'
        return dict(symbol_id=self.identity['symbol_id'],symbol=self.identity['symbol'],
                    bid_rel=bid,ask_rel=ask,
                    bid=None if bid is None else price_string(bid,self.identity['digits']),
                    ask=None if ask is None else price_string(ask,self.identity['digits']),
                    quote_kind=kind,timestamp_ms=timestamp,local_received_ns=time.time_ns(),
                    source_authenticated=False)

    def decode_live_trendbar(self,event):
        need(self.ready and type(event) is dict and event.get('payloadType')==SPOT_EVENT,
             'spot event required')
        p=event.get('payload');need(type(p) is dict and p.get('ctidTraderAccountId')==self.account and
             p.get('symbolId')==self.identity['symbol_id'],'trendbar event scope')
        if 'trendbar' not in p or p['trendbar'] is None:return []
        need(isinstance(p['trendbar'],list),'trendbar event scope')
        step=10**(5-self.identity['digits']);out=[]
        for raw in p['trendbar']:
            need(type(raw) is dict and raw.get('period') in TRENDBAR_PERIODS.values() and
                 type(raw.get('low')) is int and raw['low']>0 and raw['low']%step==0,
                 'trendbar identity')
            for field in ('deltaOpen','deltaHigh','deltaClose'):
                value=raw.get(field,0)
                need(type(value) is int and value>=0 and (raw['low']+value)%step==0,
                     'trendbar delta precision')
            need(type(raw.get('utcTimestampInMinutes')) is int and raw['utcTimestampInMinutes']>=0 and
                 type(raw.get('volume',0)) is int and raw.get('volume',0)>=0,
                 'trendbar timestamp or volume')
            low=raw['low'];dog=raw.get('deltaOpen',0);dh=raw.get('deltaHigh',0);dc=raw.get('deltaClose',0)
            need(dh>=max(dog,dc),'trendbar OHLC order')
            out.append(dict(symbol_id=self.identity['symbol_id'],symbol=self.identity['symbol'],
                            period=raw['period'],start_minute=raw['utcTimestampInMinutes'],
                            low_rel=low,open_rel=low+dog,high_rel=low+dh,close_rel=low+dc,
                            volume=raw.get('volume',0),source_authenticated=False))
        return out

    def receive_live(self,max_messages=1,timeout=8,now=None):
        need(self.ready and not self.dead and self.spot_subscribed,'live subscription required')
        out=[];end=time.monotonic()+timeout
        while len(out)<max_messages and time.monotonic()<end:
            self.heartbeat(now)
            remaining=end-time.monotonic()
            if remaining<=0:break
            self.wire.settimeout(min(1.0,remaining))
            try:raw=self.wire.recv()
            except TimeoutError:continue
            except Exception:self.close();raise RuntimeError('cTrader live receive failed') from None
            try:
                need(type(raw) is str and 0<len(raw)<=32*1024*1024,'live message bounds')
                msg=json.loads(raw)
                if msg.get('payloadType')==HEARTBEAT:
                    self.last_activity=time.monotonic();continue
                need(msg.get('payloadType')==SPOT_EVENT,'unexpected live event; session closed')
                out.append(dict(spot=self.decode_spot_event(msg),trendbars=self.decode_live_trendbar(msg)))
            except Exception:
                self.close()
                raise
        return out

    def reconnect(self,identity,account,client_id,client_secret,token,broker_title,wire_symbol):
        need(self.factory is not None,'reconnect transport factory unavailable')
        periods=set(self.live_periods);spots=self.spot_subscribed
        self.close()
        self.wire=self.factory();self.dead=False;self.ready=False
        self.spot_subscribed=False;self.live_periods=set();self.account=None
        self.identity=None;self.metadata=None;self.last_history=None
        self.authenticate(identity,account,client_id,client_secret,token,broker_title,wire_symbol)
        if spots:
            self.subscribe_live(sorted(periods))
        return dict(ready=self.ready,resubscribed=spots,periods=sorted(self.live_periods))

def connect_demo():
    import websocket
    factory=lambda:websocket.create_connection(ENDPOINT,timeout=8,sslopt={'cert_reqs':ssl.CERT_REQUIRED,'check_hostname':True})
    return Client(factory(),factory=factory,mode=MODE_DATA_ONLY)

def save(root,name,obj):
    raw=json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    fd=os.open(root/name,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
    with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())

def save_once(root,name,obj,compare=()):
    raw=json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    path=Path(root)/name
    if path.exists():
        try:prior=json.loads(path.read_text(encoding='utf-8'))
        except Exception:raise ValueError('corrupt resumed artifact') from None
        same=all(prior.get(k)==obj.get(k) for k in compare) if compare else canonical(prior)==canonical(obj)
        need(same,'conflicting resumed artifact')
        return prior
    save(root,name,obj)
    return obj

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()

def atomic_save(root,name,obj):
    import tempfile
    raw=canonical(obj)+b'\n'
    fd,temp=tempfile.mkstemp(prefix='.'+name+'.',dir=root)
    try:
        os.fchmod(fd,0o600)
        with os.fdopen(fd,'wb') as f:f.write(raw);f.flush();os.fsync(f.fileno())
        os.replace(temp,Path(root)/name)
        d=os.open(str(root),os.O_RDONLY)
        try:os.fsync(d)
        finally:os.close(d)
    finally:
        Path(temp).unlink(missing_ok=True)

def collect(client,calendar,start,end,budget,root,resume=False):
    """Explicit local acquisition; optional resume uses durable pending state."""
    need(client.ready and type(budget) is int and 0<budget<=20000,'collector policy')
    identity=client.identity;root=Path(root)
    need(end<=time.time_ns()//1000000,'future window')
    initial=list(requests(identity,start,end))
    need(len(initial)<=budget,'request budget')
    if resume and root.exists():
        scope=json.loads((root/'scope.json').read_text(encoding='utf-8'))
        need(scope.get('identity')==identity and scope.get('calendar')==calendar and
             scope.get('start')==start and scope.get('end')==end and
             scope.get('budget')==budget,
             'resume scope mismatch')
        if (root/'result.json').is_file() and not (root/'state.json').is_file():
            finished=json.loads((root/'result.json').read_text(encoding='utf-8'))
            need(finished.get('training_qualified') is False,'completed capture scope')
            return finished['report']
        need((root/'state.json').is_file(),'resume state unavailable')
        state=json.loads((root/'state.json').read_text(encoding='utf-8'))
        pending=list(state['pending']);attempts=state['attempts'];active=state.get('active')
        accepted=[];accepted_state=list(state['accepted'])
        for item in accepted_state:
            page=json.loads((root/item['page']).read_text(encoding='utf-8'))
            need(page['request']==item['request'] and page['response']['payload']['hasMore'] is False,
                 'resumed accepted page mismatch')
            decode(identity,item['request'],page['response']['payload'],client.account)
            accepted.append((item['request'],page['response']['payload']))
    else:
        root.mkdir(mode=0o700,exist_ok=False)
        save(root,'scope.json',dict(identity=identity,metadata=client.metadata,calendar=calendar,start=start,end=end,budget=budget))
        pending=list(initial);accepted=[];accepted_state=[];attempts=0;active=None
        atomic_save(root,'state.json',dict(pending=pending,accepted=[],attempts=attempts,active=active))
    try:
        while pending:
            req=pending[0]
            request_id=pin(req)
            if active is not None and active!=request_id:
                raise ValueError('resumed active request mismatch')
            if active is None:
                need(attempts<budget,'request budget exhausted')
                attempts+=1;active=request_id
                atomic_save(root,'state.json',dict(pending=pending,
                    accepted=accepted_state,
                    attempts=attempts,active=active))
            page_name=f'page-{attempts:06d}.json'
            page_path=root/page_name
            if page_path.exists():
                page=json.loads(page_path.read_text(encoding='utf-8'))
                need(page['request']==req,'resumed pending page mismatch')
                msg=page['response'];res=msg['payload']
            else:
                sent=time.time_ns();msg=client.page(req);received=time.time_ns();res=msg['payload']
                need(res['ctidTraderAccountId']==client.account and type(res['hasMore']) is bool,'response identity')
                save_once(root,page_name,dict(request=req,response=msg,sent_ns=sent,received_ns=received),
                          compare=('request','response'))
            pending.pop(0)
            if res['hasMore']:
                pending[0:0]=subdivide(req)
            else:
                decode(identity,req,res,client.account)
                accepted.append((req,res));accepted_state.append({'request':req,'page':page_name})
            active=None
            atomic_save(root,'state.json',dict(pending=pending,
                accepted=accepted_state,
                attempts=attempts,active=active))
        report=audit(identity,accepted,calendar,start,end,client.account)
        save_once(root,'result.json',dict(report=report,attempts=attempts,accepted=len(accepted),training_qualified=False))
        (root/'state.json').unlink(missing_ok=True)
        return report
    finally:client.close()
