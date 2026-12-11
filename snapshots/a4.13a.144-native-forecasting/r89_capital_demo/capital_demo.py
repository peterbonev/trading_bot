"""Capital.com demo-only read-side adapter. No trading endpoints. Python 3.10+."""
import argparse, datetime as dt, json, os, re, time, urllib.request, urllib.parse, urllib.error, tempfile, hashlib
from pathlib import Path
from decimal import Decimal
UTC=dt.timezone.utc
BASE='https://demo-api-capital.backend-capital.com/api/v1'
METALS=('Gold','Silver','Copper','Platinum','Palladium','Aluminium','Nickel','Zinc','Lead','Tin','Steel','Cobalt','Iron Ore')
RES={'MINUTE':60,'MINUTE_5':300,'MINUTE_15':900,'MINUTE_30':1800,'HOUR':3600,'HOUR_4':14400,'DAY':86400}
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs): return None

def utc(s):
    d=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
    return d.replace(tzinfo=UTC) if d.tzinfo is None else d.astimezone(UTC)
def wire(d): return d.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%S')
def epic_safe(s):
    if not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}',s) or s in ('.','..'): raise ValueError('invalid epic')
    return s

def encode(x): return (json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode()
def persist(path,obj):
    """Immutable page publication; equal replay is safe, conflicting replay fails."""
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);data=encode(obj)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        name=f.name;f.write(data);f.flush();os.fsync(f.fileno())
    try:
        try: os.link(name,path)
        except FileExistsError:
            if path.read_bytes()!=data: raise ValueError('conflicting immutable page: '+str(path))
    finally: os.unlink(name)
    return hashlib.sha256(data).hexdigest()

