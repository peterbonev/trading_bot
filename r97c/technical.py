"""R97C: causal indicator evidence and proposed exit geometry; no fills or orders."""
from dataclasses import dataclass
from collections import deque
from math import isfinite
from statistics import mean, pstdev
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'r97b'))
from fibonacci import Engine, Bar, Evidence, admit, HOUR

M=60000
FRAMES={'M15':15*M,'H1':HOUR,'H4':4*HOUR,'D1':24*HOUR}

class Wilder:
    def __init__(self,n=14):self.n=n;self.seed=[];self.value=None
    def push(self,x):
        if self.value is None:
            self.seed.append(x)
            if len(self.seed)==self.n:self.value=mean(self.seed)
        else:self.value+=(x-self.value)/self.n
        return self.value

@dataclass(frozen=True)
class Feature:
    at:int
    close:float
    atr:float|None
    rsi:float|None
    hist:float|None
    roc:float|None
    adx:float|None
    di:int
    regime:int
    bb_mean:float|None
    bb_sd:float|None
    momentum:tuple|None

class Indicators:
    def __init__(self,frame):
        self.step=FRAMES[frame];self.last=None;self.prev=None;self.ema=None;self.signal=None
        self.tr=Wilder();self.up=Wilder();self.down=Wilder();self.gain=Wilder();self.loss=Wilder();self.adx=Wilder()
        self.closes=deque(maxlen=20);self.n=0;self.macd_n=0
    def push(self,at,o,h,l,c):
        if type(at) is not int or at<0 or at%self.step or (self.last and at<=self.last.at):raise ValueError('invalid close time')
        if not all(isfinite(x) and x>0 for x in (o,h,l,c)) or not l<=min(o,c)<=max(o,c)<=h:raise ValueError('invalid OHLC')
        self.n+=1;self.closes.append(c)
        self.ema=[c]*3 if self.ema is None else [x+2/(n+1)*(c-x) for x,n in zip(self.ema,(12,26,50))]
        hist=rsi=roc=atr=adx=None;di=0
        if self.n>=26:
            macd=self.ema[0]-self.ema[1];self.macd_n+=1
            self.signal=macd if self.signal is None else self.signal+.2*(macd-self.signal)
            if self.macd_n>=9:hist=macd-self.signal
        if len(self.closes)>=13:roc=100*(c/self.closes[-13]-1)
        if self.prev:
            ph,pl,pc=self.prev;delta=c-pc;u=h-ph;v=pl-l
            atr=self.tr.push(max(h-l,abs(h-pc),abs(l-pc)))
            plus=self.up.push(u if u>max(v,0) else 0);minus=self.down.push(v if v>max(u,0) else 0)
            g=self.gain.push(max(delta,0));loss=self.loss.push(max(-delta,0))
            if g is not None:rsi=50 if g==loss==0 else 100 if loss==0 else 100-100/(1+g/loss)
            if plus is not None:
                di=(plus>minus)-(plus<minus);adx=self.adx.push(100*abs(plus-minus)/(plus+minus) if plus+minus else 0)
        trend=0 if self.n<50 else 1 if self.ema[0]>self.ema[1] and c>self.ema[2] else -1 if self.ema[0]<self.ema[1] and c<self.ema[2] else 0
        bb=mean(self.closes) if len(self.closes)==20 else None;sd=pstdev(self.closes) if bb is not None else None
        mom=None
        if self.last and at-self.last.at==self.step and None not in (hist,rsi,roc,self.last.hist,self.last.rsi,self.last.roc):mom=(hist-self.last.hist,rsi-self.last.rsi,roc-self.last.roc)
        self.prev=(h,l,c);self.last=Feature(at,c,atr,rsi,hist,roc,adx,di,trend,bb,sd,mom);return self.last


