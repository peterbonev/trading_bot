"""R111 streaming MT5 diagnostic candles; never execution admission."""
import argparse
import hashlib
import json
import os
import tempfile
from pathlib import Path
from r108.coverage import M, windows, canonical
from r110.bridge import pinned, replay, require

FRAMES = {'M1':1,'M5':5,'M15':15,'H1':60,'H4':240,'D1':1440}
PRICES = ('bid','ask','mid2')
COUNTS = ('minutes','missing_minutes','empty_page_minutes','silent_minutes','snapshots',
          'unavailable','crossed','unknown_flags','flag_conflict','bid_updates','ask_updates',
          'trade_only','unknown_age','stale','mid_samples','mid_minutes')


def blank(a,b):
    return dict(start_ms=a,end_ms=b,**dict.fromkeys(PRICES),**dict.fromkeys(COUNTS,0))


def add(bar,key,p):
    x=bar[key];bar[key]=[p]*4 if x is None else [x[0],max(x[1],p),min(x[2],p),p]


def merge(bar,m):
    for k in PRICES:
        x,y=bar[k],m[k]
        if y is not None:bar[k]=y.copy() if x is None else [x[0],max(x[1],y[1]),min(x[2],y[2]),y[3]]
    for k in COUNTS:bar[k]+=m[k]


def minute_bars(events,p,max_age):
    require(type(max_age) is int and max_age>=0,'invalid quote age')
    it=iter(events);ev=next(it,None);times=[None,None];previous=None
    for a,b in windows(p):
        require(ev is not None and ev[:3]==('PAGE',a,b) and ev[3] in ('RETURNED','EMPTY','MISSING'),'unexpected page marker')
        state=ev[3];ev=next(it,None);seen=0
        for t in range(a,b,M):
            m=blank(t,t+M);m['minutes']=1
            if state!='RETURNED':
                m['missing_minutes' if state=='MISSING' else 'empty_page_minutes']=1
                times=[None,None];previous=None
            while ev is not None and ev[0]!='PAGE' and ev[1]<t+M:
                status,ts,bid,ask,flags=ev
                require(state=='RETURNED' and t<=ts<b,'event outside returned page')
                seen+=1;m['snapshots']+=1
                invalid={'UNAVAILABLE':'unavailable','CROSSED':'crossed','UNKNOWN_FLAGS':'unknown_flags'}.get(status)
                if invalid is None:
                    require(status=='QUOTE_SNAPSHOT' and 0<bid<=ask and 0<flags<=126 and not flags & ~126,'invalid snapshot')
                    if previous is not None:
                        require(ts>=previous[0],'unordered snapshot')
                        if (bid!=previous[1] and not flags&2) or (ask!=previous[2] and not flags&4):invalid='flag_conflict'
                if invalid is not None:
                    m[invalid]+=1;times=[None,None];previous=None
                else:
                    previous=(ts,bid,ask)
                    for i,(mask,key,price) in enumerate(((2,'bid',bid),(4,'ask',ask))):
                        if flags&mask:times[i]=ts;m[key+'_updates']+=1;add(m,key,price)
                    if not flags&6:m['trade_only']+=1
                    if None in times:m['unknown_age']+=1
                    elif ts-min(times)>max_age:m['stale']+=1
                    elif flags&6:m['mid_samples']+=1;add(m,'mid2',bid+ask)
                ev=next(it,None)
            if state=='RETURNED' and not m['snapshots']:
                m['silent_minutes']=1;times=[None,None];previous=None
            m['mid_minutes']=int(bool(m['mid_samples']))
            yield m
        require((state=='RETURNED')==bool(seen) and (ev is None or ev[0]=='PAGE'),'page event count or bounds mismatch')
    require(ev is None,'unexpected trailing events')


def candles(events,p,scale,max_age):
    require(type(scale) is int and scale in (1,10,100,1000,10000,100000,1000000,10000000,100000000),'invalid scale')
    acc={}
    for m in minute_bars(events,p,max_age):
        for frame,n in FRAMES.items():
            width=n*M;a=m['start_ms']//width*width;bar=acc.setdefault(frame,blank(a,a+width))
            merge(bar,m)
            if m['end_ms']==bar['end_ms']:
                del acc[frame]
                yield dict(**bar,frame=frame,available_at_ms=bar['end_ms'],price_scale=scale,mid2_scale=2*scale,
                           full_window=bar['minutes']==n,all_minutes_mid_observed=bar['mid_minutes']==n,market_coverage_verified=False)


def build(root,pin,out,max_age=1000):
    m=pinned(root/'manifest.json',pin);p=m['plan'];scale=m['price_scale']
    require(type(max_age) is int and max_age>=0,'invalid quote age')
    out.parent.mkdir(parents=True,exist_ok=True)
    counts=dict.fromkeys(FRAMES,0);totals=dict.fromkeys(COUNTS,0);h=hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=out.parent,prefix='.r111-',delete=False) as f:
        tmp=Path(f.name)
        try:
            def write(obj):
                raw=canonical(obj)+b'\n';f.write(raw);h.update(raw)
            write(dict(kind='R111_MT5_CANDLES1',plan=p,binary_manifest_sha256=pin,price_scale=scale,max_age_ms=max_age,
                       frame_alignment='UTC',market_coverage_verified=False,strategy_admission='HOLD'))
            for row in candles(replay(root,pin),p,scale,max_age):
                counts[row['frame']]+=1
                if row['frame']=='M1':
                    for k in COUNTS:totals[k]+=row[k]
                write(row)
            require(totals['minutes']==(p['end_ms']-p['start_ms'])//M,'minute count mismatch')
            write(dict(kind='END',counts=counts,minute_totals=totals,content_sha256=h.hexdigest()))
            f.flush();os.fsync(f.fileno())
        except BaseException:tmp.unlink(missing_ok=True);raise
    try:
        try:os.link(tmp,out)
        except FileExistsError:
            with out.open('rb') as f:require(hashlib.file_digest(f,'sha256').hexdigest()==h.hexdigest(),'immutable candle conflict')
        fd=os.open(out.parent,os.O_RDONLY|os.O_DIRECTORY)
        try:os.fsync(fd)
        finally:os.close(fd)
    finally:tmp.unlink(missing_ok=True)
    return dict(decision='DIAGNOSTIC_CANDLES_PASS',strategy_admission='HOLD',sha256=h.hexdigest(),counts=counts,minute_totals=totals)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    p.add_argument('--manifest-sha',required=True);p.add_argument('--max-age-ms',type=int,default=1000)
    a=p.parse_args();print(json.dumps(build(a.root,a.manifest_sha,a.output,a.max_age_ms),indent=2))