class CapitalDemo:
    def __init__(self,key,identifier,password,opener=None):
        if not all((key,identifier,password)): raise ValueError('missing demo credentials')
        self.key=key;self.identifier=identifier;self.password=password;self.tokens={};self.next_request=0.;self.next_login=0.
        self.opener=opener or urllib.request.build_opener(NoRedirect())
    @classmethod
    def from_env(cls): return cls(*(os.environ.get(k,'') for k in ('CAPITAL_API_KEY','CAPITAL_IDENTIFIER','CAPITAL_API_PASSWORD')))
    def _call(self,method,path,query=None,body=None):
        allowed=path in ('/accounts','/session','/markets','/ping') or re.fullmatch(r'/(markets|prices)/[A-Za-z0-9_.-]+',path)
        if not allowed or method not in ('GET','POST') or (method=='POST' and path!='/session') or (method=='GET' and body is not None): raise ValueError('endpoint not admitted')
        if any(x in ('.','..') for x in path.split('/')): raise ValueError('invalid path')
        wait=max(self.next_request,self.next_login if method=='POST' else 0)-time.monotonic()
        if wait>0: time.sleep(wait)
        self.next_request=time.monotonic()+.2
        if method=='POST': self.next_login=time.monotonic()+1.1
        headers={'Accept':'application/json','Content-Type':'application/json'}
        if method=='POST': headers['X-CAP-API-KEY']=self.key
        else: headers.update(self.tokens)
        u=BASE+path+('?' + urllib.parse.urlencode(query) if query else '')
        req=urllib.request.Request(u,data=encode(body) if body is not None else None,headers=headers,method=method)
        with self.opener.open(req,timeout=30) as resp:
            data=json.load(resp);return data,resp.headers
    def login(self):
        self.tokens={};_,headers=self._call('POST','/session',body={'identifier':self.identifier,'password':self.password,'encryptedPassword':False})
        self.tokens={k:headers.get(k) for k in ('CST','X-SECURITY-TOKEN')}
        if not all(self.tokens.values()): self.tokens={};raise RuntimeError('missing session tokens')
    def get(self,path,query=None):
        if not self.tokens: self.login()
        for attempt in range(5):
            try:return self._call('GET',path,query)[0]
            except urllib.error.HTTPError as e:
                if e.code==401 and attempt==0: self.login()
                elif e.code in (429,500,502,503,504) and attempt<4:
                    retry=e.headers.get('Retry-After','') if e.headers else '';time.sleep(max(2**attempt,float(retry) if retry.isdecimal() else 0))
                else: raise RuntimeError(f'HTTP {e.code} on {path}') from None
        raise RuntimeError('retry limit')
    def discover(self,root,terms=METALS):
        out={}
        for term in terms:
            payload=self.get('/markets',{'searchTerm':term});out[term]=[]
            for m in payload.get('markets',[]):
                e=epic_safe(m['epic']);out[term].append({'epic':e,'name':m.get('instrumentName'),'type':m.get('instrumentType')})
        persist(Path(root)/'capital_demo'/'discovery'/f'{time.time_ns()}.json',{'venue':'capital_demo','observed_utc':dt.datetime.now(UTC).isoformat(),'search':out});return out
    def specs(self,root,epic):
        epic=epic_safe(epic);obj=self.get('/markets/'+epic)
        persist(Path(root)/'capital_demo'/epic/'specs'/f'{time.time_ns()}.json',{'venue':'capital_demo','epic':epic,'observed_utc':dt.datetime.now(UTC).isoformat(),'response':obj});return obj
    def download(self,root,epic,resolution,start,end):
        epic=epic_safe(epic);step=RES[resolution];delta=dt.timedelta(seconds=step)
        if start.tzinfo is None or end.tzinfo is None or start>=end or end>dt.datetime.now(UTC):raise ValueError('invalid historical interval')
        if any(x.timestamp()%step for x in (start,end)):raise ValueError('interval must align with resolution UTC grid')
        report={'pages':0,'cached':0,'bars':0,'empty_pages':0,'hashes':[]};cur=start
        while cur<end:
            nxt=min(end,cur+delta*999);path=Path(root)/'capital_demo'/epic/resolution/(cur.strftime('%Y%m%dT%H%M%SZ')+'_'+nxt.strftime('%Y%m%dT%H%M%SZ')+'.json')
            if path.exists():
                page=json.loads(path.read_bytes());report['cached']+=1
            else:
                raw=self.get('/prices/'+epic,{'resolution':resolution,'max':1000,'from':wire(cur),'to':wire(nxt)})
                page={'venue':'capital_demo','epic':epic,'resolution':resolution,'start':wire(cur),'end_exclusive':wire(nxt),'response':raw}
            if (page['venue'],page['epic'],page['resolution'],page['start'],page['end_exclusive'])!=('capital_demo',epic,resolution,wire(cur),wire(nxt)):raise ValueError('page identity mismatch')
            bars=normalize(page['response'],cur,nxt,step)
            if not bars:report['empty_pages']+=1
            else:
                report['hashes'].append(persist(path,page));report['bars']+=len(bars)
            report['pages']+=1;cur=nxt
        return report

def normalize(raw,start,end,step):
    if not isinstance(raw.get('prices'),list): raise ValueError('missing prices array')
    out={}
    for r in raw['prices']:
        t=utc(r['snapshotTimeUTC'])
        if t==end: continue # endpoint inclusion can vary; canonical half-open page
        if not start<=t<end or t.timestamp()%step:raise ValueError('off-grid or out-of-window candle')
        for side in ('bid','ask'):
            o,h,l,c=[Decimal(str(r[k][side])) for k in ('openPrice','highPrice','lowPrice','closePrice')]
            if not all(v.is_finite() for v in (o,h,l,c)) or not 0<l<=min(o,c)<=max(o,c)<=h:raise ValueError('invalid OHLC')
        for k in ('openPrice','closePrice'):
            if Decimal(str(r[k]['ask']))<Decimal(str(r[k]['bid'])):raise ValueError('crossed open/close')
        if t in out and out[t]!=r:raise ValueError('conflicting duplicate candle')
        out[t]=r
    return [out[t] for t in sorted(out)]

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',default='market_data');sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('discover');s=sub.add_parser('specs');s.add_argument('epic');s=sub.add_parser('download');s.add_argument('epic');s.add_argument('start');s.add_argument('end');s.add_argument('--resolution',choices=RES,default='MINUTE');a=p.parse_args();c=CapitalDemo.from_env()
    if a.cmd=='discover':result=c.discover(a.root)
    elif a.cmd=='specs':result=c.specs(a.root,a.epic)
    else:result=c.download(a.root,a.epic,a.resolution,utc(a.start),utc(a.end))
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