def evidence(at,features):
    selected={f:features[f].get(at//step*step) for f,step in FRAMES.items()}
    h,m,h4,d1=(selected[f] for f in ('H1','M15','H4','D1'))
    if any(x is None for x in (h,m,h4,d1)) or h.at!=at or None in (h.rsi,h.adx,h.momentum,m.momentum):return None
    return Evidence(at,d1.regime,h4.regime,h.rsi,h.adx,h.di,h.momentum,m.momentum)


def proposals(rows):
    """Consume audited R95 rows in availability order; flush H1 after all same-time frames.
    Caller must enforce R96; output is not an admitted dataset or filled trade.
    """
    from itertools import groupby
    states={f:Indicators(f) for f in FRAMES};features={f:{} for f in FRAMES};engine=Engine();last=-1
    for at,group in groupby(rows,key=lambda r:r['available_at_ms']):
        if at<=last:raise ValueError('nonmonotonic availability')
        last=at;hour=None;seen=set()
        for r in group:
            f=r['frame']
            if f not in FRAMES:continue
            if f in seen:raise ValueError('duplicate frame')
            seen.add(f)
            if r['end_ms']!=at or r['start_ms']!=at-FRAMES[f]:raise ValueError('invalid bar interval')
            if not r['full_window'] or r['mid2'] is None:continue
            if r['mid2_scale']<=0:raise ValueError('invalid scale')
            v=tuple(p/r['mid2_scale'] for p in r['mid2']);x=states[f].push(at,*v);features[f][at]=x
            if f=='H1':hour=Bar(at,*v)
        if hour:
            x=features['H1'][at]
            if x.atr and x.atr>0:
                for event in engine.update(hour,x.atr):
                    e=evidence(at,features)
                    if e and (s:=admit(event,e)):yield event,s,x

@dataclass(frozen=True)
class Plan:
    strategy:str
    entry:float
    stop:float
    target:float
    net_rr:float
    horizon_minutes:int
    bb_multiplier:float


def geometry(event,feature,entry,levels=(),cost_bps=5.):
    """Entry is an externally supplied next executable quote; cost excludes embedded spread.
    All structural levels must be known at event.at. No order or fill generated.
    """
    d=event.direction;v=event.variant;s=event.swing;q=event.level
    a,mid,sd,adx=feature.atr,feature.bb_mean,feature.bb_sd,feature.adx
    if feature.at!=event.at or d not in (-1,1) or v not in ('A','B') or None in (a,mid,sd,adx):return None
    if not all(isfinite(x) for x in (a,mid,sd,adx,entry,q,cost_bps,s.span)) or min(a,mid,sd,entry,q,s.span)<=0 or cost_bps<0:return None
    if not -.15*a<d*(entry-q)<=1.25*a:return None
    low,high=sorted((s.origin.price,s.extreme.price));zone=(entry-low)/(high-low) if d==1 else (high-entry)/(high-low)
    k=(1.75 if zone<.382 else 2.) if v=='A' else (2.5 if zone>.618 else 2.)
    band_lo,band_hi=mid-k*sd,mid+k*sd
    if not band_lo<entry<band_hi:return None
    fib=[s.level(r) for r in (0,236,382,500,618,786,1000)]
    valid=[p for p in (*levels,*fib) if isfinite(p) and p>0 and .25*a<=d*(entry-p)<=2.5*a and d*(p-q)<=0]
    if not valid:return None
    anchor=min(valid,key=lambda p:d*(entry-p));buf=(.10 if sd/a<=1 else .20) if v=='A' else (.15 if sd/a<=1 else .25)
    stop=anchor-d*buf*a;stop=max(stop,band_lo) if d==1 else min(stop,band_hi)
    if v=='A':
        ahead=[p for p in fib if d*(p-entry)>0]
        if not ahead:return None
        target=min(ahead,key=lambda p:d*(p-entry))
    else:target=high+.272*s.span if d==1 else low-.272*s.span
    target=min(target,band_hi) if d==1 else max(target,band_lo)
    risk=d*(entry-stop);reward=d*(target-entry);cost=entry*cost_bps/10000
    if min(stop,target,risk,reward)<=0:return None
    rr=(reward-cost)/(risk+cost)
    if rr<(1 if v=='B' else .5):return None
    return Plan(('LONG' if d==1 else 'SHORT')+'_'+v,entry,stop,target,rr,120 if v=='B' and adx>=25 else 60,k)


def run(candles_path,calendar_path,calendar_sha,review_path,review_sha):
    import json,shutil,tempfile
    from dataclasses import asdict
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'r96'))
    from coverage_gate import audit
    with tempfile.TemporaryDirectory() as d:
        snap=Path(d)/'candles.jsonl';shutil.copyfile(candles_path,snap)
        a=audit(snap,calendar_path,calendar_sha,review_path,review_sha)
        result=dict(kind='R97C_TECHNICAL1',audit=a,baseline='RECONSTRUCTED_NOT_R83',live_trading_authorized=False,candidates=[])
        if a['decision']!='OFFLINE_REPLAY_ELIGIBLE':return dict(result,decision='HOLD')
        with snap.open() as f:
            next(f)
            rows=(r for line in f if 'frame' in (r:=json.loads(line)))
            result['candidates']=[dict(event=asdict(e),strategy=s,feature=asdict(x)) for e,s,x in proposals(rows)]
        return dict(result,decision='TECHNICAL_CANDIDATES_ONLY')


if __name__=='__main__':
    import argparse,json
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('candles','calendar','calendar-sha','output'):p.add_argument('--'+k,required=True)
    p.add_argument('--review');p.add_argument('--review-sha');a=p.parse_args()
    r=run(a.candles,a.calendar,a.calendar_sha,a.review,a.review_sha)
    with Path(a.output).open('x') as f:json.dump(r,f,indent=2,allow_nan=False);f.write('\n')
    print(r['decision'],len(r['candidates']));raise SystemExit(2 if r['decision']=='HOLD' else 0)
