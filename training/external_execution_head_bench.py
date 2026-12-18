"""Synthetic offline benchmark; includes five actual fsync calls per event."""
import argparse
import json
import resource
import tempfile
import time
from array import array
from pathlib import Path
from combined_execution_journal import create, proposed
from external_execution_head import HeadStore, Session


def benchmark(n, root=None):
    scope = dict(schema='TBDEMOJOURNALSCOPE02', environment='demo', broker='synthetic',
                 account_alias='benchmark', journal_id='head-bench')
    with tempfile.TemporaryDirectory(dir=root) as d:
        j,h = Path(d)/'journal',Path(d)/'head'
        old=create(j,scope)
        with HeadStore(h,old[0],initialize=old): pass
        lat=array('Q')
        with Session(j,h,scope) as s:
            start=time.perf_counter()
            for k in range(n):
                oid=k//3+1
                e=dict(seq=k+1,order_id=oid,kind=('INTENT','ACK_ACCEPT','FILL')[k%3]);rows=[]
                if k%3==0: e.update(symbol='EURUSD',side='LONG',quantity='2')
                if k%3==2:
                    e.update(fill_id=oid,quantity='2',price='10')
                    rows=[dict(fill_id=oid,position_id=oid,kind='OPEN',quantity='2')]
                t=time.perf_counter_ns()
                nxt=proposed(s.store.scope,old,e,rows)[0]
                old=s.append(e,rows,nxt)
                lat.append(time.perf_counter_ns()-t)
            elapsed=time.perf_counter()-start
            status=s.status()
            assert status['sequence']==n and len(status['positions'])==n//3
            assert not status['order_authorized']
            del status
        t=time.perf_counter()
        with Session(j,h,scope) as s:
            status=s.status()
            assert status['sequence']==n and len(status['positions'])==n//3
            assert s.store.committed==old and s.store.pending is None
        reopen=time.perf_counter()-t
        ordered=sorted(lat)
        return dict(events=n,positions=n//3,append_seconds=elapsed,events_per_second=n/elapsed,
                    p50_ms=ordered[(n-1)*50//100]/1e6,p95_ms=ordered[(n-1)*95//100]/1e6,
                    p99_ms=ordered[(n-1)*99//100]/1e6,max_ms=ordered[-1]/1e6,
                    reopen_with_status_seconds=reopen,peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                    journal_bytes=j.stat().st_size,head_bytes=h.stat().st_size,
                    real_data=False,order_authorized=False,production_qualified=False)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--events',type=int,default=100000);p.add_argument('--root')
    args=p.parse_args();assert args.events>0
    print(json.dumps(benchmark(args.events,args.root),sort_keys=True),flush=True)
