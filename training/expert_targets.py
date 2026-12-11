"""Frozen initial offline label definitions for all eight mathematical experts."""
from dataclasses import dataclass
import math
import numpy as np
from causal_corpus import require, Capture, purged_block, build_teacher, fit_teacher, HORIZONS, floats, words, OUT_BYTES


@dataclass(frozen=True)
class Bar:
    minute: int
    o: float
    h: float
    l: float
    c: float


@dataclass(frozen=True)
class LabelPolicy:
    deadband_bps: float = 1.
    variance_low: float = .8
    variance_high: float = 1.25
    onset_bars: int = 3


def _bars(rows,start,count):
    require(len(rows)==count,'bar count')
    for i,b in enumerate(rows):
        require(type(b.minute) is int and b.minute==start+i and all(math.isfinite(x) and x>0 for x in (b.o,b.h,b.l,b.c)) and b.l<=min(b.o,b.c)<=max(b.o,b.c)<=b.h,'invalid bar path')


def expert_targets(origin,past,future,endpoints,policy=LabelPolicy()):
    """Past ends at origin; 60 future completed M1 bars; endpoint ratio packets.

    Masks denote unavailable targets. Candle/pivot labels use OHLC range, not
    execution fills. All endpoint packets must come from the causal native engine.
    """
    k=policy;t=origin.origin
    require(math.isfinite(k.deadband_bps) and k.deadband_bps>0 and 0<k.variance_low<1<k.variance_high and math.isfinite(k.variance_high) and type(k.onset_bars) is int and 1<=k.onset_bars<=5,'label policy')
    _bars(past,t-60,61);_bars(future,t+1,60)
    require(len(endpoints)==4 and all(e.origin==t+h for e,h in zip(endpoints,HORIZONS)),'endpoint origin')
    y=np.zeros((8,4,4));mask=np.zeros_like(y,dtype=bool)
    p0=past[-1].c;lp=math.log(p0);ret=np.array([1e4*(math.log(b.c)-lp) for b in future]);prev=1e4*np.diff(np.log([b.c for b in past]));inc=np.diff(np.r_[0.,ret]);v=origin.values;ok=origin.valid
    for j,(h,e) in enumerate(zip(HORIZONS,endpoints)):
        a=y[:,j];m=mask[:,j];r=ret[h-1];bars=future[:h];hi=max(b.h for b in bars);lo=min(b.l for b in bars)
        a[0,0 if r>k.deadband_bps else 1 if r< -k.deadband_bps else 2]=1;a[0,3]=r;m[0]=True
        for i,col in enumerate((7,8,9)):
            if ok[0,col] and e.valid[0,col]:a[1,i]=e.values[0,col]-v[0,col];m[1,i]=True
        if m[1,2]:a[1,3]=float(a[1,2]>0);m[1,3]=True
        before=float(np.sum(prev[-h:]**2));after=float(np.sum(inc[:h]**2))
        a[2,0 if after>before*k.variance_high else 1 if after<before*k.variance_low else 2]=1;a[2,3]=after;m[2]=True
        # Reconstruct frozen H1 pivots from native current distance and ATR/close.
        if ok[4,1] and ok[4,2] and v[4,2]>0:
            den=1+v[4,1]*v[4,2]
            require(math.isfinite(den) and den>0,'H1 geometry')
            c=p0/den;atr=c*v[4,2]
            for i,col in enumerate((16,17,20,16)):
                if ok[4,col]:
                    pivot=c-v[4,col]*atr
                    require(math.isfinite(pivot) and pivot>0 and atr>0,'pivot geometry')
                    a[3,i]=float(any(b.l<=pivot<=b.h for b in bars)) if i<3 else (bars[-1].c-pivot)/atr;m[3,i]=True
        op,cl=bars[0].o,bars[-1].c
        if hi>lo:
            a[4]=np.array([max(cl-op,0),max(op-cl,0),hi-max(op,cl),min(op,cl)-lo])/(hi-lo);m[4]=True
        # First confirmed run of k consecutive closes beyond the same deadband.
        sign=np.where(ret[:h]>k.deadband_bps,1,np.where(ret[:h]<-k.deadband_bps,-1,0));onset=None
        for i in range(k.onset_bars-1,h):
            if sign[i] and np.all(sign[i-k.onset_bars+1:i+1]==sign[i]):onset=(i+1,int(sign[i]));break
        a[5,2 if onset is None else 0 if onset[1]>0 else 1]=1;m[5,:3]=True
        if onset:a[5,3]=onset[0]/h;m[5,3]=True
        # Native trend-view rule; target neither unless all six frames agree.
        cols=(7,8,9,10,11,12)
        if e.valid[:,cols].all():
            z=e.values;up=(z[:,7]>0)&(z[:,8]>0)&(z[:,9]>0)&(z[:,10]>=.2)&(z[:,11]==1)&(z[:,12]==1)
            down=(z[:,7]<0)&(z[:,8]<0)&(z[:,9]<0)&(z[:,10]>=.2)&(z[:,11]==-1)&(z[:,12]==-1)
            agree=up if up[4:].all() else down if down[4:].all() else np.zeros(6,bool)
            depth=next((i for i,x in enumerate(agree) if not x),6)
            a[6,0 if depth==6 and up.all() else 1 if depth==6 and down.all() else 2]=1;a[6,3]=depth/6;m[6]=True
        a[7]=[max(0.,1e4*(math.log(hi)-lp)),max(0.,1e4*(lp-math.log(lo))),r,float(r>0)];m[7]=True
    require(np.isfinite(y).all(),'nonfinite expert label')
    return y.reshape(8,16),mask.reshape(8,16)


