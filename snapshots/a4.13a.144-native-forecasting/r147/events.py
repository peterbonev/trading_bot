"""Causal shadow observation pipeline; no broker transport or executable state."""
from dataclasses import dataclass
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/p) for p in ('r95','r97c','r97b')]
from candles import blank,add,merge,finish,FRAMES,COUNTS,MINUTE
from technical import Indicators,FRAMES as TECH_FRAMES,evidence
from fibonacci import Engine,Bar,admit
SCALE=100000000
MAX_GAP=1440*MINUTE
@dataclass(frozen=True)
class Quote:
    epoch:int
    sequence:int
    symbol:str
    at:int
    bid:int
    ask:int
    def validate(self):
        import re
        if any(type(x) is not int for x in (self.epoch,self.sequence,self.at,self.bid,self.ask)) or not 0<self.epoch<2**63 or not 0<self.sequence<2**63 or not 0<=self.at<2**63-MAX_GAP or not 0<self.bid<=self.ask<=2**62-1 or not re.fullmatch(r'[A-Z]{3}/[A-Z]{3}',self.symbol):
            raise ValueError('invalid observation')
class Stream:
    """One epoch/symbol. No forward fill and no final unfinished candle flush."""
    def __init__(self,epoch,symbol):
        self.epoch=epoch;self.symbol=symbol;self.last=None;self.minute=None;self.acc={};self.hold=False
    def push(self,q):
        if self.hold:raise ValueError('stream held')
        try:
            q.validate()
            if (q.epoch,q.symbol)!=(self.epoch,self.symbol):raise ValueError('stream identity')
            if self.last and (q.sequence<=self.last.sequence or q.at<self.last.at):raise ValueError('sequence/time regression')
            if self.last and q.at-self.last.at>MAX_GAP:raise ValueError('gap exceeds bounded stream')
            t=q.at//MINUTE*MINUTE;out=[]
            if self.minute is None:
                self.minute=blank(t,t+MINUTE);self.minute['minutes']=1
            while self.minute['end_ms']<=t:
                m=self.minute
                for f,n in FRAMES.items():
                    span=n*MINUTE;a=m['start_ms']//span*span
                    b=self.acc.setdefault(f,blank(a,a+span))
                    for key in ('bid','ask','mid2'):b[key]=merge(b[key],m[key])
                    for key in COUNTS:b[key]+=m[key]
                    if m['end_ms']==b['end_ms']:
                        r=finish(self.acc.pop(f),f,SCALE)
                        out.append(dict(r,epoch=self.epoch,symbol=self.symbol,observed_at_ms=q.at,diagnostic_only=True,execution_enabled=False))
                start=m['end_ms'];self.minute=blank(start,start+MINUTE);self.minute['minutes']=1
            for key,price in (('bid',q.bid),('ask',q.ask),('mid2',q.bid+q.ask)):
                self.minute[key]=add(self.minute[key],price)
            for key in ('bid_updates','ask_updates','mid_samples'):self.minute[key]+=1
            self.minute['observed_minutes']=self.minute['mid_minutes']=1
            self.last=q
            return out
        except Exception:
            self.hold=True;self.acc.clear();self.minute=None;raise

class Technical:
    """Incremental original R97 features and H1 nominations, all diagnostic."""
    def __init__(self):
        self.ind={f:Indicators(f) for f in TECH_FRAMES};self.features={f:{} for f in TECH_FRAMES};self.engine=Engine();self.last={};self.at=-1;self.candidates=[]
    def push(self,rows):
        from itertools import groupby
        out=[];self.candidates=[]
        for at,group in groupby(rows,key=lambda r:r['available_at_ms']):
            if at<=self.at:raise ValueError('unordered candle completion')
            self.at=at;hour=None;observed_at=at
            for r in group:
                observed_at=max(observed_at,r['observed_at_ms'])
                f=r['frame']
                if f not in TECH_FRAMES:continue
                step=TECH_FRAMES[f]
                if r['end_ms']!=at or r['start_ms']!=at-step:raise ValueError('invalid interval')
                good=r['full_window'] and r['all_minutes_mid_observed'] and r['mid2'] is not None
                if not good or (f in self.last and at-self.last[f]!=step):
                    self.ind[f]=Indicators(f);self.features[f]={}
                    if f=='H1':self.engine=Engine()
                if not good:
                    self.last.pop(f,None);continue
                v=tuple(p/r['mid2_scale'] for p in r['mid2'])
                x=self.ind[f].push(at,*v);self.features[f]={at:x};self.last[f]=at
                if f=='H1':hour=Bar(at,*v)
            if hour:
                x=self.features['H1'][at]
                if x.atr and x.atr>0:
                    for event in self.engine.update(hour,x.atr):
                        e=evidence(at,self.features)
                        if e and (s:=admit(event,e)):
                            self.candidates.append((event,s,x,e,observed_at))
                            out.append(dict(at=at,observed_at_ms=observed_at,sleeve=s,ratio=event.ratio,diagnostic_only=True,execution_enabled=False))
        return out
