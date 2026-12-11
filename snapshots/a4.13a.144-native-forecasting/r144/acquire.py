"""Bounded public hourly acquisition; no paid S3 access, credentials or retry on 429."""
import argparse
import datetime as dt
import urllib.request
import urllib.error
import ssl
import time
from bi5 import *
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):return None
def fetch(symbol,start):
    url=hourly_url(symbol,start)
    opener=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(context=ssl.create_default_context()))
    try:
        with opener.open(urllib.request.Request(url,headers={'User-Agent':'R144 historical research importer/1.0'}),timeout=20) as r:
            if r.status!=200 or r.geturl()!=url:return r.status,None
            data=r.read(MAX_COMPRESSED+1)
            if len(data)>MAX_COMPRESSED:raise ValueError('response exceeds bound')
            return 200,data
    except urllib.error.HTTPError as e:return e.code,None
def acquire(root,symbol,dataset,start,end,budget=24,fetcher=fetch,wait=time.sleep):
    contract(symbol,start,HOUR)
    if type(end) is not int or end<=start or end%HOUR or end-start>120*DAY or end>int(time.time()*1000):raise ValueError('invalid historical range')
    if type(budget) is not int or not 1<=budget<=24:raise ValueError('request budget')
    result=dict(symbol=symbol,start=start,end=end,requests=0,cached=0,imported=0,ticks=0,market_coverage_verified=False,decision='HOLD',stop=None)
    for a in range(start,end,HOUR):
        base=basepath(root,symbol,dataset);stem=f'{a}-{a+HOUR}'
        if (base/'receipts'/f'{stem}.json').exists():
            _,r=verified_pair(root,symbol,dataset,a,HOUR);result['cached']+=1;result['ticks']+=r['paired_ticks'];continue
        if result['requests']>=budget:result['stop']='BUDGET';break
        result['requests']+=1
        try:status,raw=fetcher(symbol,a)
        except (OSError,ValueError) as e:result['stop']='TRANSPORT_OR_SIZE_ERROR';break
        if status!=200:
            result['stop']='HTTP_'+str(status);break
        try:r=ingest(root,raw,symbol,dataset,a,HOUR)
        except (ValueError,lzma.LZMAError):result['stop']='INVALID_OR_CONFLICTING_FILE';break
        result['imported']+=1;result['ticks']+=r['paired_ticks']
        if a+HOUR<end and result['requests']<budget:wait(1)
    else:result['stop']='ALL_FILES_DECODED_NOT_COVERAGE_VERIFIED'
    return result
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','symbol','dataset'):p.add_argument('--'+k,required=True)
    for k in ('start-ms','end-ms'):p.add_argument('--'+k,required=True,type=int)
    p.add_argument('--budget',type=int,default=3);a=p.parse_args()
    r=acquire(a.root,a.symbol,a.dataset,a.start_ms,a.end_ms,a.budget);print(json.dumps(r,sort_keys=True))
    sys.exit(0 if r['stop']=='ALL_FILES_DECODED_NOT_COVERAGE_VERIFIED' else 2)
