"""Resumable offline acquisition. Linux, single shared root, no background work.
Explicit request units; failures are held, not automatically retried.
All HTTP requests in this runner pass the persistent per-provider budget.
"""
import argparse
import datetime as dt
import fcntl
import hashlib
import json
import os
import time
from pathlib import Path
from urllib.error import HTTPError
from email.utils import parsedate_to_datetime
from anonymous_acquisition import REGISTRY, acquire, plan, store, require, get, day, token

# Conservative local ceilings, not advertised provider entitlements.
# AlgoSpecial documented 60/minute and 1000/day: use strictly below both.
LIMITS = {p:(1., 500) for p in REGISTRY}
LIMITS.update(histdata=(3.,200),algospecial=(2.,900),dukascopy=(1.,5000))
MAX_JOBS = 100000

def canonical(x):
    return json.dumps(x, sort_keys=True, separators=(",",":"), allow_nan=False).encode()

def identity(job):
    return hashlib.sha256(canonical(job)).hexdigest()

def validate(job):
    require(type(job) is dict and set(job)=={"provider","symbol","start","end","kind","interval","hour","week"},"job schema")
    require(job["provider"] in REGISTRY and REGISTRY[job["provider"]]["access"] in ("direct","form"),"not a bounded HTTP adapter")
    require(type(job["hour"]) is int and type(job["week"]) is int,"archive unit")
    require(job["provider"]!="biquote","rolling snapshot is not a historical backfill")
    require(job["kind"] in ("tick","bar","reference","macro"),"kind")
    expected=REGISTRY[job["provider"]]["kind"].split("+")
    require(job["kind"] in expected,"provider/kind mismatch")
    if job["provider"]=="algospecial":
        # A day of M1 is at most 1440 completed bars, below the 2000 cap.
        require(job["start"]==job["end"],"one day per preview request")
    if job["provider"]=="cftc":
        require((day(job["end"])-day(job["start"])).days<=30,"bounded COT interval")
    plan(**job)
    return job

def hourly(symbol,start,end,calendar=None):
    """Inclusive UTC dates. Optional verified calendar intervals in epoch minutes.
    Without a calendar include every hour, including possible market closures.
    No assumption about holidays or weekend boundaries.
    """
    token(symbol); a,b=day(start),day(end)
    require(a<=b and (b-a).days<3660,"date span")
    epoch=dt.date(1970,1,1)
    while a<=b:
        for h in range(24):
            t=(a-epoch).days*1440+h*60
            if calendar is not None:
                require(calendar.start<=t and t+60<=calendar.end,"calendar coverage")
                if not calendar.expected(t,t+60):continue
            yield dict(provider="dukascopy",symbol=symbol,start=a.isoformat(),end=a.isoformat(),kind="tick",interval="M1",hour=h,week=1)
        a+=dt.timedelta(days=1)

def monthly(symbol,start,end):
    a,b=day(start),day(end)
    require(a.day==b.day==1 and a<=b,"month boundaries")
    while a<=b:
        yield dict(provider="histdata",symbol=symbol,start=a.isoformat(),end=a.isoformat(),kind="tick",interval="M1",hour=0,week=1)
        a=dt.date(a.year+(a.month==12),a.month%12+1,1)

def append(f,record):
    f.seek(0,2); f.write(canonical(record).decode()+"\n"); f.flush(); os.fsync(f.fileno())

def records(f):
    f.seek(0)
    rows=[]
    for line in f:
        require(line.endswith("\n"),"incomplete journal; reconcile manually")
        rows.append(json.loads(line))
    return rows

class Hold(Exception):pass

def retry_after(value,now):
    if value:
        try:return now+max(60,int(value))
        except ValueError:
            try:return max(now+60,parsedate_to_datetime(value).timestamp())
            except (ValueError,TypeError,OverflowError):pass
    return now+86400

