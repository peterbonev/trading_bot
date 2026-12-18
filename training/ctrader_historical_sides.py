"""cTrader Open API offline historical side qualification; no network or orders."""
import hashlib
import json
from collections import defaultdict

WEEK=604800000
MINUTE=60000
HOUR=3600000
SYMBOLS={'EURUSD','GBPUSD','XAUUSD','XAGUSD'}

def need(ok,msg):
    if not ok:raise ValueError(msg)

def pos(v):
    return type(v) is int and 0<v<2**63

def pin(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

def scope(broker,environment,account_alias,symbol,symbol_id,digits):
    need(all(type(v) is str and v.strip() for v in (broker,account_alias)) and
         environment in ('demo','live') and symbol in SYMBOLS and pos(symbol_id) and
         type(digits) is int and 0<=digits<=5,'broker scope')
    return dict(schema='TBCTRADERIDENTITY01',broker=broker,environment=environment,
                account_alias=account_alias,symbol=symbol,symbol_id=symbol_id,digits=digits)

def requests(identity,start_ms,end_ms):
    """Half-open reviewed window -> inclusive API requests, each <= 1 week."""
    need(pos(start_ms) and pos(end_ms) and start_ms<end_ms<=2147483646001,'window')
    for a in range(start_ms,end_ms,WEEK):
        b=min(a+WEEK,end_ms)
        for side in ('BID','ASK'):
            yield dict(identity_sha256=pin(identity),symbolId=identity['symbol_id'],
                       type=side,fromTimestamp=a,toTimestamp=b-1)

def subdivide(req):
    """A truncated response is not a usable page. Re-request disjoint halves."""
    a,b=req['fromTimestamp'],req['toTimestamp']
    need(pos(a) and pos(b) and a<b,'one millisecond truncation HOLD')
    m=(a+b)//2
    return [dict(req,toTimestamp=m),dict(req,fromTimestamp=m+1)]

def decode(identity,req,response,verified_account):
    """Decode complete newest-first responses. Account is local and never emitted.
    Request/response correlation and signed-delta convention require local review.
    """
    need(req['identity_sha256']==pin(identity) and req['symbolId']==identity['symbol_id'] and
         req['type'] in ('BID','ASK') and pos(verified_account) and
         response['ctidTraderAccountId']==verified_account and response['hasMore'] is False,
         'scope mismatch or truncated page')
    a,b=req['fromTimestamp'],req['toTimestamp']
    need(pos(a) and pos(b) and a<=b and b-a<WEEK and b<=2147483646000,'page bounds')
    rows=response['tickData'];need(type(rows) is list,'tick data')
    out=[];t=0;step=10**(5-identity['digits'])
    for i,x in enumerate(rows):
        v=x['timestamp'];p=x['tick']
        need(type(v) is int and pos(p) and p%step==0,'timestamp or price precision')
        if i==0:t=v
        else:
            need(v<=0,'newest-first signed timestamp delta');t+=v
        need(a<=t<=b,'tick outside request')
        out.append((t,p))
    return list(reversed(out))

def audit(identity,pages,calendar,start,end,verified_account):
    """Complete side-request coverage and independent actual H1 side OHLC.
    No forward fill, simultaneous BBO invention, or execution-ready output.
    """
    need(pos(start) and pos(end) and start<end and start%HOUR==end%HOUR==0 and
         end-start<=366*24*HOUR,'audit window')
    need(calendar['start']*MINUTE<=start<end<=calendar['end']*MINUTE,'calendar bounds')
    expected=set();opened=set();last=calendar['start']
    for a,b in calendar['sessions']:
        need(type(a) is int and type(b) is int and last<=a<b<=calendar['end'],'calendar chronology')
        opened.update(range(max(a,start//MINUTE),min(b,end//MINUTE)));last=b
    for h in range(start//MINUTE,end//MINUTE,60):
        if all(m in opened for m in range(h,h+60)):expected.add(h)
    groups=defaultdict(list)
    for req,res in pages:
        need(req['type'] in ('BID','ASK'),'quote side');groups[req['type']].append((req,res))
    sides={};counts={};pins={}
    for side in ('BID','ASK'):
        next_ms=start;bars={};count=0;minutes=defaultdict(set);hashes=[]
        for req,res in sorted(groups[side],key=lambda x:x[0]['fromTimestamp']):
            need(req['fromTimestamp']==next_ms and req['toTimestamp']<end,'request coverage gap or overlap')
            next_ms=req['toTimestamp']+1
            rows=decode(identity,req,res,verified_account)
            # Strip account identifier from diagnostic hash; raw response stays local.
            hashes.append(pin(dict(request=req,hasMore=res['hasMore'],tickData=res['tickData'])))
            for t,p in rows:
                m=t//MINUTE;need(m in opened,'tick in closed minute')
                h=m//60*60;minutes[h].add(m);count+=1
                if h not in bars:bars[h]=[p,p,p,p]
                else:
                    v=bars[h];v[1]=max(v[1],p);v[2]=min(v[2],p);v[3]=p
        need(next_ms==end,'incomplete side request coverage')
        sides[side]={h:v for h,v in bars.items() if h in expected and len(minutes[h])==60}
        counts[side]=count;pins[side]=hashes
    paired=sorted(sides['BID'].keys()&sides['ASK'].keys())
    missing=sorted(expected-set(paired))
    return dict(schema='TBCTRADERH1SIDE01',identity_sha256=pin(identity),calendar_sha256=pin(calendar),
                start_ms=start,end_ms=end,counts=counts,page_sha256=pins,expected_h1=len(expected),
                paired_h1=len(paired),missing_h1=missing,rows=[dict(start=h,bid=sides['BID'][h],ask=sides['ASK'][h]) for h in paired],
                price_scale=100000,status='SIDE_DIAGNOSTIC_PASS_BBO_HOLD' if len(paired)>=101 and not missing else 'HOLD',
                source_authenticated=False,execution_qualified=False,training_qualified=False,production_qualified=False)
