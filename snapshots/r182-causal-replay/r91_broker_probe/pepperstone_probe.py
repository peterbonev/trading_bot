"""One-shot read-only cTrader demo smoke probe; never sends an order request."""
import argparse, datetime as dt, getpass, json, os, pathlib, time, uuid

URL = 'wss://demo.ctraderapi.com:5036'
RESP = {2100:2101,2149:2150,2102:2103,2114:2115,2116:2117,2145:2146}
ERRORS = {2142, 50, 2147, 2148, 2164}

def call(ws, kind, payload):
    if kind not in RESP: raise ValueError('Request not in read-only allowlist')
    ident = uuid.uuid4().hex
    ws.send(json.dumps(dict(clientMsgId=ident,payloadType=kind,payload=payload)))
    end=time.monotonic()+15
    while time.monotonic()<end:
        msg=json.loads(ws.recv())
        typ=int(msg['payloadType'])
        if typ in ERRORS: raise RuntimeError(f'API error type {typ}; response suppressed')
        if typ==RESP[kind] and msg.get('clientMsgId')==ident:
            return msg.get('payload',{})
    raise TimeoutError('No correlated response')

def select_demo(res, account=None):
    scope=res.get('permissionScope')
    if type(scope) is bool or scope not in (0,'0','SCOPE_VIEW'): raise ValueError('View-only permission required')
    choices=[x for x in res.get('ctidTraderAccount',[]) if x.get('isLive') is False and 'pepperstone' in x.get('brokerTitleShort','').lower()]
    if account is not None: choices=[x for x in choices if str(x['ctidTraderAccountId'])==str(account)]
    if len(choices)!=1: raise ValueError('Select exactly one explicitly identified Pepperstone demo account')
    return int(choices[0]['ctidTraderAccountId'])

def check_account(payload, account):
    if str(payload.get('ctidTraderAccountId'))!=str(account): raise ValueError('Response account mismatch')
    return payload

def run(ws, client, secret, token, start, end, account=None):
    if not (0<=start<=end and end-start<=604800000): raise ValueError('Invalid historical window')
    call(ws,2100,dict(clientId=client,clientSecret=secret))
    aid=select_demo(call(ws,2149,dict(accessToken=token)),account)
    check_account(call(ws,2102,dict(ctidTraderAccountId=aid,accessToken=token)),aid)
    base=dict(ctidTraderAccountId=aid)
    inv=check_account(call(ws,2114,{**base,'includeArchivedSymbols':False}),aid).get('symbol',[])
    selected={}
    for key in ('XAUUSD','XAGUSD'):
        matches=[s for s in inv if s.get('symbolName','').upper().replace('/','')==key and s.get('enabled',True) is True]
        if len(matches)!=1: raise ValueError(f'Cannot resolve exactly one {key}; inspect broker inventory')
        selected[key]=int(matches[0]['symbolId'])
    specs=check_account(call(ws,2116,{**base,'symbolId':list(selected.values())}),aid).get('symbol',[])
    if {int(s['symbolId']) for s in specs}!=set(selected.values()): raise ValueError('Symbol specification mismatch')
    raw={}
    for name,sid in selected.items():
        raw[name]={}
        for side,code in [('bid',1),('ask',2)]:
            p=check_account(call(ws,2145,{**base,'symbolId':sid,'type':code,'fromTimestamp':start,'toTimestamp':end}),aid)
            if p.get('hasMore') is not False: raise ValueError('History incomplete; reduce request window')
            ticks=p.get('tickData',[])
            if not ticks: raise ValueError(f'Empty {name} {side} history')
            for i,t in enumerate(ticks):
                ts=int(t['timestamp']);price=int(t['tick'])
                if price<=0: raise ValueError('Nonpositive tick')
                if i==0 and not start<=ts<=end: raise ValueError('First tick outside window')
            raw[name][side]=ticks
            time.sleep(.21)
    # Persist raw broker representation only; relative timestamps not normalized here.
    return {'window_ms':[start,end],'symbols':selected,'specifications':specs,'ticks':raw,'symbol_inventory':inv}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--account');parser.add_argument('--output',default='pepperstone_sample.json');args=parser.parse_args()
    import websocket
    # 10 minutes from the last completed Friday market session, chosen for reproducibility.
    start=int(dt.datetime(2026,11,27,12,tzinfo=dt.timezone.utc).timestamp()*1000)
    c=os.getenv('CTRADER_CLIENT_ID') or input('Approved application client ID: ')
    s=os.getenv('CTRADER_CLIENT_SECRET') or getpass.getpass('Application secret: ')
    t=os.getenv('CTRADER_ACCESS_TOKEN') or getpass.getpass('Read-only access token: ')
    try:
        ws=websocket.create_connection(URL,timeout=8)
        try: result=run(ws,c,s,t,start,start+599999,args.account)
        finally: ws.close()
        path=pathlib.Path(args.output)
        with path.open('x') as out: json.dump(result,out,indent=2)
        print('DEMO_HISTORY_PROBE_PASS', {n:{s:len(t) for s,t in sides.items()} for n,sides in result['ticks'].items()})
    except Exception as e:
        print('PROBE_BLOCKED:',type(e).__name__);raise SystemExit(1) from None
if __name__=='__main__':main()
