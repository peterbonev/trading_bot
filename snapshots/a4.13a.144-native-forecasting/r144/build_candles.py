"""Build diagnostic R95 candles from independently checked BI5 pairs."""
import argparse
import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path
from bi5 import *
sys.path.insert(0,str(ROOT/'r95'))
from candles import candles,FRAMES
from tick_store import mkdir_durable,syncdir
def build(root,symbol,dataset,start,end,span,out):
    contract(symbol,start,span)
    if type(end) is not int or end<=start or end%span or end-start>120*DAY:raise ValueError('aligned bounded interval')
    # Preflight every page, including empty decoded files, before publishing candles.
    sources=[]
    for a in range(start,end,span):
        _,r=verified_pair(root,symbol,dataset,a,span);sources.append(r)
    def side(index):
        for a,r in zip(range(start,end,span),sources):
            sides,current=verified_pair(root,symbol,dataset,a,span)
            if current!=r:raise ValueError('source changed')
            yield from sides[index]
    out=Path(out);mkdir_durable(out.parent)
    counts=dict.fromkeys(FRAMES,0);h=hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=out.parent,prefix='.pending-',delete=False) as f:
        tmp=Path(f.name)
        try:
            def write(x):
                b=canonical(x)+b'\n';f.write(b);h.update(b)
            write(dict(kind='R144_BI5_CANDLES1',venue=VENUE,symbol=symbol,contract=dataset,start_ms=start,end_ms=end,span_ms=span,price_scale=SCALE,paired=True,frame_alignment='UTC',market_coverage_verified=False,diagnostic_only=True,source_manifest_sha256=digest(canonical(sources))))
            for r in candles(side(0),side(1),start,end,0,SCALE,True):
                counts[r['frame']]+=1;write(dict(r,diagnostic_only=True))
            f.write(canonical(dict(kind='END',counts=counts,content_sha256=h.hexdigest()))+b'\n')
            f.flush();os.fsync(f.fileno())
        except BaseException:tmp.unlink(missing_ok=True);raise
    try:
        try:os.link(tmp,out)
        except FileExistsError:
            with tmp.open('rb') as a,out.open('rb') as b:
                if hashlib.file_digest(a,'sha256').digest()!=hashlib.file_digest(b,'sha256').digest():raise ValueError('immutable output conflict')
        syncdir(out.parent)
    finally:tmp.unlink(missing_ok=True)
    return dict(counts=counts,files=len(sources),empty_files=sum(r['paired_ticks']==0 for r in sources),ticks=sum(r['paired_ticks'] for r in sources),market_coverage_verified=False)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('root','symbol','dataset','output'):p.add_argument('--'+k,required=True)
    for k in ('start-ms','end-ms','span-ms'):p.add_argument('--'+k,type=int,required=True)
    a=p.parse_args();print(json.dumps(build(a.root,a.symbol,a.dataset,a.start_ms,a.end_ms,a.span_ms,a.output),sort_keys=True))
