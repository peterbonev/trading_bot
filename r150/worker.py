"""Bounded asynchronous CPU forecast worker for shadow observation only."""
from dataclasses import dataclass
from math import isfinite,nan
from collections import OrderedDict
import multiprocessing as mp
import queue,time
from pathlib import Path
import re
M=60000
def monotonic_ms():return time.monotonic_ns()//1000000
@dataclass(frozen=True)
class Job:
    epoch:int
    symbol:str
    frame:int
    origin:int
    observed_at:int
    context:tuple
    submitted:int
def validate(j):
    if type(j.epoch) is not int or j.epoch<=0 or not re.fullmatch(r'[A-Z]{3}/[A-Z]{3}',j.symbol) or j.frame not in (1,5) or type(j.origin) is not int or j.origin<0 or j.origin%(j.frame*M) or j.observed_at<j.origin:raise ValueError('job identity')
    if len(j.context)!=256 or sum(isfinite(x) for x in j.context)<128 or not isfinite(j.context[-1]) or any(isfinite(x) and x<=0 for x in j.context) or any(x in (float('inf'),float('-inf')) for x in j.context):raise ValueError('context')
def output(q):
    a=tuple(tuple(float(y) for y in row) for row in q)
    if len(a)!=7 or any(len(r)!=21 or any(not isfinite(y) or y<=0 for y in r) or any(b<a-1e-5 for a,b in zip(r,r[1:])) for r in a):raise ValueError('quantiles')
    return a
def child(requests,results,mode,path):
    try:
        if mode=='model':
            from r119.switch import LongTimestral
            model=LongTimestral(path)
            if model.session.get_providers()!=['CPUExecutionProvider']:raise ValueError('provider')
            predict=lambda j:model.predict(j.context,7)[0]
        elif mode=='fixture':
            predict=lambda j:[[j.context[-1]]*21 for _ in range(7)]
        elif mode=='slow':
            def predict(j):
                time.sleep(2);return [[j.context[-1]]*21 for _ in range(7)]
        elif mode=='fail':
            def predict(j):raise ValueError('fixture')
        else:raise ValueError('mode')
        results.put(('READY',mode))
        while True:
            j=requests.get()
            if j is None:return
            try:
                validate(j);start=monotonic_ms();q=output(predict(j));finish=monotonic_ms()
                results.put(('OK',j,q,start,finish))
            except Exception:results.put(('FAIL',j))
    except Exception:results.put(('ERROR',))
class Worker:
    def __init__(self,mode='model',path=None,deadline_ms=5000):
        if type(deadline_ms) is not int or not 1<=deadline_ms<=60000:raise ValueError('deadline')
        self.clock=monotonic_ms;self.deadline=deadline_ms;self.epoch=None;self.pending=None;self.pending_invalidated=False;self.ready=False;self.held=False;self.completed=OrderedDict();self.dropped=0;self.failed=0
        ctx=mp.get_context('spawn');self.requests=ctx.Queue(1);self.results=ctx.Queue(2)
        self.process=ctx.Process(target=child,args=(self.requests,self.results,mode,str(path or '')),daemon=True);self.process.start()
    def reset(self,epoch=None):
        self.epoch=epoch;self.completed.clear()
        if self.pending is not None:self.pending_invalidated=True
        # Do not release pending slot until result arrives or worker is killed.
    def drain(self):
        if self.held:return
        while True:
            try:r=self.results.get_nowait()
            except queue.Empty:break
            if r[0]=='READY':self.ready=True;continue
            if r[0]=='ERROR':self.held=True;self.failed+=1;break
            j=self.pending
            if j is None or (r[1].epoch,r[1].symbol,r[1].frame,r[1].origin,r[1].submitted)!=(j.epoch,j.symbol,j.frame,j.origin,j.submitted):self.held=True;self.failed+=1;break
            self.pending=None
            if r[0]!='OK':self.failed+=1;continue
            _,_,q,start,finish=r;now=self.clock()
            if self.pending_invalidated or j.epoch!=self.epoch or not j.submitted<=start<=finish<=now or now-j.submitted>self.deadline:self.dropped+=1;continue
            try:q=output(q)
            except ValueError:self.failed+=1;continue
            key=(j.epoch,j.symbol,j.frame,j.origin)
            self.completed[key]=(q,finish,now,j.observed_at,start-j.submitted,finish-start)
            while len(self.completed)>160:self.completed.popitem(last=False)
        if self.pending and self.clock()-self.pending.submitted>self.deadline:
            self.held=True;self.failed+=1
        if not self.process.is_alive():self.held=True
        if self.held:self.completed.clear()
    def submit(self,epoch,symbol,frame,origin,observed_at,context):
        self.drain()
        if self.held or not self.ready or self.pending is not None or epoch!=self.epoch:self.dropped+=1;return False
        j=Job(epoch,symbol,frame,origin,observed_at,tuple(context),self.clock());validate(j)
        if (epoch,symbol,frame,origin) in self.completed:return False
        try:self.requests.put_nowait(j)
        except queue.Full:self.dropped+=1;return False
        self.pending=j;self.pending_invalidated=False;return True
    def close(self):
        # Shutdown occurs outside market callbacks; do not wait indefinitely on a failed model.
        self.process.terminate() if self.process.is_alive() else None
        self.process.join(3)
        if self.process.is_alive():self.process.kill();self.process.join(3)
        for q in (self.requests,self.results):q.cancel_join_thread();q.close()
        self.held=True;self.completed.clear()
