"""R87: offline Timestral-5M multivariate H1/M15 research interface.
Uses pinned ONNX export from R84. No order placement or broker API.
Price quantiles are marginal, not a joint path or first-touch probability.
Supply completed UTC bars, with technical covariates calculated causally.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import isfinite
import numpy as np
from r84_timestral5m_adapter import TimestralCPU, CONTEXT, MIN_OBSERVED

FEATURES = ('close','open','high','low','rsi','macd_bps','roc_bps','adx',
            'di_pressure','atr_bps','bb_percent','bb_bandwidth_bps',
            'fib_position','support_atr','resistance_atr','ema12_gap_bps',
            'ema26_gap_bps','ema50_gap_bps','trend')


def context_at(rows, decision, interval):
    """rows: bar-open UTC timestamp -> FEATURES in the specified order.
    Caller must exclude incomplete/invalid bars and derive features as of each bar close.
    Missing clock slots/covariates are masked; no lookahead fill.
    """
    if interval not in (15,60) or decision.tzinfo is None or decision.utcoffset()!=timedelta(0):
        raise ValueError('UTC H1/M15 decision required')
    if decision.minute%interval or decision.second or decision.microsecond:
        raise ValueError('unaligned decision')
    empty=(float('nan'),)*len(FEATURES)
    x=np.asarray([rows.get(decision-timedelta(minutes=interval*j),empty)
                  for j in range(CONTEXT,0,-1)],dtype=np.float32).T
    if x.shape!=(len(FEATURES),CONTEXT): raise ValueError('feature schema mismatch')
    mask=np.isfinite(x[0])
    if mask.sum()<MIN_OBSERVED or not mask[-1] or np.any(x[0,mask]<=0): return None
    # Covariates cannot be observed when the target bar itself is absent.
    x[:,~mask]=np.nan
    return x


def prepare_feeds(context,horizon):
    x=np.asarray(context,dtype=np.float32)
    if x.shape!=(len(FEATURES),CONTEXT) or horizon not in (2,8):
        raise ValueError('bad context or horizon')
    mask=np.isfinite(x[0])
    if mask.sum()<MIN_OBSERVED or not mask[-1] or np.any(x[0,mask]<=0):
        raise ValueError('insufficient target observations')
    x=x.copy(); x[:,~mask]=np.nan
    keep=np.isfinite(x).sum(axis=1)>=32
    x=x[keep]; obs=np.isfinite(x); fill=np.where(obs,x,0)
    for j in range(1,CONTEXT):
        if not obs[0,j]: fill[0,j]=fill[0,j-1]
    n=len(x); nr=2*n
    v=np.concatenate([fill,-fill]); o=np.concatenate([obs,obs])
    feeds={'x':v,'obs':o,'group_ids':np.repeat(np.arange(2,dtype=np.int64),n),
           'role_ids':np.tile(np.array([0]+[1]*(n-1),dtype=np.int64),2),
           'known_future':np.zeros((nr,32),np.float32),
           'known_future_mask':np.zeros((nr,32),bool)}
    return feeds,n,tuple(name for name,k in zip(FEATURES,keep) if k)


def decode(feeds,n,q,scale,horizon):
    v,o=feeds['x'],feeds['obs'];q=np.asarray(q);scale=np.asarray(scale)
    if q.shape!=(2*n,32,21) or scale.shape!=(2*n,) or not np.isfinite(scale).all() or np.any(scale<0):
        raise ValueError('unexpected model output')
    lo=np.min(np.where(o,v,np.inf),axis=1)-1e4*scale
    hi=np.max(np.where(o,v,-np.inf),axis=1)+1e4*scale
    q=np.clip(q,lo[:,None,None],hi[:,None,None])
    z=np.maximum(0,(q[0,:horizon]-q[n,:horizon,::-1])*.5)
    if not np.isfinite(z).all() or np.any(np.diff(z,axis=-1)<-1e-5):
        raise ValueError('invalid quantiles')
    return z


class TimestralMultivariateCPU(TimestralCPU):
    def forecast(self,context,horizon):
        feeds,n,features=prepare_feeds(context,horizon)
        q,scale=self.session.run(['quantiles','last_scale'],feeds)
        return decode(feeds,n,q,scale,horizon),features


@dataclass(frozen=True)
class TrajectoryEvidence:
    accepted: bool
    reason: str
    proposed_direction: int=0
    favorable_steps: int=0


def trajectory_gate(entry,stop,target,technical_direction,horizon_minutes,h1,m15,cost_bps=5.,continuation=True):
    """Experimental path-of-medians gate, independent of empirical profitability.
    Forecasts must share the same causal decision timestamp; this pure function
    cannot verify timestamps. H1/M15 must be independently generated; do not
    interpret marginal quantiles as probability of a barrier hit.
    Paper research only; R85 evidence and account risk guards remain mandatory.
    """
    d=technical_direction
    if d not in (-1,1) or horizon_minutes not in (60,120) or not all(isfinite(x) and x>0 for x in (entry,stop,target)) or not isfinite(cost_bps) or cost_bps<0:
        return TrajectoryEvidence(False,'INVALID_INPUT')
    if h1 is None or m15 is None: return TrajectoryEvidence(False,'MISSING_FORECAST')
    a,b=np.asarray(h1,float),np.asarray(m15,float)
    if a.shape!=(2,21) or b.shape!=(8,21) or any(not np.isfinite(x).all() or np.any(x<0) or np.any(np.diff(x,axis=-1)<-1e-5) for x in (a,b)):
        return TrajectoryEvidence(False,'INVALID_FORECAST')
    risk=d*(entry-stop)/entry*10000;reward=d*(target-entry)/entry*10000
    if risk<=0 or reward<=0: return TrajectoryEvidence(False,'INVALID_GEOMETRY')
    if (reward-cost_bps)/(risk+cost_bps)<(1 if continuation else .5): return TrajectoryEvidence(False,'NET_RR')
    a=a[:horizon_minutes//60,10]; b=b[:horizon_minutes//15,10]
    # Direction is proposed by the first pair of consecutive M15 median
    # moves larger than cost, then checked against independent structure.
    up=(b/entry-1)*10000; proposed=0
    for x,y in zip(up,up[1:]):
        if x>cost_bps and y>cost_bps: proposed=1;break
        if x<-cost_bps and y<-cost_bps: proposed=-1;break
    if not proposed: return TrajectoryEvidence(False,'NO_COST_COVERING_TRAJECTORY')
    if proposed!=d: return TrajectoryEvidence(False,'STRUCTURAL_DIRECTION_CONFLICT',proposed)
    if np.any(d*(a-stop)<=0) or np.any(d*(b-stop)<=0):
        return TrajectoryEvidence(False,'MEDIAN_STRUCTURAL_INVALIDATION',proposed)
    return TrajectoryEvidence(True,'TRAJECTORY_ELIGIBLE_FOR_SHADOW_EVIDENCE',proposed,int(np.sum(d*up>cost_bps)))


if __name__=='__main__':
    t=datetime(2026,1,1,tzinfo=timezone.utc)
    vals=tuple([100.]+[1.]*(len(FEATURES)-1)); rows={t-timedelta(minutes=15*j):vals for j in range(1,257)}
    x=context_at(rows,t,15); assert x.shape==(19,256)
    rows[t]=tuple([999.]+[999.]*(len(FEATURES)-1));assert np.array_equal(x,context_at(rows,t,15))
    assert context_at({},t,15) is None
    x[1,:]=np.nan;x[:,20]=np.nan
    feed,n,features=prepare_feeds(x,8);assert n==18 and 'open' not in features
    assert feed['group_ids'].tolist()==[0]*18+[1]*18 and feed['role_ids'].tolist()==([0]+[1]*17)*2
    assert np.array_equal(feed['x'][:n],-feed['x'][n:])
    assert not feed['obs'][:,20].any() and not feed['known_future_mask'].any()
    q=np.zeros((2*n,32,21),np.float32);q[0]=np.linspace(99,101,21);q[n]=-q[0,:,::-1]
    assert np.allclose(decode(feed,n,q,np.ones(2*n),8)[0],np.linspace(99,101,21))
    def Q(values):return np.array([np.linspace(v-.1,v+.1,21) for v in values])
    h=Q([100.1,100.2]);m=Q([100.02,100.08,100.10,100.12,100.14,100.16,100.18,100.2])
    assert trajectory_gate(100,99.9,100.4,1,60,h,m).accepted
    assert trajectory_gate(100,99.9,100.4,1,60,h,None).reason=='MISSING_FORECAST'
    assert trajectory_gate(100,99.9,100.4,1,60,h,Q([100.01]*8)).reason=='NO_COST_COVERING_TRAJECTORY'
    assert trajectory_gate(100,99.9,100.4,1,60,h,Q([99.9]*8)).reason=='STRUCTURAL_DIRECTION_CONFLICT'
    assert trajectory_gate(100,99.9,100.4,1,60,Q([99.8,100.2]),m).reason=='MEDIAN_STRUCTURAL_INVALIDATION'
    assert trajectory_gate(100,99.9,100.1,1,60,h,m).reason=='NET_RR'
    print('R87 local contract self-test PASS: causal inputs, feature masking, group/role separation, mirrored decode, and trajectory gate. No real inference in this local self-test.')
