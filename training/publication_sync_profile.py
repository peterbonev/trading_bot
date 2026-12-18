"""Offline synthetic publication latency attribution; real fsync, no broker I/O."""
import argparse, json, os, tempfile, time
from pathlib import Path
from combined_execution_journal import create, proposed
from external_execution_head import HeadStore, Session

PHASES=('prepare_file','prepare_directory','journal','commit_file','commit_directory')


def summarize(values):
    n=len(values);v=sorted(values)
    return dict(count=n,total_ms=sum(v)/1e6,mean_ms=sum(v)/n/1e6,
                p50_ms=v[(n-1)*50//100]/1e6,p95_ms=v[(n-1)*95//100]/1e6,
                p99_ms=v[(n-1)*99//100]/1e6,max_ms=v[-1]/1e6)


def profile(n,root=None):
    if type(n) is not int or n<=0:raise ValueError('positive event count required')
    scope=dict(schema='TBDEMOJOURNALSCOPE02',environment='demo',broker='synthetic',account_alias='profile',journal_id='sync-profile')
    phases=[[] for _ in PHASES];total=[];residual=[];real=os.fsync
    with tempfile.TemporaryDirectory(dir=root) as d:
        j,h=Path(d)/'journal',Path(d)/'head';old=create(j,scope)
        with HeadStore(h,old[0],initialize=old):pass
        with Session(j,h,scope) as s:
            count=0;durations=[]
            def sync(fd):
                nonlocal count
                if count>=5:raise AssertionError('unexpected sync count')
                t=time.perf_counter_ns();real(fd);v=time.perf_counter_ns()-t
                phases[count].append(v);durations.append(v);count+=1
            os.fsync=sync
            try:
                for k in range(n):
                    oid=k//3+1;e=dict(seq=k+1,order_id=oid,kind=('INTENT','ACK_ACCEPT','FILL')[k%3]);rows=[]
                    if k%3==0:e.update(symbol='EURUSD',side='LONG',quantity='2')
                    if k%3==2:
                        e.update(fill_id=oid,quantity='2',price='10');rows=[dict(fill_id=oid,position_id=oid,kind='OPEN',quantity='2')]
                    count=0;durations.clear();t=time.perf_counter_ns()
                    old=s.append(e,rows,proposed(s.store.scope,old,e,rows)[0]);v=time.perf_counter_ns()-t
                    if count!=5:raise AssertionError('missing sync barrier')
                    total.append(v);residual.append(v-sum(durations))
            finally:os.fsync=real
            assert s.status()['sequence']==n and len(s.status()['positions'])==n//3
        with Session(j,h,scope) as s:
            assert s.store.committed==old and s.store.pending is None and s.status()['sequence']==n
            assert len(s.status()['positions'])==n//3 and not s.status()['order_authorized']
    return dict(events=n,phases={k:summarize(v) for k,v in zip(PHASES,phases)},
                total=summarize(total),non_sync=summarize(residual),
                sync_share=sum(map(sum,phases))/sum(total),real_data=False,production_qualified=False)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--events',type=int,default=1000);p.add_argument('--root');a=p.parse_args()
    print(json.dumps(profile(a.events,a.root),sort_keys=True))
