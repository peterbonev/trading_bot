"""R168 completed-batch callback for original R169 tier diagnostics only."""
from collections import Counter
from dataclasses import asdict
import hashlib
import json
from r169.tiers import Observer


class BatchBridge:
    def __init__(self,symbol):
        self.observer=Observer(symbol);self.symbol=symbol;self.count=Counter();self.digest=hashlib.sha256();self.last_seq=0;self.last_at=-1
    def __call__(self,batch,quote,market_open):
        if quote.symbol!=self.symbol or quote.sequence<self.last_seq or type(market_open) is not bool or not batch or any(r['observed_at_ms']!=quote.at or r['end_ms']>quote.at for r in batch):raise ValueError('BATCH_BINDING')
        if quote.sequence==self.last_seq and quote.at!=self.last_at or quote.at<self.last_at:raise ValueError('BATCH_ORDER')
        self.last_seq=quote.sequence;self.last_at=quote.at
        self.count['batches']+=1
        pairs=self.observer.push(batch)
        if not market_open:
            self.observer.episode.reset()
            for t in self.observer.trackers.values():t.reset()
            self.count['unknown_market_batches']+=1
            return
        for observation,intent in pairs:
            self.count[intent.action]+=1
            self.digest.update((json.dumps(dict(sequence=quote.sequence,observation=asdict(observation),intent=asdict(intent)),sort_keys=True,separators=(',',':'),allow_nan=False)+'\n').encode())
    def result(self):
        return dict(kind='R170_BATCH_DIAGNOSTIC1',counts=dict(self.count),intent_sha256=self.digest.hexdigest(),actual_strategy_decisions=False,execution_enabled=False,admission='HOLD')


def run(directory,symbol,pins,start,evaluate,end,calendar_path,calendar_sha):
    from r168.continuity import run as continuity
    hook=BatchBridge(symbol[:3]+'/'+symbol[3:])
    out=continuity(directory,symbol,pins,start,evaluate,end,calendar_path,calendar_sha,on_batch=hook)
    return dict(continuity=out,tiers=hook.result(),execution_enabled=False,admission='HOLD')
