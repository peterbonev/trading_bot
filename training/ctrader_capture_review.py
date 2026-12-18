"""Re-audit completed local cTrader collector captures without network."""
import hashlib
import json
from pathlib import Path
from collections import deque
from ctrader_historical_sides import need, pos, pin, requests, subdivide, decode, audit


def verify(root,account):
    root=Path(root);need(pos(account) and root.is_dir(),'local account/capture')
    pins={}
    def read(name):
        p=root/name
        need(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=64*1024*1024,'capture artifact bounds')
        raw=p.read_bytes();pins[name]=hashlib.sha256(raw).hexdigest();return json.loads(raw)
    scope=read('scope.json');finished=read('result.json')
    identity=scope['identity'];start=scope['start'];end=scope['end'];budget=scope['budget']
    need(identity['environment']=='demo' and type(budget) is int and 0<budget<=20000 and
         pos(start) and pos(end) and 0<end-start<=366*86400000,'capture scope')
    pending=deque(requests(identity,start,end));pages=[];ids=set();last=0
    attempts=finished['attempts']
    need(type(attempts) is int and 0<attempts<=budget and len(pending)<=attempts,'attempt count')
    for i in range(1,attempts+1):
        need(bool(pending),'unexpected page')
        obj=read(f'page-{i:06d}.json');req=pending.popleft();msg=obj['response'];res=msg['payload']
        need(obj['request']==req and msg['payloadType']==2146 and type(msg['clientMsgId']) is str and
             bool(msg['clientMsgId']) and msg['clientMsgId'] not in ids and
             res['ctidTraderAccountId']==account and type(res['hasMore']) is bool and
             pos(obj['sent_ns']) and pos(obj['received_ns']) and last<=obj['sent_ns']<=obj['received_ns'], 'page receipt binding')
        ids.add(msg['clientMsgId']);last=obj['received_ns']
        if res['hasMore']:
            pending.extendleft(reversed(subdivide(req)))
        else:
            decode(identity,req,res,account);pages.append((req,res))
    need(not pending and len(pages)==finished['accepted'] and finished['training_qualified'] is False,'incomplete capture')
    need({p.name for p in root.iterdir()}==set(pins),'extra or missing artifact')
    report=audit(identity,pages,scope['calendar'],start,end,account)
    need(report==finished['report'],'reconstructed audit mismatch')
    for name,digest in pins.items():
        need(hashlib.sha256((root/name).read_bytes()).hexdigest()==digest,'capture changed')
    return dict(schema='TBCTRADERCAPTUREREVIEW01',identity_sha256=pin(identity),artifacts=pins,
                report=report,status='REPRODUCIBLE_SIDE_DIAGNOSTIC',source_authenticated=False,
                training_qualified=False,execution_qualified=False,production_qualified=False)
