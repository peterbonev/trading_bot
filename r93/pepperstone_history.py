"""R93 read-only Pepperstone historical tick acquisition. Demo account only."""
import argparse
import getpass
import os
import sys
import time
from pathlib import Path
from tick_store import Stream, Store, Page, canonical, digest, immutable, MAX_SPAN
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'r91_broker_probe'))
from pepperstone_probe import URL, call, select_demo, check_account


def number(x):
    if type(x) is int: return x
    if isinstance(x,str) and x.isascii() and x.lstrip('-').isdigit() and x.count('-')<=1: return int(x)
    raise ValueError('invalid integer in wire response')


def decode(payload,a,b):
    if type(payload.get('hasMore')) is not bool: raise ValueError('missing completeness evidence')
    ticks=payload.get('tickData')
    if not isinstance(ticks,list): raise ValueError('missing tick array')
    rows=[]; t=None
    for tick in ticks:
        x=number(tick['timestamp']); p=number(tick['tick'])
        if t is None: t=x
        else:
            if x>0: raise ValueError('positive timestamp delta')
            t+=x
        if not a<=t<b or p<=0: raise ValueError('invalid wire tick')
        rows.append((t,p,-1))
    return Page(tuple(reversed(rows)),payload['hasMore'],digest(canonical(payload)))


class Provider:
    def __init__(self,ws,account,symbol_id,contract,request=call):
        self.ws=ws;self.account=account;self.symbol_id=symbol_id;self.contract=contract;self.request=request;self.next=0.
    def __call__(self,stream,a,b):
        if stream.venue!='pepperstone_demo' or stream.contract!=self.contract or stream.price_scale!=100000 or not 0<b-a<=MAX_SPAN:
            raise ValueError('wrong provider identity or interval')
        pause=self.next-time.monotonic()
        if pause>0: time.sleep(pause)
        self.next=time.monotonic()+.21
        p=self.request(self.ws,2145,dict(ctidTraderAccountId=self.account,symbolId=self.symbol_id,type=1 if stream.side=='bid' else 2,fromTimestamp=a,toTimestamp=b-1))
        return decode(check_account(p,self.account),a,b)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True);p.add_argument('--symbol',required=True)
    p.add_argument('--start-ms',type=int,required=True);p.add_argument('--end-ms',type=int,required=True)
    p.add_argument('--span-ms',type=int,default=3600000);p.add_argument('--account')
    args=p.parse_args()
    if not 0<=args.start_ms<args.end_ms<=int(time.time()*1000) or not 1<=args.span_ms<=MAX_SPAN:
        p.error('invalid historical interval/span')
    import websocket
    c=os.getenv('CTRADER_CLIENT_ID') or input('Approved client ID: ')
    s=os.getenv('CTRADER_CLIENT_SECRET') or getpass.getpass('Client secret: ')
    t=os.getenv('CTRADER_ACCESS_TOKEN') or getpass.getpass('View-only access token: ')
    ws=None
    try:
        ws=websocket.create_connection(URL,timeout=8)
        call(ws,2100,dict(clientId=c,clientSecret=s))
        aid=select_demo(call(ws,2149,dict(accessToken=t)),args.account)
        check_account(call(ws,2102,dict(ctidTraderAccountId=aid,accessToken=t)),aid)
        base=dict(ctidTraderAccountId=aid)
        inv=check_account(call(ws,2114,{**base,'includeArchivedSymbols':False}),aid).get('symbol',[])
        matches=[x for x in inv if x.get('symbolName')==args.symbol and x.get('enabled',True) is True]
        if len(matches)!=1: raise ValueError('select exact broker symbol')
        sid=number(matches[0]['symbolId'])
        specs=check_account(call(ws,2116,{**base,'symbolId':[sid]}),aid).get('symbol',[])
        if len(specs)!=1 or number(specs[0]['symbolId'])!=sid: raise ValueError('missing symbol specification')
        spec=specs[0]
        contract='spec_'+digest(canonical({'symbol_id':sid,'digits':number(spec['digits']),'spec':spec}))[:32]
        provider=Provider(ws,aid,sid,contract)
        for side in ('bid','ask'):
            stream=Stream('pepperstone_demo',args.symbol,side,contract,100000,1)
            store=Store(args.root,stream)
            immutable(store.root/'spec.json',canonical(spec))
            print(side,store.acquire(args.start_ms,args.end_ms,provider,args.span_ms),flush=True)
    except Exception as e:
        print('ACQUISITION_BLOCKED:',type(e).__name__);raise SystemExit(1) from None
    finally:
        if ws is not None: ws.close()

if __name__=='__main__':main()
