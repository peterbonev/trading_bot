"""Bounded offline forecast scheduler, compatible with R130 origin conventions.
Injected fixture predictor only; no model download or actual inference claim."""
from dataclasses import dataclass
from math import isfinite,nan
from collections import OrderedDict
from events import MINUTE
@dataclass(frozen=True)
class Forecast:
    current_origin:int
    prior_origin:int
    past:tuple
    current:tuple
    prior:tuple

class Scheduler:
    def __init__(self,predictor):
        self.predictor=predictor;self.closes={n:OrderedDict() for n in (1,5)};self.pred={n:OrderedDict() for n in (1,5)};self.last={};self.failures=0
    @staticmethod
    def bounded(m,k,v,limit):
        m[k]=v
        while len(m)>limit:m.popitem(last=False)
    def push(self,rows):
        for r in rows:
            n={'M1':1,'M5':5}.get(r['frame'])
            if n is None:continue
            t=r['end_ms'];step=n*MINUTE
            if t%step or r['start_ms']!=t-step or t<=self.last.get(n,-1):raise ValueError('forecast order')
            self.last[n]=t
            valid=r['full_window'] and r['all_minutes_mid_observed'] and r['mid2'] is not None
            if not valid:continue
            price=r['mid2'][3]/r['mid2_scale']
            if not isfinite(price) or price<=0:raise ValueError('forecast close')
            self.bounded(self.closes[n],t,price,258)
            # Original R130 context keys are bar-open times; our keys are closes.
            x=tuple(self.closes[n].get(t-j*step,nan) for j in range(255,-1,-1))
            if sum(isfinite(y) for y in x)<128:continue
            try:
                # Seven rows retain the delayed current/prior alignment used by R130.
                q=tuple(tuple(float(y) for y in row) for row in self.predictor(n,t,x,7))
                if len(q)!=7 or any(len(row)!=21 or any(not isfinite(y) or y<=0 for y in row) or any(b<a-1e-5 for a,b in zip(row,row[1:])) for row in q):raise ValueError('forecast output')
                self.bounded(self.pred[n],t,(r['observed_at_ms'],q),4)
            except Exception:
                self.failures+=1
                # Never substitute a previous forecast under the failed origin.
    def evidence(self,t,observed_at):
        if type(t) is not int or type(observed_at) is not int or observed_at<t:return None
        out={}
        for n in (1,5):
            step=n*MINUTE
            if t%step:return None
            a=t-step;b=t-2*step
            if a not in self.pred[n] or b not in self.pred[n]:return None
            x,cur=self.pred[n][a];y,prior=self.pred[n][b]
            if max(x,y)>observed_at:return None
            past=tuple(self.closes[n].get(t-j*step,nan) for j in range(19,-1,-1))
            if not all(isfinite(v) and v>0 for v in past):return None
            out[n]=Forecast(a,b,past,cur,prior)
        return out