def run(root,jobs,*,terms_reviewed=False,max_jobs=100,fetch=get,clock=time.time,sleep=time.sleep):
    require(terms_reviewed,"review each provider's terms first")
    require(type(max_jobs) is int and 0<max_jobs<=MAX_JOBS,"job bound")
    jobs=tuple(validate(j) for j in jobs)
    require(len(jobs)<=MAX_JOBS and len({identity(j) for j in jobs})==len(jobs),"manifest size/duplicate")
    root=Path(root);state=root/"_acquisition";state.mkdir(parents=True,exist_ok=True)
    results=[]
    # One writer across providers and jobs in this root. Lock held during
    # request; crash after BEGIN is explicitly held instead of retried.
    with (state/"lock").open("a+") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        with (state/"journal.jsonl").open("a+",encoding="utf-8") as log:
            rows=records(log)
            latest={r["job"]:r for r in rows if r["type"]=="job"}
            requests={}
            blocked={}
            for r in rows:
                if r["type"]=="request":requests.setdefault(r["provider"],[]).append(r["at"])
                elif r["type"]=="block":blocked[r["provider"]]=max(blocked.get(r["provider"],0),r["until"])
            attempts=0
            for job in jobs:
                ident=identity(job);p=job["provider"]
                if ident in latest:
                    old=latest[ident]
                    if old["status"]=="DONE":
                        path=root/p/token(job["symbol"])/old["sha256"]/"raw.bin"
                        require(path.is_file(),"completed payload missing")
                        with path.open("rb") as f:require(hashlib.file_digest(f,"sha256").hexdigest()==old["sha256"],"completed payload corrupt")
                    results.append({"job":ident,"status":"SKIP_"+old["status"]});continue
                if attempts>=max_jobs:break
                if blocked.get(p,0)>clock():
                    results.append({"job":ident,"status":"PROVIDER_HOLD"});continue
                gap,cap=LIMITS[p]
                def gated(url,data=None,headers=None):
                    now=clock();hist=requests.setdefault(p,[])
                    if hist and now<hist[-1]:raise Hold("clock reversed")
                    recent=[x for x in hist if x>now-86400]
                    if len(recent)>=cap:raise Hold("rolling 24h quota")
                    delay=max(0,gap-(now-hist[-1])) if hist else 0
                    if delay:sleep(delay);now=clock()
                    if hist and now-hist[-1]<gap:raise Hold("spacing not satisfied")
                    append(log,dict(type="request",provider=p,at=now,job=ident))
                    hist.append(now)
                    return fetch(url,data,headers)
                # Quota check before BEGIN avoids marking a never-started unit failed.
                gap,cap=LIMITS[p]
                if len([t for t in requests.get(p,[]) if t>clock()-86400])+(2 if p=="histdata" else 1)>cap:
                    results.append({"job":ident,"status":"QUOTA_HOLD"});continue
                begin=dict(type="job",job=ident,status="BEGIN",provider=p,at=clock(),parameters=job)
                append(log,begin);attempts+=1
                try:
                    url,raw=acquire(**job,fetch=gated)
                    receipt=store(root,p,job["symbol"],raw,url,job)
                    result=dict(type="job",job=ident,status="DONE",provider=p,at=clock(),sha256=receipt["sha256"],bytes=receipt["bytes"])
                except Exception as exc:
                    result=dict(type="job",job=ident,status="HOLD",provider=p,at=clock(),error=type(exc).__name__)
                    if isinstance(exc,HTTPError):
                        result["http_status"]=exc.code
                        if exc.code in (401,403,429,503):
                            until=retry_after(exc.headers.get("Retry-After") if exc.headers else None,clock())
                            blocked[p]=until;append(log,dict(type="block",provider=p,until=until))
                    # Network/schema failures stop this provider for this run;
                    # do not walk thousands of missing archive URLs.
                    blocked[p]=max(blocked.get(p,0),clock()+86400)
                    append(log,dict(type="block",provider=p,until=blocked[p]))
                append(log,result);results.append(result)
    return results

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest",type=Path);parser.add_argument("--root",default="data/raw")
    parser.add_argument("--max-jobs",type=int,default=100);parser.add_argument("--terms-reviewed",action="store_true")
    args=parser.parse_args()
    require(args.manifest.stat().st_size<=32*1024*1024,"manifest too large")
    jobs=json.loads(args.manifest.read_text())
    require(type(jobs) is list,"manifest array")
    print(json.dumps(run(args.root,jobs,terms_reviewed=args.terms_reviewed,max_jobs=args.max_jobs),indent=2))
if __name__=="__main__":main()
