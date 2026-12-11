"""Unified local shadow observer. No order dispatch, live credentials or execution authority."""
from r153.status import StatusObserver
from r152.audit import review
from r150.scheduler import Scheduler
from r150.worker import Worker,monotonic_ms
from r151.admission import Admission
from copy import deepcopy

class Unified(StatusObserver):
    def __init__(self,worker,ticks,cost_bps,clock=monotonic_ms):
        super().__init__()
        self.worker=worker;self.clock=clock
        self.forecast_scheduler=Scheduler(worker)
        self.admission=Admission(self.forecast_scheduler,ticks,cost_bps,clock=clock)
        self.reviews=[];self.review_failures=0;self.restriction_resets=0
        self.max_reviews=1000
    def push(self,line):
        # Detect a status transition before forwarding; validate via base observer first.
        previous=None;symbol=None
        if line.startswith(b'AI '):
            fields=line.split()
            if len(fields)==6:
                symbol=fields[3].decode('ascii',errors='replace')
                previous=self.status.get(symbol)
        old=self.shadow_decisions[-1] if self.shadow_decisions else None
        super().push(line)
        if symbol is not None and symbol in self.status:
            current=self.status[symbol]
            if previous is not None and previous['status']!=current['status']:
                # Conservative global reset because the worker has one global in-flight slot.
                self.forecast_scheduler.reset(self.active['F'])
                self.admission.reset()
                self.restriction_resets+=1
        if line.startswith(b'W ') and self.shadow_decisions and self.shadow_decisions[-1] is not old:
            # Base observer has now copied the exact quote; no database IO on callback.
            q=self.quotes[-1]
            decisions=[]
            for d in reversed(self.shadow_decisions):
                if (d['epoch'],d['sequence'],d['symbol'])!=(q.epoch,q.sequence,q.symbol):break
                decisions.append(d)
            try:
                for d in reversed(decisions):
                    s=self.snapshot(self.clock());r=review(s,d)
                    if len(self.reviews)>=self.max_reviews:raise ValueError('diagnostic buffer limit')
                    self.reviews.append((s,deepcopy(d),r))
            except Exception:
                self.review_failures+=1
                self.admission.reset()
                self.forecast_scheduler.reset(self.active.get('F'))
    def archive(self,ledger):
        # Explicit offline operation, after session ends. No dispatchable intent.
        if self.active:raise ValueError('archive requires inactive session')
        return [ledger.record(s,d) for s,d,r in self.reviews]
