"""Offline anonymous acquisition. Raw bytes + immutable receipt; never trading authority.
One request per invocation (HistData uses a public form). No keys, login, proxy
rotation, quota bypass, auto retries, or paid endpoint. Review terms first.
"""
import argparse
import datetime as dt
import hashlib
import json
import re
import time
import tempfile
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlencode, quote, urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError

REGISTRY = {x["id"]: x for x in json.loads(Path(__file__).with_name("anonymous_providers.json").read_text())}
MAX_BYTES = 128 * 1024 * 1024
MAX_IMPORT_BYTES = 2 * 1024 * 1024 * 1024
UTC = dt.timezone.utc

def require(ok, message):
    if not ok:
        raise ValueError(message)

def token(s):
    require(isinstance(s,str) and re.fullmatch(r"[A-Za-z0-9._^=+-]{1,64}",s) and s not in (".",".."),"invalid symbol/series")
    return quote(s,safe="._^=+-")

def day(s):
    d=dt.date.fromisoformat(s)
    require(d.isoformat()==s,"date format")
    return d

def query(base, **params):
    return base+"?"+urlencode(params)

def plan(provider,symbol,start,end=None,kind="tick",interval="M1",hour=0,week=1):
    """Single bounded retrieval unit; start/end dates inclusive except Yahoo."""
    p=REGISTRY[provider]; s=token(symbol); d=day(start); e=day(end or start)
    require(d<=e<=dt.datetime.now(UTC).date(),"date range")
    require(p["access"] in ("direct","form","optional-library"),"provider HOLD or file import only")
    if provider=="dukascopy":
        require(d==e and kind=="tick" and 0<=hour<24,"one UTC hour")
        return f"https://datafeed.dukascopy.com/datafeed/{s.upper()}/{d.year}/{d.month-1:02d}/{d.day:02d}/{hour:02d}h_ticks.bi5"
    if provider=="histdata":
        require(d.day==1 and d==e and kind=="tick","one month, start on day 1")
        return f"https://www.histdata.com/download-free-forex-historical-data/?/ascii/tick-data-quotes/{s.lower()}/{d.year}/{d.month}"
    if provider=="fxcm":
        require(d==e and 1<=week<=53 and kind in ("tick","bar"),"explicit archive year/week")
        require(kind=="tick" or interval.lower() in ("m1","h1","d1"),"FXCM timeframe")
        host="tickdata" if kind=="tick" else "candledata"
        path="" if kind=="tick" else {"m1":"m1","h1":"H1","d1":"D1"}[interval.lower()]+"/"
        return f"https://{host}.fxcorporate.com/{path}{s.upper()}/{d.year}/{week}.csv.gz"
    if provider=="biquote":
        require(kind in ("tick","bar"),"biquote type")
        base=f"https://biquote.io/api/{s.upper()}"
        if kind=="tick": return query(base+"/history",count=1000)
        tf={"M1":"1m","M5":"5m","M15":"15m","M30":"30m","H1":"1h","H4":"4h","D1":"1d"}[interval]
        return query(base+"/ohlc",interval=tf,limit=300,**{"from":start+"T00:00:00Z","to":(e+dt.timedelta(days=1)).isoformat()+"T00:00:00Z"})
    if provider=="algospecial":
        require((e-d).days<31 and interval in ("M1","M5","M15","M30","H1","H4","D1","W1","MN1"),"preview range")
        return query("https://www.algospecial.com/api/ohlc.php",symbol=s,tf=interval,**{"from":start,"to":e.isoformat(),"format":"json"})
    if provider=="yahoo":
        return "yfinance:history" # optional library; no private endpoint emulation
    if provider=="frankfurter":
        require(len(s)==6 and s.isalpha(),"currency pair")
        return query(f"https://api.frankfurter.dev/v1/{start}..{e}",base=s[:3].upper(),symbols=s[3:].upper())
    if provider=="ecb":
        return query("https://data-api.ecb.europa.eu/service/data/EXR/"+s,startPeriod=start,endPeriod=e,format="csvdata")
    if provider=="boc":
        return query("https://www.bankofcanada.ca/valet/observations/"+s+"/csv",start_date=start,end_date=e)
    if provider=="fred":
        return query("https://fred.stlouisfed.org/graph/fredgraph.csv",id=s,cosd=start,coed=e)
    if provider=="bis":
        return query("https://stats.bis.org/api/v2/data/dataflow/BIS/WS_XRU/1.0/"+s,startPeriod=start,endPeriod=e,format="csv")
    if provider=="cftc":
        return query("https://publicreporting.cftc.gov/resource/6dca-aqww.csv",**{"$where":f"report_date_as_yyyy_mm_dd between '{start}T00:00:00' and '{e}T23:59:59'","$order":"report_date_as_yyyy_mm_dd,:id","$limit":50000})
    if provider=="cboe":
        require(s=="VIX","VIX only")
        return "https://cdn-api.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
    if provider=="fawaz":
        require(d==e and s.isalpha(),"one date and base currency")
        return f"https://cdn.jsdelivr.net/npm/@fawazahmed0/currency-api@{start}/v1/currencies/{s.lower()}.json"
    raise ValueError("unimplemented plan")

class Redirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        require(urlsplit(newurl).scheme=="https" and urlsplit(newurl).hostname==urlsplit(req.full_url).hostname,"unexpected redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def get(url, data=None, headers=None):
    require(urlsplit(url).scheme=="https","HTTPS required")
    req=Request(url,data=data,headers={"User-Agent":"trading-bot-research/1",**(headers or {})})
    with build_opener(Redirect()).open(req,timeout=60) as r:
        content=r.read(MAX_BYTES+1)
        require(len(content)<=MAX_BYTES,"response exceeds bound")
        return content

class Form(HTMLParser):
    def __init__(self):
        super().__init__();self.fields={}
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=="input" and a.get("id")=="tk" and a.get("value"):
            self.fields["tk"]=a["value"]

def acquire(provider,symbol,start,end=None,kind="tick",interval="M1",hour=0,week=1,*,fetch=None):
    fetch=get if fetch is None else fetch
    url=plan(provider,symbol,start,end,kind,interval,hour,week)
    if provider=="histdata":
        f=Form();f.feed(fetch(url).decode("utf-8"))
        require("tk" in f.fields,"public download form unavailable")
        d=day(start)
        raw=fetch("https://www.histdata.com/get.php",urlencode(dict(f.fields,date=d.year,datemonth=f"{d.year}{d.month:02d}",platform="ASCII",timeframe="T",fxpair=symbol.upper())).encode(),{"Referer":url,"Origin":"https://www.histdata.com","Content-Type":"application/x-www-form-urlencoded"})
        require(raw.startswith(b"PK"),"not ZIP")
    elif provider=="yahoo":
        import yfinance as yf
        tf={"M1":"1m","M5":"5m","M15":"15m","M30":"30m","H1":"1h","D1":"1d"}[interval]
        require(end and start<end,"Yahoo exclusive end required")
        frame=yf.Ticker(symbol).history(start=start,end=end,interval=tf,auto_adjust=False,actions=True)
        require(not frame.empty,"empty Yahoo history")
        raw=frame.to_csv().encode()
    else:
        raw=fetch(url)
        if provider=="fxcm": require(raw.startswith(b"\x1f\x8b"),"not gzip")
        if provider in ("biquote","algospecial","frankfurter","fawaz"):
            obj=json.loads(raw);require(isinstance(obj,(list,dict)) and not (isinstance(obj,dict) and obj.get("error")),"API error")
        if provider not in ("dukascopy","fxcm") and raw.lstrip().lower().startswith((b"<html",b"<!doctype")): raise ValueError("HTML instead of data")
    require(bool(raw),"empty response; coverage unresolved")
    return url,raw

def store(root,provider,symbol,raw,request,parameters):
    """Content-addressed raw archive. No overwrite; receipt includes acquisition time."""
    require(provider in REGISTRY and raw and len(raw)<=MAX_BYTES,"raw payload")
    digest=hashlib.sha256(raw).hexdigest()
    folder=Path(root)/provider/token(symbol)/digest
    folder.mkdir(parents=True,exist_ok=True)
    file=folder/"raw.bin"
    try:
        with file.open("xb") as f:f.write(raw)
    except FileExistsError:
        require(hashlib.sha256(file.read_bytes()).hexdigest()==digest,"existing raw corrupted")
    receipt=dict(provider=provider,symbol=symbol,sha256=digest,bytes=len(raw),request=request,parameters=parameters,
                 lineage=REGISTRY[provider]["lineage"],retrieved_ns=time.time_ns(),execution_qualified=False,coverage="UNVERIFIED")
    with (folder/f"receipt-{receipt['retrieved_ns']}.json").open("x") as f:json.dump(receipt,f,indent=2,sort_keys=True)
    return receipt

def import_archive(root,provider,symbol,path,parameters):
    """Stream larger public archives without decompressing or trusting their schema."""
    require(provider in REGISTRY and REGISTRY[provider]["access"]!="hold","file import blocked")
    parent=Path(root)/provider/token(symbol)
    parent.mkdir(parents=True,exist_ok=True)
    source=Path(path); h=hashlib.sha256(); size=0
    with tempfile.TemporaryDirectory(prefix=".import-",dir=parent) as tmp:
        staged=Path(tmp)/"raw.bin"
        with source.open("rb") as src, staged.open("xb") as dst:
            while True:
                block=src.read(1024*1024)
                if not block:break
                size+=len(block);require(size<=MAX_IMPORT_BYTES,"archive exceeds 2 GiB bound")
                h.update(block);dst.write(block)
        require(size>0,"empty archive")
        digest=h.hexdigest();folder=parent/digest;folder.mkdir(exist_ok=True)
        target=folder/"raw.bin"
        try:
            # Atomic publication of complete staged bytes on the same filesystem.
            import os
            os.link(staged,target)
        except FileExistsError:
            check=hashlib.sha256()
            with target.open("rb") as f:
                for block in iter(lambda:f.read(1024*1024),b""):check.update(block)
            require(check.hexdigest()==digest,"existing raw corrupted")
        receipt=dict(provider=provider,symbol=symbol,sha256=digest,bytes=size,request="local-import:"+source.name,
                     parameters=parameters,lineage=REGISTRY[provider]["lineage"],retrieved_ns=time.time_ns(),
                     execution_qualified=False,coverage="UNVERIFIED")
        with (folder/f"receipt-{receipt['retrieved_ns']}.json").open("x") as f:json.dump(receipt,f,indent=2,sort_keys=True)
    return receipt

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("command",choices=["list","plan","fetch","import-file"])
    p.add_argument("--provider",choices=REGISTRY);p.add_argument("--symbol",default="EURUSD")
    p.add_argument("--start");p.add_argument("--end");p.add_argument("--kind",default="tick")
    p.add_argument("--interval",default="M1");p.add_argument("--hour",type=int,default=0);p.add_argument("--week",type=int,default=1)
    p.add_argument("--root",default="data/raw");p.add_argument("--file");p.add_argument("--terms-reviewed",action="store_true")
    a=p.parse_args()
    if a.command=="list": print(json.dumps(list(REGISTRY.values()),indent=2));return
    require(a.provider,"provider required")
    args=(a.provider,a.symbol,a.start,a.end,a.kind,a.interval,a.hour,a.week)
    if a.command=="plan": print(plan(*args));return
    require(a.terms_reviewed,"review source license and request limits before acquisition")
    params=dict(start=a.start,end=a.end,kind=a.kind,interval=a.interval,hour=a.hour,week=a.week)
    if a.command=="import-file":
        require(a.file,"file required")
        receipt=import_archive(a.root,a.provider,a.symbol,a.file,params)
    else:
        url,raw=acquire(*args)
        receipt=store(a.root,a.provider,a.symbol,raw,url,params)
    print(json.dumps(receipt,indent=2))
if __name__=="__main__":main()