def assemble(c,past,future,endpoints,quotes,*,stops,targets,replay_policy,info_start_ms,blocks,label_policy=LabelPolicy(),outcome=None):
    """Join raw market targets to one capture; no teacher labels in expert input.

    A missing or crossing interval returns None only for split exclusion.
    Invalid market data raises. Replay quotes use capture-time executable quote.
    """
    require(isinstance(c,Capture) and c.ratios.valid[4,2] and c.ratios.values[4,2]>0,'capture ATR')
    require((c.ratios.origin+60)*60000<=int(c.words[24]),'full expert target exceeds session')
    bid,ask,tick,distance,fee,slip=floats(c.words[26:32]);k=floats(c.words[34:41]);p=replay_policy
    require((p.tick,p.min_distance,p.fee_bps,p.slip_bps,p.min_stop,p.max_stop,p.min_target,p.max_target,p.min_rr,p.max_spread_ratio)==(tick,distance,fee,slip,*k[:5],k[6]),'replay policy mismatch')
    require(len(quotes)>0 and (quotes[0].ms,quotes[0].bid,quotes[0].ask)==(c.now,bid,ask),'entry quote mismatch')
    y,m=expert_targets(c.ratios,past,future,endpoints,label_policy)
    ar=fit_teacher([(b.minute*60000,b.c) for b in past],c.now)
    joint=build_teacher(quotes,origin_ms=c.now,session_end_ms=int(c.words[24]),atr_ratio=c.ratios.values[4,2],stops=stops,targets=targets,policy=p)
    end=max((c.ratios.origin+60)*60000,joint.target_end_ms)
    if outcome is not None:
        from causal_corpus import _outcome
        _outcome(outcome,c);w=words(outcome,b'TBADOUT1',OUT_BYTES);end=max(end,int(w[4]))
    require(0<info_start_ms<=past[0].minute*60000,'history dependency interval')
    fold=purged_block(info_start_ms,c.now,end,blocks)
    if fold is None:return None
    return {'capture':c,'fold':fold,'info_start_ms':info_start_ms,'target_end_ms':end,'expert_y':y,'expert_mask':m,'arima':ar,'joint':joint}
