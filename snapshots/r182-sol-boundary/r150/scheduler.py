"""Event-driven asynchronous model evidence. No inference waits or trade authority."""
from collections import OrderedDict
from math import nan,isfinite
from r150.worker import M
from dataclasses import dataclass
@dataclass(frozen=True)
class Forecast:
    current_origin:int
    prior_origin:int
    past:tuple
    current:tuple
    prior:tuple
class Scheduler:
    def __init__(self,worker):
        self.worker=worker;self.epoch=None;self.history={};self.last={}
    def reset(self,epoch=None):
        self.epoch=epoch;self.history.clear();self.last.clear();self.worker.reset(epoch)
    def push(self,epoch,symbol,rows):
        if epoch!=self.epoch:self.reset(epoch)
        self.worker.drain()
        candidates=[]
        for r in rows:
            n={'M1':1,'M5':5}.get(r['frame'])
            if n is None:continue
            t=r['end_ms'];step=n*M;k=(symbol,n)
            if t%step or r['start_ms']!=t-step or t<=self.last.get(k,-1):raise ValueError('candle order')
            self.last[k]=t
            if not (r['full_window'] and r['all_minutes_mid_observed'] and r['mid2'] is not None):continue
            x=r['mid2'][3]/r['mid2_scale']
            if not isfinite(x) or x<=0:raise ValueError('close')
            h=self.history.setdefault(k,OrderedDict());h[t]=x
            while len(h)>258:h.popitem(last=False)
            context=tuple(h.get(t-j*step,nan) for j in range(255,-1,-1))
            if sum(isfinite(v) for v in context)>=128:candidates.append((n,t,r['observed_at_ms'],context))
        # One in flight globally. At shared boundaries prioritize M5, otherwise
        # an M1 job would systematically prevent every M5 request.
        if candidates:
            n,t,seen,context=max(candidates,key=lambda x:(x[1],x[0]))
            self.worker.submit(epoch,symbol,n,t,seen,context)
    def evidence(self,symbol,t,observed_at,decision_mono):
        self.worker.drain()
        if self.worker.held or observed_at<t:return None
        out={}
        for n in (1,5):
            step=n*M;a=t-step;b=t-2*step
            if t%step:return None
            cur=self.worker.completed.get((self.epoch,symbol,n,a));prior=self.worker.completed.get((self.epoch,symbol,n,b))
            if cur is None or prior is None or max(cur[2],prior[2])>decision_mono or max(cur[3],prior[3])>observed_at:return None
            h=self.history.get((symbol,n),{});past=tuple(h.get(t-j*step,nan) for j in range(19,-1,-1))
            if not all(isfinite(v) and v>0 for v in past):return None
            out[n]=Forecast(a,b,past,cur[0],prior[0])
        return out
